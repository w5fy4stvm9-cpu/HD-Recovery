"""Restore error codes for the Errors view.

Read only. Nothing here touches a plan, a signing check or a restore: the view
answers "what can this code mean", and the update path keeps deciding exactly
as it did before the view existed.

The data comes from `error_codes.json`, which `tools/gen_error_codes.py` builds
from the technician workbook. Every text value in it is a key in
`translations.json`, so the answer comes back in the language the technician
chose and no sentence in this view is written in code.

A number printed with a 0x prefix is a different number from the decimal code
with the same digits (0x226 is 550, not 226), so hex literals are dropped
before anything is looked up and the two can never be folded together.
"""
import json
import re
from pathlib import Path

import i18n

BASE = Path(__file__).resolve().parent
DATA = BASE / 'error_codes.json'

# A pasted log line names its code after a word like "error", "code" or
# "panic". Anything else counts only when the number is a code we know, so
# sizes, versions, ports, ECIDs and percentages do not turn into lookups.
KEYWORD = re.compile(
    r'(?:error|err\b|code|status|result|amrerror|failed|failure|panic|'
    r'ошибк\w*|код\w*|паник\w*)[^0-9\-]{0,14}(-?\d{1,5})(?![\w%.:])', re.I)
BARE = re.compile(r'(?<![\w.#])(-?\d{1,5})(?![\w%.:])')
WHOLE = re.compile(r'^-?\d{1,5}$')
# A hex number is not the decimal code with the same digits: 0x226 is 550,
# not 226, and 0xE0 is not 224. Hex literals are removed before any lookup,
# so the two can never be folded together.
HEX = re.compile(r'\b0[xX][0-9a-fA-F]+\b')
# Log timestamps are not codes either: 21:04:11 must not offer 21 or 11.
TIMESTAMP = re.compile(r'\b\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d+)?\b')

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
    text = TIMESTAMP.sub(' ', HEX.sub(' ', text))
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
            'source': {'file': (entry.get('source') or {}).get('file'),
                       'sheet': (entry.get('source') or {}).get('sheet'),
                       'label': tr((entry.get('source') or {}).get('label')),
                       'meaning': tr((entry.get('source') or {}).get('meaning'))},
            'readings_source': ({'file': entry['readings_source'].get('file'),
                                 'label': tr(entry['readings_source'].get('label')),
                                 'meaning': tr(entry['readings_source'].get('meaning'))}
                                if entry.get('readings_source') else None),
            'not_apple': tr(entry.get('not_apple')),
            'app_reading': tr(entry.get('app_reading')),
            'readings': [{'name': tr(item.get('name')),
                          'context': tr(item.get('context')),
                          'confidence': tr(item.get('confidence'))}
                         for item in entry.get('readings', [])],
            'action': tr(entry.get('action')),
            'do_not_assume': tr(entry.get('do_not_assume')),
            'boundary': tr(entry.get('boundary')),
        })
    return result
