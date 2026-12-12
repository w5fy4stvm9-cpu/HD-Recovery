"""Restore error codes for the Errors view.

Read only. Nothing here touches a plan, a signing check or a restore: the view
answers "what can this code mean", and the update path keeps deciding exactly
as it did before the view existed.

The data comes from `error_codes.json`, which `tools/gen_error_codes.py` builds
from the technician workbook. Every text value in it is a key in
`translations.json`, so the answer comes back in the language the technician
chose and no sentence in this view is written in code.
"""
import json
import re
from pathlib import Path

import i18n

BASE = Path(__file__).resolve().parent
DATA = BASE / 'error_codes.json'

# A pasted log line names its code after a word like "error" or "code".
# Anything else counts only when the number is a code we know, so sizes,
# versions, ports, ECIDs and percentages do not turn into lookups.
KEYWORD = re.compile(
    r'(?:error|err\b|code|status|result|amrerror|failed|failure|ошибк\w*|код\w*)'
    r'[^0-9\-]{0,14}(-?\d{1,5})(?![\w%.:])', re.I)
BARE = re.compile(r'(?<![\w.:#])(-?\d{1,5})(?![\w%.:])')
WHOLE = re.compile(r'^-?\d{1,5}$')

_cache = None


def data():
    """Every code by number, plus the metadata the generator recorded."""
    global _cache
    if _cache is None:
        raw = json.loads(DATA.read_text(encoding='utf-8'))
        _cache = ({str(entry['code']): entry for entry in raw['codes']}, raw.get('meta', {}))
    return _cache


def known():
    return data()[0]


def extract(text):
    """The codes named by one input: a bare code, a list, or a log line."""
    text = (text or '').strip()
    if not text:
        return []
    if WHOLE.match(text):
        return [text]
    found = [match.group(1) for match in KEYWORD.finditer(text)]
    if not found:
        codes = known()
        found = [match.group(1) for match in BARE.finditer(text) if match.group(1) in codes]
    codes = []
    for code in found:
        if code not in codes:
            codes.append(code)
    return codes


def lookup(text, language=None):
    """What the workbook says about every code in `text`, in `language`."""
    catalog = i18n.catalog()

    def tr(key):
        return catalog.t(key, language) if key else None

    codes, _meta = data()
    result = {'query': (text or '').strip(), 'codes': [], 'unknown': []}
    for code in extract(text):
        entry = codes.get(code)
        if entry is None:
            result['unknown'].append(code)
            continue
        result['codes'].append({
            'code': entry['code'],
            'blocking': bool(entry['blocking']),
            'kind': tr('Блокирующая') if entry['blocking'] else tr('Информационная'),
            'blocking_reason': tr(entry.get('blocking_reason')),
            'stage': tr(entry.get('stage')),
            'confidence': tr(entry.get('confidence')),
            'domains': [{
                'name': tr(domain.get('name')),
                'context': tr(domain.get('context')),
                'do_not': tr(domain.get('do_not')),
                'confidence': tr(domain.get('confidence')),
                'class': domain.get('class'),
            } for domain in entry['domains']],
            'note': tr(entry.get('note')),
            'action': tr(entry.get('action')),
            'do_not_assume': tr(entry.get('do_not_assume')),
            'boundary': tr(entry.get('boundary')),
        })
    return result
