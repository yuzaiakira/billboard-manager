import json
import logging

from django.http import JsonResponse, HttpResponse, HttpResponseBadRequest
from django.shortcuts import render, redirect
from django.urls import reverse
from django.views import View
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.decorators.csrf import ensure_csrf_cookie
from django.utils.decorators import method_decorator

from .excel import (
    build_excel_preview_payload,
    build_excel_source_rows,
    build_excel_workbook_bytes,
    build_sheet_from_items,
    excel_available_fields,
    excel_column_key,
    excel_form_data,
    normalize_decimal,
    parse_excel_download_payload,
    resolve_excel_columns,
)
from .models import ListsModel
from .forms import PdfExportFieldForm, ExcelExportFieldForm
from .pdf import PdfImageOptimizer, WatchlistPdfGenerator

logger = logging.getLogger(__name__)

WATCHLIST_SELECT_RELATED = (
    'billboard',
    'billboard__city',
    'billboard__city__state',
    'billboard__BillboardFinalPriceModel',
)


class AddToList(LoginRequiredMixin, View):
    http_method_names = ['get']

    def get(self, request, pk):
        item, created = ListsModel.objects.get_or_create(
            user=request.user,
            billboard_id=pk
        )
        item.save()
        return JsonResponse({
            'id': pk,
            'in_list': not created,
            'added': created
        })


class RemoveFromList(AddToList):
    def get(self, request, pk):
        try:
            item = ListsModel.objects.get(user=request.user, billboard_id=pk)
            item.delete()
            deleted = True
        except ListsModel.DoesNotExist:
            deleted = False

        return JsonResponse({
            'id': pk,
            'deleted': deleted
        })


class WatchList(LoginRequiredMixin, View):
    http_method_names = ['get']
    model = ListsModel
    template = 'template/list/Billboard_watch_list.html'
    context = dict()
    context['pdf_form'] = PdfExportFieldForm()
    context['excel_form'] = ExcelExportFieldForm()

    def get(self, request):
        object_list = self.model.objects.filter(user=request.user).select_related(
            *WATCHLIST_SELECT_RELATED
        )
        self.context['object_list'] = object_list
        self.context['excel_preview'] = build_excel_preview_payload(object_list)
        self.context['title'] = "لیست بیلبورد های انتخاب شده"
        # TODO: add only
        return render(request, self.template, self.context)


class RemoveList(LoginRequiredMixin, View):
    http_method_names = ['get']
    model = ListsModel

    def get(self, request):
        user = request.user
        list_model = self.model.objects.filter(user=user)
        list_model.delete()
        return redirect('WatchList')


def _watchlist_qs(user):
    return ListsModel.objects.filter(user=user).select_related(*WATCHLIST_SELECT_RELATED)


def _pdf_field_flags_from_form(form):
    """Return boolean field flags; fall back to form initials when unbound/invalid."""
    if form.is_valid():
        return {name: bool(form.cleaned_data.get(name)) for name in form.fields}
    return {name: bool(field.initial) for name, field in form.fields.items()}


@method_decorator(ensure_csrf_cookie, name='dispatch')
class PrintPDF(LoginRequiredMixin, View):
    """HTML print preview with optimized images (editable before browser print)."""

    http_method_names = ['get']
    template = 'template/list/Print_PDF.html'
    model = ListsModel

    def get(self, request, *args, **kwargs):
        pdf_form = PdfExportFieldForm(request.GET)
        field_flags = _pdf_field_flags_from_form(pdf_form)
        object_list = list(_watchlist_qs(request.user))

        optimizer = PdfImageOptimizer()
        for item in object_list:
            _path, url = optimizer.optimize_billboard_image(item.billboard)
            item.print_pic_url = url or item.billboard.billboard_pic_url

        brand_header_url = brand_footer_url = None
        if field_flags.get('brand'):
            _hp, brand_header_url, _fp, brand_footer_url = optimizer.optimize_brand_assets()

        context = {
            'object_list': object_list,
            'pdf_form': pdf_form,
            'title': 'لیست بیلبورد های انتخاب شده',
            'field_flags': field_flags,
            'brand_header_url': brand_header_url,
            'brand_footer_url': brand_footer_url,
            'download_pdf_url': reverse('download-pdf'),
        }
        return render(request, self.template, context)


