"""Build panic_sensors.json from the two workbooks the panic analyzer reads.

Source files (kept out of the repository, read at generation time):
  Update  2.xlsx                the panic workbook
  iPhone_RF_Workshop_v20.xlsx   the RF/RFFE workbook, for the thermalmonitord conflict

Every row keeps the workbook's own confidence label and the series it belongs to.
Nothing here is invented: a row without a label in the workbook has no label here.
"""
import json
import re
import sys
from pathlib import Path

import openpyxl

SERIES_MAP = {
    'UNIVERSAL': 'Universal (13+)',
    'Universal (13–18)': 'Universal (13+)',
    'Universal (13+)': 'Universal (13+)',
    'iPhone 14 Pro / 14+': '14 Pro / Pro Max',
    '14 Pro / Pro Max': '14 Pro / Pro Max',
    '14 Pro': '14 Pro / Pro Max',
    '13 Series / 13 Mini': '13 Series',
    '13 Series': '13 Series',
    '13 Mini': '13 Mini',
    'iPhone 18 & Duo': 'iPhone 18 & Duo',
    '15 / 16 Pro (USB-C)': '15 Pro / 16 Pro',
    '17 Series': '17 Series',
    'iPhone 17 Pro / 17 Pro Max': '17 Series',
    'Extended / Duo (25–32)': 'Duo (bits 25–32)',
    'iPhone 14–17': 'MODEL-DEPENDENT',
    'MODEL-DEPENDENT': 'MODEL-DEPENDENT',
    'Model-dependent / context A': 'MODEL-DEPENDENT',
    'Model-dependent / context B': 'MODEL-DEPENDENT',
}

CONFIDENCE = {'high': 'High', 'medium': 'Medium', 'reference': 'Reference'}


def series_of(text):
    text = str(text or '').strip()
    return SERIES_MAP.get(text, text)


def rows_of(path, sheet):
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        return [list(row) for row in book[sheet].iter_rows(values_only=True)]
    finally:
        book.close()


def text(value):
    return '' if value is None else str(value).strip()


def code_of(value):
    raw = text(value).lower().replace(' ', '')
    if not raw:
        return '', 0
    if raw.startswith('0x'):
        try:
            return raw, int(raw, 16)
        except ValueError:
            return '', 0
    if re.fullmatch(r'\d+', raw):
        return raw, int(raw)
    return '', 0


def label(value):
    return CONFIDENCE.get(text(value).lower(), '')


