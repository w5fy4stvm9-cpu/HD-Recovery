"""The SysCfg component map: his workbook's twenty keys, read-only, as a reference page.

The page is a map, not a reader. It says what each SysCfg key means, its type, the UI field it
corresponds to, how strong the evidence is and the caveat that goes with it - and it never
prints a value beside a key, because this program has not read one. A reader that does not exist
is not invented to fill the column.

The workbook's own boundary travels with the data and the page prints it: the boot evidence is a
single device, iPhone12,1 on CPID 8030, and the file states that the boot image is not
generalised. So the page says the map is for the devices that support Purple/Diags mode and
names that one device as the evidence, rather than printing a support list the file does not
carry.
"""
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = BASE / 'data' / 'syscfg_map.json'

MISSING_DATA = ('Файл карты SysCfg отсутствует в этой установке или не читается: {path}. '
                'Переустановите программу официальным установщиком.')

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
    if 'data' in _CACHE:
        return _CACHE['data']
    data = json.loads(DATA.read_text(encoding='utf-8'))
    _CACHE['data'] = data
    return data


def payload():
    """The map as the page draws it: the keys, the rules and the boundary it was measured on."""
    if not available():
        return _unavailable()
    try:
        data = load()
    except (OSError, ValueError):
        return _unavailable()
    meta = dict(data.get('meta') or {})
    keys = data.get('keys') or []
    meta['shown'] = len(keys)
    return {'status': 'ok', 'meta': meta, 'keys': keys,
            'rules': data.get('rules') or [],
            'capability': data.get('capability') or [],
            'boot_evidence': data.get('boot_evidence') or [],
            'allowed_wording': data.get('allowed_wording') or [],
            'do_not_say': data.get('do_not_say') or []}


def uncertain_keys():
    """The keys whose type the workbook itself marks uncertain."""
    if not available():
        return []
    try:
        return list((load().get('meta') or {}).get('uncertain_types') or [])
    except (OSError, ValueError):
        return []