class DownloadPDF(LoginRequiredMixin, View):
    """Server-side PDF download (compressed images). Accepts GET flags or POST with overrides."""

    http_method_names = ['get', 'post']
    model = ListsModel

    def get(self, request, *args, **kwargs):
        form = PdfExportFieldForm(request.GET)
        field_flags = _pdf_field_flags_from_form(form)
        return self._build_response(request, field_flags, overrides={})

    def post(self, request, *args, **kwargs):
        overrides = {}
        field_flags = None

        content_type = (request.content_type or '').split(';')[0].strip().lower()
        if content_type == 'application/json':
            try:
                payload = json.loads(request.body.decode('utf-8') or '{}')
            except (TypeError, ValueError, UnicodeDecodeError):
                return HttpResponseBadRequest('Invalid JSON')
            raw_fields = payload.get('fields') or {}
            field_flags = {name: bool(raw_fields.get(name, field.initial))
                           for name, field in PdfExportFieldForm.base_fields.items()}
            raw_overrides = payload.get('overrides') or {}
            if isinstance(raw_overrides, dict):
                overrides = {
                    str(k): {sk: str(sv) for sk, sv in (v or {}).items()}
                    for k, v in raw_overrides.items()
                    if isinstance(v, dict)
                }
        else:
            form = PdfExportFieldForm(request.POST)
            field_flags = _pdf_field_flags_from_form(form)
            overrides_raw = request.POST.get('overrides')
            if overrides_raw:
                try:
                    parsed = json.loads(overrides_raw)
                    if isinstance(parsed, dict):
                        overrides = {
                            str(k): {sk: str(sv) for sk, sv in (v or {}).items()}
                            for k, v in parsed.items()
                            if isinstance(v, dict)
                        }
                except (TypeError, ValueError):
                    return HttpResponseBadRequest('Invalid overrides JSON')

        return self._build_response(request, field_flags, overrides=overrides)

    def _build_response(self, request, field_flags, overrides):
        items = list(_watchlist_qs(request.user))
        result = WatchlistPdfGenerator().execute(items, field_flags=field_flags, overrides=overrides)
        if not result.get('success'):
            logger.warning('PDF download failed: %s', result.get('message'))
            return HttpResponseBadRequest(result.get('message') or 'PDF generation failed')

        pdf_bytes = result['pdf_bytes']
        response = HttpResponse(pdf_bytes, content_type='application/pdf')
        response['Content-Disposition'] = 'attachment; filename="billboard-list.pdf"'
        response['Content-Length'] = str(len(pdf_bytes))
        return response


@method_decorator(ensure_csrf_cookie, name='dispatch')
class ExcelEditor(LoginRequiredMixin, View):
    """Editable spreadsheet preview of the watchlist Excel export."""

    http_method_names = ['get']
    template = 'template/list/Excel_sheet.html'

    def get(self, request, *args, **kwargs):
        form = ExcelExportFieldForm(request.GET)
        data = excel_form_data(form, request.GET)
        columns, use_persian_headers = resolve_excel_columns(data)
        items = list(_watchlist_qs(request.user))
        headers, rows = build_sheet_from_items(items, columns)
        sheet_data = {
            'userId': request.user.id,
            'columnKey': excel_column_key(data),
            'style': use_persian_headers,
            'downloadUrl': reverse('download-excel'),
            'headers': headers,
            'rows': rows,
            'columnKeys': [value_key for _header, value_key in columns],
            'rowIds': [item.billboard_id for item in items],
            'availableFields': excel_available_fields(use_persian_headers),
            'sourceRows': build_excel_source_rows(items),
        }
        context = {
            'title': 'ویرایش خروجی Excel',
            'sheet_data': sheet_data,
            'watchlist_url': reverse('WatchList'),
        }
        return render(request, self.template, context)


class DownloadExcel(LoginRequiredMixin, View):
    """Build an xlsx file from the edited sheet payload. Does not write to the database."""

    http_method_names = ['post']

    def post(self, request, *args, **kwargs):
        content_type = (request.content_type or '').split(';')[0].strip().lower()
        if content_type != 'application/json':
            return HttpResponseBadRequest('JSON payload required')
        try:
            payload = json.loads(request.body.decode('utf-8') or '{}')
        except (TypeError, ValueError, UnicodeDecodeError):
            return HttpResponseBadRequest('Invalid JSON')
        try:
            headers, rows, use_style = parse_excel_download_payload(payload)
        except ValueError as exc:
            return HttpResponseBadRequest(str(exc))

        xlsx_bytes = build_excel_workbook_bytes(headers, rows, use_persian_style=use_style)
        response = HttpResponse(
            xlsx_bytes,
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        response['Content-Disposition'] = 'attachment; filename="billboard-list.xlsx"'
        response['Content-Length'] = str(len(xlsx_bytes))
        return response
