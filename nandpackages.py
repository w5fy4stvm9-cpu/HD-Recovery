"""The four package buttons: his IPhone_Disk workbook, filtered by BGA package.

He asked for four buttons - BGA60, BGA70, BGA110, BGA315 - and pressing one shows the rows
in his workbook that carry that package. The table is generated from the workbook by
`tools/build_nand_packages.py`; nothing here is hand-written and nothing is derived.

A package string belongs to its base package: BGA110-S4E, BGA110-S5E and BGA110-S5E(Thick)
are BGA110 rows, BGA315-S5E and BGA315-S6E are BGA315 rows. The workbook also holds two
BGA52 rows and two rows with no package at all: those belong to none of the four buttons,
and the count is reported rather than hidden.

Every matrix cell is three states: true (√ supported), false (× not supported) and null
(not stated). A blank cell in the workbook stays null all the way to the page, because a
technician reading × believes a tool tried and failed.
"""
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = BASE / 'data' / 'nand_packages.json'

MISSING_DATA = ('Файл таблицы корпусов NAND отсутствует в этой установке или не читается: {path}. '
                'Переустановите программу официальным установщиком.')

BASES = ['BGA60', 'BGA70', 'BGA110', 'BGA315']

_CACHE = {}


def available():
    try:
        return DATA.is_file() and DATA.stat().st_size > 0
    except OSError:
        return False


def _unavailable():
    return {'status': 'unavailable', 'reason': MISSING_DATA.format(path=DATA),
            'missing_path': str(DATA)}


def load():
    """The table, read once and kept: it does not change while the program runs."""
    if 'data' in _CACHE:
        return _CACHE['data']
    data = json.loads(DATA.read_text(encoding='utf-8'))
    _CACHE['data'] = data
    return data


def payload():
    """Everything the page needs in one answer: the rows, the generations and the counts."""
    if not available():
        return _unavailable()
    try:
        data = load()
    except (OSError, ValueError):
        return _unavailable()
    meta = dict(data.get('meta') or {})
    rows = data.get('rows') or []
    # The page draws one table per button, so the rows are grouped once here rather than
    # filtered in the browser on every press.
    groups = {base: [] for base in BASES}
    for row in rows:
        base = row.get('base')
        if base in groups:
            groups[base].append(row)
    meta['shown'] = {base: len(items) for base, items in groups.items()}
    meta['unplaced'] = sum(1 for row in rows if row.get('base') not in BASES)
    return {'status': 'ok', 'meta': meta, 'generations': meta.get('generations') or [],
            'groups': groups}


def counts():
    """The number of rows under each button, and the ones under none of them."""
    if not available():
        return {}
    try:
        return dict((load().get('meta') or {}).get('counts') or {})
    except (OSError, ValueError):
        return {}
