"""Tests for watchlist Excel editor and download."""

import json
from io import BytesIO

from datetime import date

from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from openpyxl import load_workbook

from addlist.excel import (
    EXCEL_THEME_DARK,
    EXCEL_THEME_LIGHT,
    EXCEL_THEME_PRIMARY,
    EXCEL_THEME_WHITE,
    MAX_EXCEL_CELL_LENGTH,
    MAX_EXCEL_COLUMNS,
    MAX_EXCEL_ROWS,
    billboard_cell_value,
    build_excel_preview_payload,
    build_excel_source_rows,
    build_excel_workbook_bytes,
    build_sheet_from_items,
    default_columns,
    excel_available_fields,
    excel_column_catalog,
    excel_column_key,
    excel_form_data,
    parse_excel_download_payload,
    resolve_excel_columns,
    sanitize_excel_cell,
)
from addlist.forms import ExcelExportFieldForm
from addlist.models import ListsModel
from tests.helpers import make_billboard, make_user


XLSX_TYPE = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


def _load_sheet(content):
    workbook = load_workbook(BytesIO(content))
    return workbook.active


def _fill_rgb(cell):
    color = cell.fill.fgColor.rgb or cell.fill.start_color.rgb or ''
    return str(color)[-6:].upper()


def _font_rgb(cell):
    color = getattr(cell.font.color, 'rgb', None) or ''
    return str(color)[-6:].upper()


class ExcelHelperTests(SimpleTestCase):
    def test_excel_form_data_uses_initials_when_unbound(self):
        form = ExcelExportFieldForm()
        data = excel_form_data(form, {})
        self.assertTrue(data['city'])
        self.assertTrue(data['style'])
        self.assertFalse(data['name'])

    def test_excel_form_data_uses_cleaned_when_query_present(self):
        form = ExcelExportFieldForm(data={'city': 'on', 'name': 'on'})
        data = excel_form_data(form, {'city': 'on', 'name': 'on'})
        self.assertTrue(data['city'])
        self.assertTrue(data['name'])
        self.assertFalse(data['style'])

    def test_excel_form_data_invalid_falls_back_to_initials(self):
        form = ExcelExportFieldForm(data={})
        form.is_valid = lambda: False
        data = excel_form_data(form, {'city': 'on'})
        self.assertTrue(data['city'])

    def test_column_key_and_default_columns(self):
        self.assertEqual(excel_column_key({}), 'defaults')
        self.assertEqual(excel_column_key({'city': True, 'style': True}), 'city-style')
        persian = default_columns(True)
        english = default_columns(False)
        self.assertEqual(persian[0][0], 'کد بیلبورد')
        self.assertEqual(english[0][0], 'id_code')

    def test_resolve_columns_falls_back_when_all_off(self):
        columns, style = resolve_excel_columns({'style': False})
        self.assertFalse(style)
        self.assertEqual(columns[0], ('id_code', 'id'))

    def test_sanitize_and_parse_payload(self):
        self.assertEqual(sanitize_excel_cell(None), '')
        self.assertEqual(sanitize_excel_cell('=1+1'), "'=1+1")
        self.assertEqual(sanitize_excel_cell('+cmd'), "'+cmd")
        long_text = 'x' * (MAX_EXCEL_CELL_LENGTH + 10)
        self.assertEqual(len(sanitize_excel_cell(long_text)), MAX_EXCEL_CELL_LENGTH)

        with self.assertRaises(ValueError):
            parse_excel_download_payload('bad')
        with self.assertRaises(ValueError):
            parse_excel_download_payload({'headers': 'x', 'rows': []})
        with self.assertRaises(ValueError):
            parse_excel_download_payload({'headers': [], 'rows': []})
        with self.assertRaises(ValueError):
            parse_excel_download_payload({'headers': ['a'] * (MAX_EXCEL_COLUMNS + 1), 'rows': []})
        with self.assertRaises(ValueError):
            parse_excel_download_payload({'headers': ['a'], 'rows': [['b']] * (MAX_EXCEL_ROWS + 1)})
        with self.assertRaises(ValueError):
            parse_excel_download_payload({'headers': ['a'], 'rows': ['not-a-list']})

        headers, rows, style = parse_excel_download_payload({
            'headers': ['شهر', 'یادداشت'],
            'rows': [['تهران']],
            'style': False,
        })
        self.assertEqual(headers, ['شهر', 'یادداشت'])
        self.assertEqual(rows, [['تهران', '']])
        self.assertFalse(style)

    def test_workbook_bytes_without_persian_style(self):
        content = build_excel_workbook_bytes(['city'], [['Tehran']], use_persian_style=False)
        sheet = _load_sheet(content)
        self.assertEqual(sheet['A1'].value, 'city')
        self.assertEqual(sheet['A2'].value, 'Tehran')
        self.assertEqual(sheet.title, 'billboard list')
        self.assertFalse(sheet.sheet_view.rightToLeft)

    def test_workbook_bytes_uses_site_theme_when_styled(self):
        content = build_excel_workbook_bytes(
            ['شهر', 'آدرس'],
            [['تهران', 'ولیعصر'], ['مشهد', 'احمدآباد']],
            use_persian_style=True,
        )
        sheet = _load_sheet(content)
        self.assertEqual(sheet.title, 'لیست بیلبورد')
        self.assertTrue(sheet.sheet_view.rightToLeft)
        self.assertEqual(_fill_rgb(sheet['B1']), EXCEL_THEME_PRIMARY)
        self.assertEqual(_font_rgb(sheet['B1']), EXCEL_THEME_WHITE)
        self.assertTrue(sheet['A1'].font.bold)
        self.assertEqual(_fill_rgb(sheet['A2']), EXCEL_THEME_LIGHT)
        self.assertEqual(_fill_rgb(sheet['A3']), EXCEL_THEME_WHITE)
        self.assertEqual(_font_rgb(sheet['B2']), EXCEL_THEME_DARK)
        self.assertEqual(sheet.freeze_panes, 'A2')
        self.assertEqual(str(sheet.sheet_properties.tabColor.rgb)[-6:].upper(), EXCEL_THEME_PRIMARY)


