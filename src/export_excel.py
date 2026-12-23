"""Export the validated NSPI Parquet release into six local Excel workbooks.

Save in src/ and run: python src/export_excel.py
Use --overwrite to replace existing Excel exports. No Parquet, DuckDB, raw
workbook, or Git file is modified. Uses the project's existing dependencies.
"""
from pathlib import Path
from datetime import date, datetime, time, timedelta
from decimal import Decimal
import argparse
import math
import os
import tempfile
import zipfile
import xml.etree.ElementTree as ET

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ERROR_CODES, ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
CLEANED = ROOT / 'data' / 'cleaned'
OUTPUT = CLEANED / 'excel'
MAX_ROWS = 1_048_576
MAX_COLS = 16_384
NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
COLORS = {
    'historical': '205C7E', 'network': '216B64', 'operational': '654F78',
    'etr_strategy': '996222', 'restoration': '306D99', 'storm_scenarios': '8E4555',
}


def literal(sheet, value):
    """Keep source text literal (including strings that look like formulas/errors)."""
    if len(value) > 32767 or ILLEGAL_CHARACTERS_RE.search(value):
        raise ValueError('Source text exceeds Excel limits or contains illegal XML characters')
    if value.startswith(('=', '+', '-', '@')) or value in ERROR_CODES:
        cell = WriteOnlyCell(sheet, value=value)
        cell.data_type = 's'
        return cell
    return value


def excel_value(sheet, value):
    if value is None:
        return None
    if isinstance(value, str):
        return literal(sheet, value)
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        # Excel numeric cells cannot reliably store integers over 15 digits.
        return literal(sheet, str(value)) if abs(value) >= 10**15 else value
    if isinstance(value, float):
        if math.isnan(value):
            return None
        if not math.isfinite(value):
            return literal(sheet, str(value))
        return value
    if isinstance(value, Decimal):
        return literal(sheet, str(value))
    if isinstance(value, datetime):
        if (value.tzinfo is not None or value.year < 1900 or
                value.microsecond % 1000 or getattr(value, 'nanosecond', 0)):
            return literal(sheet, value.isoformat())
        # A pyarrow timestamp may be a pandas Timestamp subclass.
        cell = WriteOnlyCell(sheet, value=datetime(
            value.year, value.month, value.day, value.hour, value.minute,
            value.second, value.microsecond))
        cell.number_format = 'yyyy-mm-dd hh:mm:ss.000' if value.microsecond else 'yyyy-mm-dd hh:mm:ss'
        return cell
    if isinstance(value, date):
        return literal(sheet, value.isoformat()) if value.year < 1900 else value
    if isinstance(value, time):
        if value.tzinfo is not None or value.microsecond % 1000:
            return literal(sheet, value.isoformat())
        return value
    if isinstance(value, timedelta):
        return literal(sheet, str(value))
    raise TypeError(f'Unsupported Excel export type: {type(value).__name__}')


def write_sheet(workbook, name, parquet, expected, color):
    headers = parquet.schema_arrow.names
    rows, cols = expected[:2]
    if (parquet.metadata.num_rows, len(headers)) != (rows, cols):
        raise ValueError(f'{name}: source shape differs from validated release')
    if len(name) > 31 or rows + 1 > MAX_ROWS or cols > MAX_COLS:
        raise ValueError(f'{name}: exceeds Excel limits')
    sheet = workbook.create_sheet(name)
    sheet.freeze_panes = 'A2'
    sheet.sheet_properties.tabColor = color
    sheet.auto_filter.ref = f'A1:{get_column_letter(cols)}{rows + 1}'
    sheet.row_dimensions[1].height = 30
    header_font = Font(name='Calibri', bold=True, color='FFFFFF')
    header_fill = PatternFill('solid', fgColor=color)
    header_alignment = Alignment(vertical='center', wrap_text=True)
    cells = []
    for idx, header in enumerate(headers, 1):
        width = min(42, max(15, len(header) + 3))
        if any(token in header.lower() for token in ('notes', 'comments', 'description', 'source_file', 'record_id')):
            width = max(width, 30)
        sheet.column_dimensions[get_column_letter(idx)].width = width
        cell = WriteOnlyCell(sheet, value=header)
        cell.data_type = 's'
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
        cells.append(cell)
    sheet.append(cells)
    written = 0
    # Streaming batches keep memory bounded, even for the historical workbook.
    for batch in parquet.iter_batches(batch_size=8192):
        columns = [column.to_pylist() for column in batch.columns]
        for row in zip(*columns):
            try:
                sheet.append([excel_value(sheet, value) for value in row])
            except Exception as exc:
                raise RuntimeError(f'{name}: failed at Excel row {written + 2}') from exc
            written += 1
    if written != rows:
        raise RuntimeError(f'{name}: expected {rows} rows, wrote {written}')
    return headers