def build(panic_path, rf_path):
    rows, unmapped, reference, contested_rows = [], [], [], []
    seen = set()

    def add(row):
        key = (row['code'], row['series'], row['component'])
        if key in seen:
            return
        seen.add(key)
        if not row['confidence']:
            # The workbook has no label for this row. It is shown as unclassified, never blank.
            row['confidence'] = 'unclassified'
        rows.append(row)

    section = ''
    for row in rows_of(panic_path, '02_By_Generation'):
        cells = [text(cell) for cell in row]
        filled = [cell for cell in cells if cell]
        if not filled:
            continue
        if len(filled) == 1 and not filled[0].upper().startswith('HEX'):
            section = filled[0]
            continue
        if filled[0].upper() == 'HEX':
            continue
        code, decimal = code_of(filled[0])
        if not code:
            continue
        add({'code': code, 'decimal': decimal, 'series': series_of(section),
             'path': filled[2] if len(filled) > 2 else '',
             'component': filled[3] if len(filled) > 3 else '',
             'composite': filled[4].lower() == 'yes' if len(filled) > 4 else False,
             'confidence': label(filled[5]) if len(filled) > 5 else '',
             'action': filled[6] if len(filled) > 6 else '',
             'traces': '', 'source': '02_By_Generation'})

    for row in rows_of(panic_path, '19_SMC_MASTER_V8_CLEAN'):
        cells = [text(cell) for cell in row]
        code, decimal = code_of(cells[0]) if cells else ('', 0)
        if not code:
            continue
        family = series_of(cells[4] if len(cells) > 4 else '')
        component = cells[6] if len(cells) > 6 else ''
        entry = {'code': code, 'decimal': decimal, 'series': family,
                 'path': '', 'component': component, 'composite': '+' in component,
                 'confidence': '', 'action': cells[8] if len(cells) > 8 else '',
                 'traces': cells[7] if len(cells) > 7 else '', 'source': '19_SMC_MASTER'}
        if 'not mapped' in component.lower():
            unmapped.append(entry)
            continue
        if 'model dependent' in component.lower() or family == 'MODEL-DEPENDENT':
            entry['series'] = 'MODEL-DEPENDENT'
        add(entry)

    for row in rows_of(panic_path, '11_17Pro_Evidence_CLEAN'):
        cells = [text(cell) for cell in row]
        code, decimal = code_of(cells[3]) if len(cells) > 3 else ('', 0)
        if not code:
            continue
        add({'code': code, 'decimal': decimal, 'series': series_of(cells[0]),
             'path': '', 'component': cells[5] if len(cells) > 5 else '',
             'composite': False, 'confidence': label(cells[7]) if len(cells) > 7 else '',
             'action': cells[8] if len(cells) > 8 else '',
             'traces': cells[6] if len(cells) > 6 else '', 'source': '11_17Pro_Evidence'})

    for row in rows_of(panic_path, '18_Model_Dep_Mapping_CLEAN'):
        cells = [text(cell) for cell in row]
        code, decimal = code_of(cells[0]) if cells else ('', 0)
        if not code:
            continue
        reference.append({'code': code, 'decimal': decimal,
                          'context': cells[2] if len(cells) > 2 else '',
                          'component': cells[3] if len(cells) > 3 else '',
                          'confidence': label(cells[6]) if len(cells) > 6 else 'Reference',
                          'note': cells[7] if len(cells) > 7 else ''})

    keywords = []
    for row in rows_of(panic_path, '15_Panic_Types_CLEAN'):
        cells = [text(cell) for cell in row]
        if len(cells) < 4 or cells[0].lower().startswith('panic name'):
            continue
        keywords.append({'keyword': cells[0], 'meaning': cells[1], 'part': cells[2],
                         'action': cells[3], 'kind': cells[4] if len(cells) > 4 else ''})

    panic_row = next((item for item in keywords if item['keyword'].lower().startswith('thermalmonitord')), None)
    rf_row = None
    for row in rows_of(rf_path, 'T19_Panic_Logs'):
        cells = [text(cell) for cell in row]
        if cells and 'thermalmonitord' in cells[0].lower():
            rf_row = {'panic': cells[0], 'subsystem': cells[1] if len(cells) > 1 else '',
                      'suspects': cells[2] if len(cells) > 2 else '',
                      'measure': cells[3] if len(cells) > 3 else '',
                      'sequence': cells[4] if len(cells) > 4 else ''}
            break
    if panic_row and rf_row:
        contested_rows.append({
            'keyword': 'thermalmonitord',
            'readings': [
                {'source': 'panic', 'component': panic_row['part'], 'action': panic_row['action']},
                {'source': 'rffe', 'component': rf_row['suspects'], 'action': rf_row['measure']},
            ]})

    product_types = {}
    for row in rows_of(panic_path, '07_ProductType_Map'):
        cells = [text(cell) for cell in row]
        if len(cells) < 5 or not re.fullmatch(r'iPhone\d{1,2},\d{1,2}', cells[0]):
            continue
        product_types[cells[0]] = series_of(cells[4])

    return {'series': list(dict.fromkeys(row['series'] for row in rows)),
            'product_types': product_types,
            'rows': rows, 'unmapped': unmapped, 'reference': reference,
            'keywords': keywords, 'contested': contested_rows}


def main():
    base = Path(sys.argv[1] if len(sys.argv) > 1 else '/downloads')
    target = Path(__file__).resolve().parent.parent / 'panic_sensors.json'
    data = build(base / 'Update  2.xlsx', base / 'iPhone_RF_Workshop_v20.xlsx')
    target.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print('rows', len(data['rows']), 'unmapped', len(data['unmapped']),
          'reference', len(data['reference']), 'keywords', len(data['keywords']),
          'contested', len(data['contested']), 'series', len(data['series']))


if __name__ == '__main__':
    main()
