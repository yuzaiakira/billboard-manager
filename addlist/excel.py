"""Watchlist Excel sheet data + workbook helpers."""

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from billboard.utils import billboard_bool_value

from .forms import ExcelExportFieldForm

MAX_EXCEL_ROWS = 500
MAX_EXCEL_COLUMNS = 50
MAX_EXCEL_CELL_LENGTH = 2000
EXCEL_FORMULA_PREFIXES = ('=', '+', '-', '@', '\t', '\r')

# Map ExcelExportFieldForm field names to (persian_header, variable_header, value_key)
EXCEL_COLUMNS = {
    'id_code': ('کد بیلبورد', 'id_code', 'id'),
    'city': ('شهر', 'city', 'city'),
    'name': ('عنوان بیلبورد', 'name', 'name'),
    'address': ('آدرس بیلبورد', 'address', 'address'),
    'description': ('توضیحات بیلبورد', 'description', 'description'),
    'has_power': ('روشنایی بیلبورد', 'has_power', 'has_power'),
    'size': ('طول', 'billboard_length', 'billboard_length'),  # size adds two columns
    'size_width': ('عرض', 'billboard_width', 'billboard_width'),
    'reservation_date': ('تاریخ رزرو بیلبورد', 'reservation_date', 'reservation_date'),
    'price': ('قیمت بیلبورد', 'price', 'price'),
}

EXCEL_PREVIEW_VALUE_KEYS = (
    'id',
    'city',
    'name',
    'address',
    'description',
    'has_power',
    'billboard_length',
    'billboard_width',
    'reservation_date',
    'price',
)


def normalize_decimal(value):
    """
    Remove trailing zeros from decimal numbers.
    e.g. 5.000 -> 5, 5.500 -> 5.5, 5.123 -> 5.123
    """
    if value is None:
        return ''
    try:
        num = float(value)
        if num == int(num):
            return str(int(num))
        return str(num).rstrip('0').rstrip('.')
    except (ValueError, TypeError):
        return value


def excel_form_data(form, query):
    """Return cleaned Excel form data; fall back to initials when unbound/invalid."""
    initial_data = {name: form.fields[name].initial for name in form.fields}
    if form.is_valid():
        if query:
            return dict(form.cleaned_data)
        return initial_data
    return initial_data


def excel_column_key(data):
    """Stable key for the selected export columns, used by browser drafts."""
    enabled = [name for name in ExcelExportFieldForm.base_fields if data.get(name)]
    return '-'.join(enabled) if enabled else 'defaults'


def build_columns_from_form(cleaned_data, use_persian_headers=True):
    """Build (header, value_key) list from form. Header is Persian or variable name based on style."""
    columns = []
    for field_name, (persian_header, variable_header, value_key) in EXCEL_COLUMNS.items():
        if field_name == 'size_width':
            if cleaned_data.get('size'):
                header = persian_header if use_persian_headers else variable_header
                columns.append((header, value_key))
            continue
        if cleaned_data.get(field_name):
            header = persian_header if use_persian_headers else variable_header
            columns.append((header, value_key))
    return columns


def default_columns(use_persian_headers=True):
    """Default columns when all fields are turned off (aligned with the form's initial state)."""
    if use_persian_headers:
        return [
            ('کد بیلبورد', 'id'),
            ('شهر', 'city'),
            ('آدرس بیلبورد', 'address'),
            ('توضیحات بیلبورد', 'description'),
            ('روشنایی بیلبورد', 'has_power'),
            ('طول', 'billboard_length'),
            ('عرض', 'billboard_width'),
            ('قیمت بیلبورد', 'price'),
            ('تاریخ رزرو بیلبورد', 'reservation_date'),
        ]
    return [
        ('id_code', 'id'),
        ('city', 'city'),
        ('address', 'address'),
        ('description', 'description'),
        ('has_power', 'has_power'),
        ('billboard_length', 'billboard_length'),
        ('billboard_width', 'billboard_width'),
        ('price', 'price'),
        ('reservation_date', 'reservation_date'),
    ]


def resolve_excel_columns(data):
    """Return (columns, use_persian_headers) for the selected export settings."""
    use_persian_headers = bool(data.get('style', True))
    columns = build_columns_from_form(data, use_persian_headers)
    if not columns:
        columns = default_columns(use_persian_headers)
    return columns, use_persian_headers


def billboard_cell_value(billboard, value_key):
    """Return the export string for one billboard field."""
    if value_key == 'id':
        return str(billboard.id)
    if value_key == 'city':
        return str(billboard.city) if billboard.city else ''
    if value_key == 'name':
        return billboard.name or ''
    if value_key == 'address':
        return billboard.address or ''
    if value_key == 'description':
        return billboard.description or ''
    if value_key == 'has_power':
        return billboard_bool_value(billboard.has_power)
    if value_key == 'billboard_length':
        return normalize_decimal(billboard.billboard_length)
    if value_key == 'billboard_width':
        return normalize_decimal(billboard.billboard_width)
    if value_key == 'reservation_date':
        date_value = billboard.reservation_date
        if date_value and hasattr(date_value, 'year'):
            return '{:d}/{:02d}/{:02d}'.format(date_value.year, date_value.month, date_value.day)
        return str(date_value) if date_value else ''
    if value_key == 'price':
        return '' if billboard.price is None else str(billboard.price)
    return ''


def build_sheet_from_items(items, columns):
    """Build header + row matrix from watchlist items and selected columns."""
    headers = [header for header, _value_key in columns]
    rows = []
    for item in items:
        billboard = item.billboard
        rows.append([billboard_cell_value(billboard, value_key) for _header, value_key in columns])
    return headers, rows


