"""Stateless BOQ and quotation checks. Monetary calculations never use an LLM."""
import io
import zipfile
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

from fastapi import Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from accounts import require_account

COLUMNS = ('Supplier', 'Item', 'Unit', 'Quantity', 'Rate')
MAX_BYTES = 2 * 1024 * 1024


def number(value, places):
    try:
        n = Decimal(str(value))
        if not n.is_finite() or n <= 0 or n > 10_000_000 or n != n.quantize(Decimal(places)):
            raise ValueError
        return n
    except (ValueError, InvalidOperation):
        raise HTTPException(400, f'Use positive numbers up to 10 million with precision {places}.')


def analyse(data):
    if len(data) > MAX_BYTES:
        raise HTTPException(413, 'Use an XLSX file under 2 MiB.')
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if len(archive.filelist) > 120 or sum(f.file_size for f in archive.filelist) > 10_000_000:
                raise HTTPException(413, 'Workbook exceeds the unpacked size limit.')
            if any('vbaproject' in name.lower() for name in archive.namelist()):
                raise HTTPException(400, 'Use a workbook without macros.')
        book = load_workbook(io.BytesIO(data), read_only=True, keep_links=False, data_only=False)
        try:
            if len(book.sheetnames) != 1:
                raise HTTPException(400, 'Use one worksheet with all supplier rows.')
            sheet = book.active
            if (sheet.max_row or 0) > 1001 or (sheet.max_column or 0) > 5:
                raise HTTPException(400, 'Use only five columns and at most 1,000 items.')
            rows = sheet.iter_rows(max_col=5, max_row=1001)
            header = next(rows)
            if [str(c.value).strip().lower() for c in header] != [s.lower() for s in COLUMNS]:
                raise HTTPException(400, 'Use Supplier, Item, Unit, Quantity, Rate in this order.')
            items, baskets, totals = [], {}, {}
            for index, row in enumerate(rows, 2):
                if all(c.value is None for c in row):
                    continue
                if any(c.data_type in ('e', 'f', 'b') for c in row):
                    raise HTTPException(400, f'Row {index} needs plain values. Paste formulas as values.')
                labels = [str(c.value or '').strip() for c in row[:3]]
                if any(not s or len(s) > 90 or s.startswith(('=', '+', '-', '@')) for s in labels):
                    raise HTTPException(400, f'Check the supplier, item and unit on row {index}.')
                supplier, item, unit = labels
                quantity = number(row[3].value, '.001')
                rate = number(row[4].value, '.01')
                basket = baskets.setdefault(supplier, {})
                key = (item.casefold(), unit.casefold())
                if key in basket:
                    raise HTTPException(400, f'Duplicate item for the same supplier on row {index}.')
                basket[key] = quantity
                amount = (quantity * rate).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
                totals[supplier] = totals.get(supplier, Decimal(0)) + amount
                items.append([supplier, item, unit, str(quantity), str(rate), str(amount)])
        finally:
            book.close()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(400, 'Invalid XLSX. Please use the sample workbook.') from exc
    if not items:
        raise HTTPException(400, 'Add at least one item.')
    comparable = all(b == next(iter(baskets.values())) for b in baskets.values())
    winners = [s for s, total in totals.items() if total == min(totals.values())] if comparable and len(totals)>1 else []
    return {'items': items, 'totals': [[s, str(t)] for s, t in totals.items()],
            'comparable': comparable, 'lowest': winners}


def workbook(result=None):
    book = Workbook()
    sheet = book.active
    sheet.title = 'BOQ'
    if result is None:
        sheet.append(COLUMNS)
        for name, rate in [('Supplier A', 400), ('Supplier B', 395)]:
            sheet.append([name, 'Cement', 'bag', 50, rate])
            sheet.append([name, 'Steel', 'kg', 100, 65])
    else:
        sheet.append([*COLUMNS, 'Amount (INR)'])
        for row in result['items']:
            sheet.append(row[:3] + [Decimal(n) for n in row[3:]])
        summary = book.create_sheet('Comparison')
        summary.append(['Supplier', 'Total (INR)', 'Evaluation'])
        for supplier, total in result['totals']:
            status = 'Different items, units or quantities' if not result['comparable'] else (
                'Lowest total' if supplier in result['lowest'] else '')
            summary.append([supplier, Decimal(total), status])
    for ws in book:
        ws.freeze_panes = 'A2'
        ws.auto_filter.ref = ws.dimensions
        for cell in ws[1]:
            cell.font = Font(bold=True, color='FFFFFF')
            cell.fill = PatternFill('solid', fgColor='104B52')
            ws.column_dimensions[cell.column_letter].width = 38 if cell.column <= 3 else 24
    stream = io.BytesIO()
    book.save(stream)
    return Response(stream.getvalue(), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': 'attachment; filename="DocMind.xlsx"'})


def add_routes(app):
    @app.get('/boq/template')
    def template(session=Depends(require_account)):
        return workbook()

    @app.post('/boq')
    def estimate(file: UploadFile = File(...), export: bool = False, session=Depends(require_account)):
        if not (file.filename or '').lower().endswith('.xlsx'):
            raise HTTPException(400, 'Choose an XLSX workbook.')
        result = analyse(file.file.read(MAX_BYTES + 1))
        return workbook(result) if export else result