def verify_workbook(path, sheets):
    """Check the actual XLSX XML for worksheet names, headers and row counts."""
    with zipfile.ZipFile(path) as archive:
        workbook = ET.fromstring(archive.read('xl/workbook.xml'))
        actual_names = [node.attrib['name'] for node in workbook.findall(f'{NS}sheets/{NS}sheet')]
        if actual_names != [name for name, _, _ in sheets]:
            raise RuntimeError(f'{path.name}: worksheet names do not match')
        for index, (name, rows, headers) in enumerate(sheets, 1):
            row_count = 0
            with archive.open(f'xl/worksheets/sheet{index}.xml') as stream:
                for _, elem in ET.iterparse(stream, events=('end',)):
                    if elem.tag == NS + 'row':
                        row_count += 1
                        if row_count == 1:
                            actual_headers = [
                                ''.join(t.text or '' for t in c.iter(NS + 't'))
                                for c in elem.findall(NS + 'c')
                            ]
                            if actual_headers != headers:
                                raise RuntimeError(f'{name}: header mismatch in written workbook')
                        elem.clear()
            if row_count != rows + 1:
                raise RuntimeError(f'{name}: expected {rows + 1} Excel rows, found {row_count}')
            print(f'  {name}: {rows:,} records, {len(headers)} columns — PASSED', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--overwrite', action='store_true', help='Replace existing six Excel exports')
    args = parser.parse_args()
    import pyarrow.parquet as pq
    from create_database import SCHEMAS
    from validate_cleaned import EXPECTED

    names = [name for tables in SCHEMAS.values() for name in tables]
    if len(SCHEMAS) != 6 or len(names) != 26 or len(set(names)) != 26 or set(names) != set(EXPECTED):
        raise RuntimeError('Expected the current 6-schema, 26-table NSPI release')
    paths = {name: CLEANED / f'{name}.parquet' for name in names}
    # Preflight the whole release before writing anything.
    for name, path in paths.items():
        if not path.is_file():
            raise FileNotFoundError(path)
        source = pq.ParquetFile(path)
        if (source.metadata.num_rows, len(source.schema_arrow.names)) != EXPECTED[name][:2]:
            raise RuntimeError(f'{name}: unexpected Parquet shape; validate the cleaned data first')
        source.close()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    targets = [OUTPUT / f'{schema}.xlsx' for schema in SCHEMAS]
    existing = [target.name for target in targets if target.exists()]
    if existing and not args.overwrite:
        raise FileExistsError(f'Existing exports: {existing}. Use --overwrite to replace them.')

    # Stage all six files; publish only after every workbook passes validation.
    with tempfile.TemporaryDirectory(prefix='.export_', dir=OUTPUT) as staging:
        staging = Path(staging)
        for schema, tables in SCHEMAS.items():
            print(f'\nExporting {schema}.xlsx', flush=True)
            workbook = Workbook(write_only=True)
            specs = []
            for name in tables:
                print(f'  Writing {name}...', flush=True)
                source = pq.ParquetFile(paths[name])
                try:
                    headers = write_sheet(workbook, name, source, EXPECTED[name], COLORS.get(schema, '205C7E'))
                finally:
                    source.close()
                specs.append((name, EXPECTED[name][0], headers))
            path = staging / f'{schema}.xlsx'
            workbook.save(path)
            workbook.close()
            verify_workbook(path, specs)
        for target in targets:
            os.replace(staging / target.name, target)

    print('\n--- Excel Export Summary ---')
    print(f'Workbooks: {len(targets)}')
    print(f'Worksheets: {len(names)}')
    print(f'Data records: {sum(EXPECTED[name][0] for name in names):,}')
    print(f'Columns across sheets: {sum(EXPECTED[name][1] for name in names):,}')
    print(f'Output: {OUTPUT}')
    print('Parquet files and DuckDB database were not modified.')
    print('Validation: PASSED')


if __name__ == '__main__':
    main()