def excel_column_catalog():
    """Column groups keyed by ExcelExportFieldForm field names, for live preview."""
    catalog = []
    for field_name, (persian_header, english_header, value_key) in EXCEL_COLUMNS.items():
        if field_name == 'size_width':
            continue
        columns = [{
            'persian': persian_header,
            'english': english_header,
            'key': value_key,
        }]
        if field_name == 'size':
            width_persian, width_english, width_key = EXCEL_COLUMNS['size_width']
            columns.append({
                'persian': width_persian,
                'english': width_english,
                'key': width_key,
            })
        catalog.append({'field': field_name, 'columns': columns})
    return catalog


def _default_preview_columns(use_persian_headers=True):
    return [
        {'header': header, 'key': value_key}
        for header, value_key in default_columns(use_persian_headers)
    ]


def excel_available_fields(use_persian_headers=True):
    """Flat list of exportable fields the editor can insert as columns."""
    fields = []
    for group in excel_column_catalog():
        for column in group['columns']:
            fields.append({
                'key': column['key'],
                'header': column['persian'] if use_persian_headers else column['english'],
                'persian': column['persian'],
                'english': column['english'],
            })
    return fields


def build_excel_source_rows(items):
    """All exportable values for each watchlist item, used when inserting a field column."""
    rows = []
    for item in items:
        billboard = item.billboard
        rows.append({
            'billboardId': billboard.id,
            'values': {
                key: billboard_cell_value(billboard, key)
                for key in EXCEL_PREVIEW_VALUE_KEYS
            },
        })
    return rows


def build_excel_preview_payload(items):
    """JSON payload for the watchlist live Excel preview."""
    rows = []
    for item in items:
        billboard = item.billboard
        values = {
            key: billboard_cell_value(billboard, key)
            for key in EXCEL_PREVIEW_VALUE_KEYS
        }
        rows.append({
            'billboardId': billboard.id,
            'values': values,
        })
    return {
        'catalog': excel_column_catalog(),
        'defaults': {
            'persian': _default_preview_columns(True),
            'english': _default_preview_columns(False),
        },
        'rows': rows,
    }


def sanitize_excel_cell(value):
    """Force cells to plain text and neutralize spreadsheet formula prefixes."""
    if value is None:
        text = ''
    else:
        text = str(value)
    if len(text) > MAX_EXCEL_CELL_LENGTH:
        text = text[:MAX_EXCEL_CELL_LENGTH]
    if text.startswith(EXCEL_FORMULA_PREFIXES):
        return "'" + text
    return text


def parse_excel_download_payload(payload):
    """
    Validate edited sheet JSON.

    Returns (headers, rows, use_persian_style) or raises ValueError.
    """
    if not isinstance(payload, dict):
        raise ValueError('Invalid payload')

    headers = payload.get('headers')
    rows = payload.get('rows')
    if not isinstance(headers, list) or not isinstance(rows, list):
        raise ValueError('headers and rows are required')
    if not headers:
        raise ValueError('At least one column is required')
    if len(headers) > MAX_EXCEL_COLUMNS:
        raise ValueError('Too many columns')
    if len(rows) > MAX_EXCEL_ROWS:
        raise ValueError('Too many rows')

    clean_headers = [sanitize_excel_cell(header) for header in headers]
    column_count = len(clean_headers)
    clean_rows = []
    for row in rows:
        if not isinstance(row, list):
            raise ValueError('Each row must be a list')
        padded = list(row[:column_count])
        while len(padded) < column_count:
            padded.append('')
        clean_rows.append([sanitize_excel_cell(cell) for cell in padded])

    use_style = bool(payload.get('style', True))
    return clean_headers, clean_rows, use_style


def apply_persian_style(ws, num_columns, num_data_rows):
    """Apply RTL and professional styling when ظاهر فارسی is enabled."""
    ws.sheet_view.rightToLeft = True

    header_fill = PatternFill(start_color='2F5496', end_color='2F5496', fill_type='solid')
    header_font = Font(name='Tahoma', size=11, bold=True, color='FFFFFF')
    cell_border = Border(
        left=Side(style='thin', color='D9D9D9'),
        right=Side(style='thin', color='D9D9D9'),
        top=Side(style='thin', color='D9D9D9'),
        bottom=Side(style='thin', color='D9D9D9'),
    )
    data_fill_light = PatternFill(start_color='F2F2F2', end_color='F2F2F2', fill_type='solid')
    data_fill_white = PatternFill(start_color='FFFFFF', end_color='FFFFFF', fill_type='solid')
    data_font = Font(name='Tahoma', size=10, color='000000')
    alignment_rtl = Alignment(horizontal='right', vertical='center', wrap_text=True)

    for col_idx in range(1, num_columns + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.border = cell_border
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

    for row_idx in range(2, num_data_rows + 2):
        row_fill = data_fill_light if row_idx % 2 == 0 else data_fill_white
        for col_idx in range(1, num_columns + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.fill = row_fill
            cell.font = data_font
            cell.border = cell_border
            cell.alignment = alignment_rtl

    for col_idx in range(1, num_columns + 1):
        col_letter = get_column_letter(col_idx)
        max_length = 0
        for row_idx in range(1, min(num_data_rows + 2, 102) + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            val = cell.value
            if val is not None:
                try:
                    max_length = max(max_length, len(str(val)))
                except (TypeError, ValueError):
                    pass
        adjusted = min(max(max_length + 2, 14), 40)
        ws.column_dimensions[col_letter].width = adjusted


def build_excel_workbook_bytes(headers, rows, use_persian_style=True):
    """Write a styled xlsx workbook from edited sheet data."""
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'billboard list'
    worksheet.append(list(headers))
    for row in rows:
        worksheet.append(list(row))
    if use_persian_style:
        apply_persian_style(worksheet, len(headers), len(rows))

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
