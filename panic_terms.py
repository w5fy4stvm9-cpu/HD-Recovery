"""The workbook's panic wording in the technician's language, with the English kept beside it.

`panic_sensors_i18n.json` holds every row of the review table keyed by its
English text: Arabic, Russian, Chinese, Spanish, Portuguese and Vietnamese.
Thirteen rows are identifiers (part numbers, refdes, model names) and are
marked, so they are never translated and never duplicated.

The English is always shown, whatever the interface language is, because that
is the wording a technician searches in a schematic. `decorate` therefore adds
the localized value beside the English one instead of replacing it: the payload
keeps `component`, `action` and `traces` exactly as the workbook wrote them and
gains `component_l10n`, `action_l10n` and `traces_l10n` next to them, which is
also what the export carries.
"""
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent
TERMS = BASE / 'panic_sensors_i18n.json'

_rows = None


def rows():
    """Every review-table row, keyed by the workbook's English text."""
    global _rows
    if _rows is None:
        _rows = json.loads(TERMS.read_text(encoding='utf-8'))['rows']
    return _rows


def translate(text, code):
    """The row's wording in `code`, or None when it stays as the workbook wrote it."""
    if not text:
        return None
    row = rows().get(text)
    if not row or row.get('identifier'):
        return None
    value = str(row.get(code, '')).strip()
    if not value or value == text:
        return None
    return value


def _pair(entry, field, code):
    """Add `<field>_l10n` beside `<field>` when the row has a translation."""
    text = entry.get(field)
    localized = translate(text, code)
    if localized:
        entry[field + '_l10n'] = localized
    return entry


def decorate(payload, code):
    """Attach the localized wording to every workbook string in an analysis payload.

    Returns the same object, so the caller keeps the payload it already built.
    """
    if not isinstance(payload, dict) or not code:
        return payload
    # The analysis result is the sensors mapping itself; a whole tool payload wraps it.
    sensors = payload if 'sensor' in payload else payload.get('sensors')
    if not isinstance(sensors, dict):
        return payload
    for item in sensors.get('sensor') or []:
        for row in item.get('series') or []:
            for field in ('component', 'action', 'traces'):
                _pair(row, field, code)
        for note in item.get('notes') or []:
            _pair(note, 'text', code)
    for item in sensors.get('named') or []:
        _pair(item, 'part', code)
    for item in sensors.get('notes') or []:
        _pair(item, 'text', code)
    for item in sensors.get('contested') or []:
        for reading in item.get('readings') or []:
            for field in ('component', 'action'):
                _pair(reading, field, code)
        components = item.get('components') or []
        localized = [translate(name, code) for name in components]
        if any(localized):
            item['components_l10n'] = [localized[i] or components[i] for i in range(len(components))]
    return payload
