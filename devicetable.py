"""What Apple itself says a model's silicon is: the chip and board IDs out of its BuildManifest.

`device_ids.json` is generated from Apple's own signed IPSWs with range requests: the ZIP tail
and the BuildManifest.plist inside it, never the whole file. Every row keeps the IPSW it came
from, its build and the moment it was read, so a reading can be re-checked against Apple
rather than trusted here.

This table answers one question and no other: which chip and board Apple ships for a model,
and which models carry a given chip. It does not carry sensor meanings, and a chip is not a
model: several ProductTypes share one chip, which is why nothing here is ever turned back into
a model by guessing.
"""
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent / 'device_ids.json'
_cache = {}


def data():
    if 'value' not in _cache:
        try:
            _cache['value'] = json.loads(DATA.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            _cache['value'] = {'rows': []}
    return _cache['value']


def rows():
    return list(data().get('rows') or [])


def generated_at():
    return str(data().get('generated_at') or '')


def by_product(product):
    """Apple's row for one ProductType, or None when Apple's table has not read that model."""
    wanted = str(product or '').strip()
    if not wanted:
        return None
    for row in rows():
        if row.get('product_type') == wanted:
            return row
    return None


def by_chip(chip):
    """Every model Apple gives this chip to, in ProductType order. Empty when it has none."""
    wanted = str(chip or '').strip().lower()
    if not wanted:
        return []
    if not wanted.startswith('0x'):
        wanted = '0x' + wanted
    return [row for row in rows() if str(row.get('chip', '')).lower() == wanted]