class ExcelEditorViewTests(TestCase):
    def setUp(self):
        self.user = make_user(username='excel_editor', password='pass12345')
        self.bb = make_billboard(
            name='Excel Board',
            address='Valiasr',
            description='Desc',
            price=2500,
        )
        ListsModel.objects.create(user=self.user, billboard=self.bb)
        self.client.login(username='excel_editor', password='pass12345')

    def test_editor_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse('get-excel'))
        self.assertEqual(response.status_code, 302)

    def test_editor_renders_selected_columns_and_rows(self):
        response = self.client.get(reverse('get-excel'), {
            'city': 'on',
            'address': 'on',
            'name': 'on',
            'style': 'on',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'excel-sheet-data')
        sheet = response.context['sheet_data']
        self.assertEqual(sheet['headers'], ['شهر', 'عنوان بیلبورد', 'آدرس بیلبورد'])
        self.assertEqual(len(sheet['rows']), 1)
        self.assertIn('Excel Board', sheet['rows'][0])
        self.assertIn('Valiasr', sheet['rows'][0])
        self.assertEqual(sheet['userId'], self.user.id)
        self.assertTrue(sheet['style'])
        self.assertEqual(sheet['downloadUrl'], reverse('download-excel'))
        self.assertEqual(sheet['columnKeys'], ['city', 'name', 'address'])
        self.assertEqual(sheet['rowIds'], [self.bb.id])
        self.assertTrue(any(field['key'] == 'price' for field in sheet['availableFields']))
        self.assertEqual(sheet['sourceRows'][0]['values']['price'], '2500')
        self.assertContains(response, 'excel-col-picker')
        self.assertContains(response, 'id="excel-col-picker-list"')
        self.assertContains(response, 'id="excel-col-picker-blank"')
        self.assertContains(response, 'ستون خالی')
        self.assertRegex(
            response.content.decode('utf-8'),
            r'id="excel-col-picker-list"[\s\S]*id="excel-col-picker-blank"[\s\S]*ستون خالی[\s\S]*id="excel-col-picker-cancel"',
        )
        self.assertContains(response, 'excel-tool-group')
        self.assertContains(response, 'عملیات ردیف')
        self.assertContains(response, 'عملیات ستون')
        self.assertContains(response, 'id="excel-row-up"')
        self.assertContains(response, 'id="excel-col-right"')
        self.assertContains(response, 'ردیف بالاتر')
        self.assertContains(response, 'ستون به راست')
        self.assertContains(response, 'excel-move-flash')
        self.assertContains(response, 'شماره ردیف یا حرف ستون را بکشید')

    def test_editor_empty_list(self):
        ListsModel.objects.filter(user=self.user).delete()
        response = self.client.get(reverse('get-excel'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['sheet_data']['rows'], [])
        self.assertTrue(response.context['sheet_data']['headers'])

    def test_editor_english_headers_when_style_off(self):
        response = self.client.get(reverse('get-excel'), {'city': 'on', 'size': 'on'})
        sheet = response.context['sheet_data']
        self.assertFalse(sheet['style'])
        self.assertEqual(sheet['headers'], ['city', 'billboard_length', 'billboard_width'])

    def test_editor_does_not_include_other_users_rows(self):
        other = make_user(username='excel_other', password='pass12345')
        other_bb = make_billboard(name='Secret Board')
        ListsModel.objects.create(user=other, billboard=other_bb)
        response = self.client.get(reverse('get-excel'), {'name': 'on'})
        names = [row[0] for row in response.context['sheet_data']['rows']]
        self.assertEqual(names, ['Excel Board'])


class ExcelDownloadViewTests(TestCase):
    def setUp(self):
        self.user = make_user(username='excel_dl', password='pass12345')
        self.bb = make_billboard(name='Download Board')
        ListsModel.objects.create(user=self.user, billboard=self.bb)
        self.client.login(username='excel_dl', password='pass12345')

    def _post(self, payload, content_type='application/json'):
        body = payload if isinstance(payload, str) else json.dumps(payload)
        return self.client.post(reverse('download-excel'), data=body, content_type=content_type)

    def test_download_requires_login(self):
        self.client.logout()
        response = self._post({'headers': ['شهر'], 'rows': [['تهران']], 'style': True})
        self.assertEqual(response.status_code, 302)

    def test_download_edited_sheet(self):
        response = self._post({
            'headers': ['شهر', 'یادداشت'],
            'rows': [['تهران', 'ویرایش شد'], ['ستون اضافه', 'ردیف جدید']],
            'style': True,
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], XLSX_TYPE)
        self.assertIn('billboard-list.xlsx', response['Content-Disposition'])
        self.assertTrue(response.content.startswith(b'PK'))
        sheet = _load_sheet(response.content)
        self.assertEqual(sheet['A1'].value, 'شهر')
        self.assertEqual(sheet['B1'].value, 'یادداشت')
        self.assertEqual(sheet['B2'].value, 'ویرایش شد')
        self.assertEqual(sheet['A3'].value, 'ستون اضافه')
        self.assertTrue(sheet.sheet_view.rightToLeft)
        self.assertEqual(sheet.title, 'لیست بیلبورد')
        self.assertEqual(_fill_rgb(sheet['A1']), EXCEL_THEME_PRIMARY)
        self.assertEqual(_font_rgb(sheet['A1']), EXCEL_THEME_WHITE)
        self.assertEqual(_fill_rgb(sheet['A2']), EXCEL_THEME_LIGHT)
        self.assertEqual(_fill_rgb(sheet['A3']), EXCEL_THEME_WHITE)
        self.assertEqual(_font_rgb(sheet['A2']), EXCEL_THEME_DARK)
        self.assertEqual(sheet.freeze_panes, 'A2')
        self.assertFalse(sheet.sheet_view.showGridLines)
        self.bb.refresh_from_db()
        self.assertEqual(self.bb.name, 'Download Board')
        self.assertEqual(ListsModel.objects.filter(user=self.user).count(), 1)

    def test_download_without_persian_style(self):
        response = self._post({
            'headers': ['city'],
            'rows': [['Tehran']],
            'style': False,
        })
        self.assertEqual(response.status_code, 200)
        sheet = _load_sheet(response.content)
        self.assertFalse(sheet.sheet_view.rightToLeft)

    def test_download_sanitizes_formula_cells(self):
        response = self._post({
            'headers': ['عنوان'],
            'rows': [['=1+1']],
            'style': False,
        })
        sheet = _load_sheet(response.content)
        self.assertEqual(sheet['A2'].value, "'=1+1")

    def test_download_invalid_json(self):
        response = self._post('{not-json')
        self.assertEqual(response.status_code, 400)

    def test_download_requires_json_content_type(self):
        response = self.client.post(reverse('download-excel'), data={'headers': 'x'})
        self.assertEqual(response.status_code, 400)

    def test_download_rejects_invalid_payload(self):
        response = self._post({'headers': [], 'rows': []})
        self.assertEqual(response.status_code, 400)

    def test_download_rejects_too_many_rows(self):
        response = self._post({
            'headers': ['a'],
            'rows': [['x']] * (MAX_EXCEL_ROWS + 1),
        })
        self.assertEqual(response.status_code, 400)


class ExcelBillboardValueTests(TestCase):
    def test_cell_values_for_optional_fields(self):
        bb = make_billboard(name='Cells', description='', price=1000)
        bb.city = None
        bb.reservation_date = None
        self.assertEqual(billboard_cell_value(bb, 'city'), '')
        self.assertEqual(billboard_cell_value(bb, 'description'), '')
        self.assertEqual(billboard_cell_value(bb, 'reservation_date'), '')
        self.assertEqual(billboard_cell_value(bb, 'unknown'), '')
        self.assertEqual(billboard_cell_value(bb, 'price'), '1000')
        bb.price = None
        self.assertEqual(billboard_cell_value(bb, 'price'), '')
        bb.reservation_date = date(2026, 3, 9)
        self.assertEqual(billboard_cell_value(bb, 'reservation_date'), '2026/03/09')
        bb.reservation_date = '1404/1/1'
        self.assertEqual(billboard_cell_value(bb, 'reservation_date'), '1404/1/1')
        self.assertEqual(billboard_cell_value(bb, 'has_power'), 'دارد')
        self.assertEqual(billboard_cell_value(bb, 'billboard_length'), '10')
        self.assertEqual(billboard_cell_value(bb, 'id'), str(bb.id))

        item = type('Item', (), {'billboard': bb})()
        headers, rows = build_sheet_from_items([item], [('عنوان', 'name')])
        self.assertEqual(headers, ['عنوان'])
        self.assertEqual(rows, [['Cells']])

    def test_preview_payload_includes_catalog_and_all_values(self):
        bb = make_billboard(name='Preview Board', address='Preview Addr')
        item = type('Item', (), {'billboard': bb})()
        payload = build_excel_preview_payload([item])
        fields = [group['field'] for group in excel_column_catalog()]
        self.assertEqual(fields[0], 'id_code')
        self.assertIn('size', fields)
        size_group = next(group for group in payload['catalog'] if group['field'] == 'size')
        self.assertEqual(len(size_group['columns']), 2)
        self.assertEqual(payload['rows'][0]['billboardId'], bb.id)
        self.assertEqual(payload['rows'][0]['values']['name'], 'Preview Board')
        self.assertEqual(payload['rows'][0]['values']['address'], 'Preview Addr')
        self.assertEqual(payload['defaults']['persian'][0]['header'], 'کد بیلبورد')
        self.assertEqual(payload['defaults']['english'][0]['header'], 'id_code')
        fields = excel_available_fields(True)
        self.assertEqual(fields[0]['header'], 'کد بیلبورد')
        self.assertTrue(any(field['key'] == 'price' for field in fields))
        english_fields = excel_available_fields(False)
        self.assertEqual(english_fields[0]['header'], 'id_code')
        source_rows = build_excel_source_rows([item])
        self.assertEqual(source_rows[0]['values']['name'], 'Preview Board')
