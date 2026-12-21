"""Turn his IPhone_Disk workbook into the table the NAND page's package buttons read.

The workbook is the source of truth here: this script reads it and writes
`data/nand_packages.json`, and nothing in the program invents a value the workbook does
not hold. Three rules from him, applied at the point the file is read:

  * a blank cell stays blank. The matrix holds √, × and empty, and empty is "not stated",
    which is not the same thing as × ("not supported"). It is carried as null, never as
    false, so a technician reading the page is never told a tool tried and failed.
  * a row without a NAND ID has no NAND ID. The field is null and the page says so.
  * the Chinese manufacturer names never reach the screen: they are carried as a key and
    the catalogue holds the Arabic and English names.

Run: python3 tools/build_nand_packages.py
"""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    import pandas as pd
except ImportError:                                     # the shipped data is already built
    pd = None

BASE = Path(__file__).resolve().parent.parent
SOURCE = BASE / 'tools' / 'nand_source' / 'IPhone_Disk.xls'
OUT = BASE / 'data' / 'nand_packages.json'

# The workbook's own words for the five manufacturers. The keys are what the page and the
# catalogue use; the Chinese string is only ever a lookup key on this side.
MANUFACTURERS = {'海力士': 'hynix', '东芝': 'toshiba', '闪迪': 'sandisk',
                 '三星': 'samsung', '长江': 'yangtze'}

# One column per generation, in the workbook's own order, with the column that carries it.
# `pair` is a 读/写 column followed by 格式化; `split` is 读 and 写 in two columns with no
# format column at all. The two repeated names (8-X, iPad10/2022(A14)) are told apart by
# their position, never by their text.
GENERATIONS = [
    ('8-X', 4, 'pair'), ('XR-Pad8', 6, 'pair'), ('Pro3', 8, 'pair'), ('11-Pad9', 10, 'pair'),
    ('Pro4', 12, 'pair'), ('Pro5', 14, 'pair'), ('12-Air4', 16, 'pair'), ('13-mini6', 18, 'pair'),
    ('8-X (2)', 20, 'split'), ('XR-XS Max', 22, 'split'), ('11-SE2020', 24, 'split'),
    ('Air3/mini5/iPad2020', 26, 'split'), ('iPadPro3(11/12.9)', 28, 'split'),
    ('iPad10/2022(A14)', 32, 'pair'), ('SE3/14/14Plus (A15)', 34, 'pair'),
    ('14Pro/14PM/15/15Plus(A16)', 36, 'pair'), ('Air5(M1)', 38, 'pair'),
    ('iPad10/2022(A14) (2)', 40, 'pair'), ('Pro6(M2)', 42, 'pair'),
    ('15Pro/15PM(A17Pro)', 44, 'pair'),
]

COL_MFR, COL_MODEL, COL_CAP, COL_DIE = 0, 1, 2, 3
COL_PACKAGE, COL_COMPAT, COL_ID = 30, 31, 46
HEADER_ROWS = 3

# The four packages he asked buttons for. A package string belongs to its base: BGA110-S5E,
# BGA110-S4E and BGA110-S5E(Thick) are all BGA110 rows.
BASES = ['BGA60', 'BGA70', 'BGA110', 'BGA315']


def base_of(package):
    """The base package of a package string, or None when it names none of the four."""
    text = (package or '').strip().upper()
    if not text:
        return None
    match = re.match(r'BGA\s*(\d+)', text)
    if not match:
        return None
    name = 'BGA' + match.group(1)
    return name if name in BASES else None


def state(value):
    """√ supported, × not supported, anything else not stated (None)."""
    text = '' if value is None else str(value).strip()
    if text == '√':
        return True
    if text == '×':
        return False
    return None


def cell_text(value):
    text = '' if value is None else str(value).strip()
    return None if text in ('', 'nan', 'None') else text


def read_rows(path=SOURCE):
    frame = pd.read_excel(path, sheet_name=0, header=None)
    rows = []
    for index in range(HEADER_ROWS, len(frame)):
        line = frame.iloc[index]
        model = cell_text(line[COL_MODEL])
        if not model:
            continue
        package = cell_text(line[COL_PACKAGE])
        marks = {}
        for name, column, mode in GENERATIONS:
            if mode == 'pair':
                read = write = state(line[column])
                fmt = state(line[column + 1])
            else:
                read, write, fmt = state(line[column]), state(line[column + 1]), None
            if read is None and write is None and fmt is None:
                continue
            marks[name] = {'r': read, 'w': write, 'f': fmt}
        rows.append({
            'model': model,
            'manufacturer': MANUFACTURERS.get(cell_text(line[COL_MFR]) or '', None),
            'manufacturer_source': cell_text(line[COL_MFR]),
            'capacity': cell_text(line[COL_CAP]),
            'die': cell_text(line[COL_DIE]),
            'package': package,
            'base': base_of(package),
            'compatible': cell_text(line[COL_COMPAT]),
            'nand_id': cell_text(line[COL_ID]),
            'marks': marks,
            'row': index + 1,
        })
    return rows


def build(path=SOURCE):
    rows = read_rows(path)
    counts = {base: sum(1 for row in rows if row['base'] == base) for base in BASES}
    counts['none'] = sum(1 for row in rows if row['base'] is None)
    return {
        'meta': {
            'schema': 'nand-packages/1',
            'source_file': SOURCE.name,
            'source_sheet': 'Sheet1',
            'source_modified': '2022/6/28 (the workbook header), 2023/01 (its BGA315 block)',
            'generated': datetime.now(timezone.utc).astimezone().isoformat(timespec='seconds'),
            'row_count': len(rows),
            'rows_with_nand_id': sum(1 for row in rows if row['nand_id']),
            'rows_with_compatible': sum(1 for row in rows if row['compatible']),
            'rows_with_die': sum(1 for row in rows if row['die']),
            'counts': counts,
            'notes': [
                'A blank cell in the workbook is null here: not stated, never "not supported".',
                'A row with no NAND ID carries null, and the page does not print one.',
                'The two repeated generation names are told apart by column position.',
                'BGA110-S4E, BGA110-S5E and BGA110-S5E(Thick) belong to BGA110; BGA315-S5E '
                'and BGA315-S6E belong to BGA315.',
            ],
            'generations': [{'name': name, 'mode': mode} for name, _, mode in GENERATIONS],
        },
        'rows': rows,
    }


def main():
    if pd is None:
        print('pandas is needed to rebuild the table from the workbook', file=sys.stderr)
        return 2
    if not SOURCE.is_file():
        print('the workbook is missing: ' + str(SOURCE), file=sys.stderr)
        return 2
    data = build()
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    meta = data['meta']
    print('rows %d  id %d  compatible %d  die %d' % (
        meta['row_count'], meta['rows_with_nand_id'], meta['rows_with_compatible'],
        meta['rows_with_die']))
    print('counts ' + json.dumps(meta['counts'], ensure_ascii=False))
    print('written ' + str(OUT) + '  ' + str(OUT.stat().st_size) + ' bytes')
    return 0


if __name__ == '__main__':
    sys.exit(main())
