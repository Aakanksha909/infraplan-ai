import csv, io, zipfile
from datetime import date
from pathlib import Path
from openpyxl import load_workbook
from pydantic import ValidationError
from .models import Offer
MAX_BYTES = 1024 * 1024
MAX_ROWS = 100
FIELDS = list(Offer.model_fields)

def inspect_quotes(raw, filename, as_of=date(2026, 12, 23)):
    if len(raw) > MAX_BYTES:
        raise ValueError('File exceeds 1 MB')
    ext = Path(filename).suffix.lower()
    if ext == '.csv':
        rows = list(csv.reader(io.StringIO(raw.decode('utf-8-sig'))))
    elif ext == '.xlsx':
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if sum((x.file_size for x in z.infolist())) > 8 * MAX_BYTES:
                raise ValueError('Expanded workbook exceeds 8 MB')
            if any(('externalLinks/' in x.filename or 'vbaProject' in x.filename for x in z.infolist())):
                raise ValueError('External links and macros are not supported')
        book = load_workbook(io.BytesIO(raw), read_only=True, data_only=False, keep_links=False)
        try:
            sheet = book.active
            if sheet.max_row and sheet.max_row > MAX_ROWS + 1 or (sheet.max_column and sheet.max_column > len(FIELDS)):
                raise ValueError('Workbook exceeds template dimensions')
            rows = []
            for row in sheet.iter_rows(max_row=MAX_ROWS + 2, max_col=len(FIELDS)):
                if any((c.data_type == 'f' for c in row)):
                    raise ValueError('Formula cells are not supported')
                rows.append([c.value for c in row])
        finally:
            book.close()
    else:
        raise ValueError('Use the CSV or XLSX template')
    rows = [row for row in rows if any((v is not None and str(v).strip() for v in row))]
    if not rows or len(rows) > MAX_ROWS + 1:
        raise ValueError('Use 1–100 quotation rows')
    header = [str(v).strip() for v in rows[0]]
    if len(header) != len(FIELDS) or set(header) != set(FIELDS):
        raise ValueError('Header does not match the sample quotation template')
    accepted = []
    issues = []
    seen = set()
    fingerprints = set()
    for i, row in enumerate(rows[1:], 2):
        if len(row) != len(header):
            issues.append({'row': i, 'message': 'Column count mismatch'})
            continue
        record = dict(zip(header, row))
        if any((isinstance(v, str) and v.lstrip().startswith(('=', '+', '-', '@')) for v in record.values())):
            issues.append({'row': i, 'message': 'Formula-like cell rejected'})
            continue
        try:
            offer = Offer.model_validate(record)
        except ValidationError as exc:
            issues.append({'row': i, 'message': '; '.join(('.'.join(map(str, e['loc'])) + ': ' + e['msg'] for e in exc.errors()))})
            continue
        if offer.id in seen:
            issues.append({'row': i, 'message': 'Duplicate offer ID'})
            continue
        key = (offer.supplier, offer.reference, offer.role, offer.city)
        if key in fingerprints:
            issues.append({'row': i, 'message': 'Repeated quotation reference for the same role and city'})
            continue
        seen.add(offer.id)
        fingerprints.add(key)
        if offer.valid_until < as_of:
            issues.append({'row': i, 'message': 'Expired relative to the selected snapshot; solver will exclude'})
        accepted.append(offer.model_dump(mode='json'))
    return {'quotes': accepted, 'issues': issues, 'accepted': len(accepted), 'requires_review': True}
