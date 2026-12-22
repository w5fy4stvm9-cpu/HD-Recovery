"""Build data/mids.json from the MIPI RFFE master workbook.

What the lookup needs, and what it does not:

- it needs, per MID: the combined hex, the company, the category, whether the part is RF,
  the register the MID is read from, the notes, the confidence and the source line;
- it needs, per product: the product detail, its MID and company, the register, the PID, the
  default USID and the confidence;
- it does not need the workbook's formatting, its colour legend, its device map, its probe
  points, or any of the sheets the lookup never reads. Copying the workbook into the app would
  ship megabytes of sheets the screen cannot show and would freeze one day's version of a
  document that keeps being corrected.

So this writes one small JSON file with the rows and their provenance, and the app reads that.

    python tools/gen_mids.py "/downloads/MIPI_RFFE_Master_Database_v2.1_MID-12bit_2026-12-16.xlsx"

The hash of the workbook it read is written into the file, so a later run can say whether the
master changed rather than quietly rebuilding from a different document.
"""
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import openpyxl

MID_SHEET = '02 - MASTER ALL 165 MIDs'
PRODUCT_SHEET = '04 - ALL PRODUCT IDs'


def _rows(ws):
    """The sheet as dicts keyed by its own header row, skipping the blank rows some sheets carry."""
    rows = list(ws.iter_rows(values_only=True))
    header = [str(x).strip() if x is not None else '' for x in rows[0]]
    out = []
    for row in rows[1:]:
        if not any(x not in (None, '') for x in row):
            continue
        out.append({header[i]: row[i] for i in range(min(len(header), len(row))) if header[i]})
    return out


def _text(value):
    return '' if value is None else str(value).strip()


def _mid(value):
    """The MID as 0x0177: the sheet writes 0X0177 and 0x0177 in different rows."""
    raw = _text(value)
    if not raw:
        return ''
    try:
        return '0x%04X' % int(raw, 16)
    except ValueError:
        return raw


def build(workbook):
    wb = openpyxl.load_workbook(workbook, read_only=True, data_only=True)
    mids, products = [], []
    for row in _rows(wb[MID_SHEET]):
        mid = _mid(row.get('Combined Hex'))
        if not mid:
            continue
        mids.append({'mid': mid,
                     'spelled': _text(row.get('MID MSB LSB')),
                     'company': _text(row.get('Company / Organization')),
                     'rf': _text(row.get('RF Relevant?')),
                     'category': _text(row.get('Category')),
                     'width': _text(row.get('MID Width (bits)')),
                     'register': _text(row.get('Register Location')),
                     'notes': _text(row.get('Notes / Description')),
                     'source': _text(row.get('Source')),
                     'confidence': _text(row.get('Confidence Level'))})
    for row in _rows(wb[PRODUCT_SHEET]):
        mid = _mid(row.get('Combined Hex'))
        product = _text(row.get('Product Detail'))
        if not mid or not product:
            continue
        products.append({'product': product,
                         'mid': mid,
                         'company': _text(row.get('Company')),
                         'register': _text(row.get('Register Location')),
                         'pid': _text(row.get('Product ID Detail'))[:200],
                         'usid': _text(row.get('Default USID')),
                         'confidence': _text(row.get('Confidence'))})
    blob = Path(workbook).read_bytes()
    return {'source': {'workbook': Path(workbook).name,
                       'sha256': hashlib.sha256(blob).hexdigest(),
                       'sheets': [MID_SHEET, PRODUCT_SHEET],
                       'generated': datetime.now(timezone.utc).strftime('%Y-%m-%d'),
                       'note': 'Rows copied as text. Nothing is inferred: a field the sheet '
                               'leaves empty stays empty here.'},
            'mids': mids, 'products': products}


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    data = build(argv[1])
    out = Path(__file__).resolve().parent.parent / 'data' / 'mids.json'
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print('mids:', len(data['mids']), 'products:', len(data['products']), '->', out.name,
          out.stat().st_size, 'bytes')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
