"""The name Apple sells a model as, for the ProductType the phone reports.

`device_names.json` is generated from a named public source and carries the URL, the date it
was read and the cross-check that was done against Apple's own page. One rule holds for every
lookup here: a ProductType the table does not carry gets no name at all. Nothing is derived
from the pattern, and a nearest match is never returned, because "iPhone 13" printed beside a
phone that is not one is worse than the identifier alone.
"""
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
TABLE = BASE / 'device_names.json'


def table():
    return json.loads(TABLE.read_text(encoding='utf-8'))


def marketing_name(product_type):
    """The name for this ProductType, or '' when the table has no row for it."""
    key = str(product_type or '').strip()
    if not key:
        return ''
    return table()['names'].get(key, '')
