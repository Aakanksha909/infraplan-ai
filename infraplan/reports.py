import io
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

def safe(value):
    if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
        return "'" + value
    return value

def make_report(run, label):
    plan = run['result']['plans'][label]
    wb = Workbook()
    ws = wb.active
    ws.title = 'Estimate'

    def append(sheet, row):
        sheet.append([safe(x) for x in row])
    append(ws, ['InfraPlan / procurement estimate', label])
    append(ws, ['Run ID', run['id']])
    append(ws, ['Snapshot', run['request']['requirements']['as_of']])
    append(ws, ['Currency', 'INR; illustrative GST included'])
    append(ws, ['Status', plan['status'] + ' / verified ' + str(plan['verification']['passed'])])
    append(ws, ['Item', 'Role', 'Action', 'Supplier', 'Qty', 'Unit INR incl GST', 'Line INR', '3y ownership INR', 'Source'])
    for x in plan['lines']:
        append(ws, [x['name'], x['role'], x['action'], x['supplier'], x['qty'], x['unit'] / 100, x['amount'] / 100, x['ownership'] / 100, x['source']])
    append(ws, ['Total', '', '', '', None, None, plan['cost'] / 100, plan['tco'] / 100])
    append(ws, ['Budget INR', plan['budget'] / 100])
    append(ws, ['Disclaimer', 'Synthetic or user-provided, unverified quotes; not a purchase order.'])
    for row in ws.iter_rows(min_row=7, max_row=6 + len(plan['lines']) + 1, min_col=6, max_col=8):
        for c in row:
            c.number_format = '"₹"#,##0.00'
    ws.freeze_panes = 'E7'
    ws.auto_filter.ref = f"A6:I{6 + len(plan['lines'])}"
    audit = wb.create_sheet('Decision audit')
    append(audit, ['Offer ID', 'Item', 'Source', 'Exclusion reason'])
    for x in run['result']['rejected']:
        append(audit, [x['id'], x['name'], x['source'], x['reason']])
    audit.freeze_panes = 'A2'
    for sheet, header, widths in [(ws, 6, [45, 22, 14, 34, 10, 22, 20, 24, 35]), (audit, 1, [25, 40, 35, 65])]:
        for c in sheet[header]:
            c.fill = PatternFill('solid', fgColor='153E48')
            c.font = Font(bold=True, color='FFFFFF')
            c.alignment = Alignment(wrap_text=True)
        sheet.row_dimensions[header].height = 28
        for i, w in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(i)].width = w
    output = io.BytesIO()
    wb.save(output)
    return output.getvalue()
