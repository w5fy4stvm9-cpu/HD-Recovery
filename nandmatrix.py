"""The NAND_Query compatibility matrix: his sheet's own table, for the NAND page.

He keeps this table outside the program, generated from the live Google Sheet
`NAND_Compatibility_Master_2026-12-17` by `build-data.py` (schema `nand-query/1`):
one row per NAND chip, one column per model family, and in each cell what the part
can do on that family — read and format, read only, or nothing.

The file beside this module is that generator's output, cut to the fields the page
reads by `tools/build_nand_matrix.py`. It is never hand-edited: a value that is not
in the sheet is not in the table, and a blank cell means unknown, not incompatible.

The page asks for it once, through the bridge, the first time the NAND page opens.
Keeping it out of `ui.html` is deliberate: 454 rows inside a page that already carries
every other screen would be parsed on every start, for a table most starts never open.
"""
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = BASE / 'data' / 'nand_matrix.json'

# The same sentence the part-number record uses for the same fault, with this table's
# name in front of it: a file that did not ship is an installation fault, not an answer.
MISSING_DATA = ('Файл таблицы NAND_Query отсутствует в этой установке или не читается: {path}. '
                'Переустановите программу официальным установщиком.')

_CACHE = {}


def available():
    """Whether the table this page reads is installed beside the code."""
    try:
        return DATA.is_file() and DATA.stat().st_size > 0
    except OSError:
        return False


def _unavailable():
    return {'status': 'unavailable', 'reason': MISSING_DATA, 'missing_path': str(DATA)}


def payload():
    """The whole table, parsed once per copy of the file. Never raises.

    The page draws rows, filters and the key from this and from nothing else, so an
    installation without the file says which file it looked for instead of showing an
    empty table that reads as "no chip is compatible with anything".
    """
    try:
        stamp = (str(DATA), DATA.stat().st_mtime_ns)
    except OSError:
        return _unavailable()
    cached = _CACHE.get(stamp)
    if cached is not None:
        return cached
    try:
        data = json.loads(DATA.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return _unavailable()
    if not isinstance(data, dict) or not data.get('rows') or not data.get('generations'):
        return _unavailable()
    data['status'] = 'ok'
    _CACHE.clear()
    _CACHE[stamp] = data
    return data
