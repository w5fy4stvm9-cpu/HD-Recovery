"""Sensor codes out of a panic log: the layer is decided before any code is mapped.

The workbook behind this module mixes three numbering spaces that look alike. The
router keeps them apart, because the same number means different things in each:

  sensor-array     the SMC bitmask, hex or a large decimal, from a "sensor array" line
  iboot-numeric    an iBoot panic number, decimal, from an "iBoot Panic :NNN" line
  named-sensor     a sensor name in words (mic1, prs0, tg0b)

An iBoot number is never looked up as a sensor code. A row that the workbook gives
twice with different meanings is not answered: the series is named and nothing is
shown, which is the only honest answer when the source contradicts itself.
"""
import json
import re

from i18n import t
from pathlib import Path

DATA = Path(__file__).resolve().parent / 'panic_sensors.json'
ORDER = {'High': 3, 'Medium': 2, 'Reference': 1, 'unclassified': 0, '': 0}
_cache = {}


def data():
    """The workbook tables, read once."""
    if 'value' not in _cache:
        try:
            _cache['value'] = json.loads(DATA.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            _cache['value'] = {'series': [], 'rows': [], 'unmapped': [], 'reference': [],
                               'keywords': [], 'contested': [], 'product_types': {}}
    return _cache['value']


def _number(token):
    raw = str(token or '').strip().lower()
    if raw.startswith('0x'):
        try:
            return int(raw, 16)
        except ValueError:
            return 0
    return int(raw) if re.fullmatch(r'\d{1,10}', raw) else 0


def route(text):
    """Which layer each number in the log belongs to, kept apart on purpose."""
    found = {'sensor': [], 'iboot': [], 'named': []}
    # The key and the value can both arrive quoted: a panicString that is itself JSON carries
    # "sensor array":"0x400000", and an unquoted pattern matches none of it.
    for match in re.finditer(r'(?i)sensor\s*array"?\s*:?\s*"?((?:0x[0-9a-f]+|\d+)(?:[\s,]+(?:0x[0-9a-f]+|\d+))*)', text or ''):
        for token in match.group(1).split():
            value = _number(token)
            if value and value not in found['sensor']:
                found['sensor'].append(value)
    for match in re.finditer(r'(?i)iBoot\s+panic\s*:?\s*(\d{1,10})', text or ''):
        value = int(match.group(1))
        if value and value not in found['iboot']:
            found['iboot'].append(value)
    for match in re.finditer(r'(?i)missing\s+sensor\(s\)\s*:\s*([A-Za-z0-9_, \-]{1,160})', text or ''):
        for name in re.split(r'[,\s]+', match.group(1).strip()):
            if name and name.lower() not in ('and', 'sensor', 'sensors') and name not in found['named']:
                found['named'].append(name)
    return found


def series_for(product):
    """The workbook's series for a ProductType, or '' when the map does not carry it."""
    match = re.search(r'iPhone\d{1,2},\d{1,2}', str(product or ''))
    if not match:
        return ''
    return data()['product_types'].get(match.group(0), '')


def _flat(text):
    return re.sub(r'[^a-z0-9]+', ' ', str(text or '').casefold()).strip()


def same_part(first, second):
    """True when two readings name the same part, allowing a case or a trailing word.

    The workbook writes the same component two ways in different sheets
    ("Charging circuit / PMIC path" and "Charging Circuit / PMIC"). That is not a
    contradiction, and saying it is would send a technician after the wrong thing.
    A reading that adds a different part still counts as different.
    """
    one, other = _flat(first), _flat(second)
    if not one or not other:
        return one == other
    if one == other:
        return True
    short, long = (one, other) if len(one) <= len(other) else (other, one)
    return long.startswith(short + ' ')


def _row(item):
    return {'series': item['series'], 'component': item['component'], 'confidence': item['confidence'],
            'action': item['action'], 'traces': item['traces'], 'source': item['source']}


def lookup(value, series='', model_known=True):
    """What the workbook says about one sensor-array value, for one series when it is known.

    When the phone's ProductType is not in the map at all, the code alone is all that is known:
    only the rows the workbook marks universal come back, never another series' part.
    """
    try:
        number = int(value)
    except (TypeError, ValueError):
        return {'code': '', 'decimal': 0, 'state': 'unknown', 'series': [], 'contested': [],
                'notes': [], 'reference': [], 'caution': ''}
    answer = {'code': hex(number), 'decimal': number, 'state': 'unknown', 'series': [],
              'contested': [], 'notes': [], 'reference': [], 'caution': ''}
    for item in data()['unmapped']:
        if item['decimal'] == number:
            # The workbook has a row for this bit even though it names no component.
            # Carry what it does say, so the card can show the guidance instead of a bare
            # "not mapped" and the tool stays as complete as the reference it came from.
            answer['state'] = 'unmapped'
            answer['code'] = item['code']
            answer['unmapped'] = {'series': item.get('series', ''), 'component': item.get('component', ''),
                                  'traces': item.get('traces', ''), 'action': item.get('action', '')}
            return answer
    rows = [item for item in data()['rows'] if item['decimal'] == number]
    if not rows:
        return answer
    answer['code'] = rows[0]['code']
    notes = [item for item in rows if item['series'] == 'MODEL-DEPENDENT']
    scoped = [item for item in rows if item['series'] != 'MODEL-DEPENDENT']
    if not model_known:
        # The model is not in the reference. Say that, keep the universal rows the code
        # carries on its own, and name no series-specific part at all.
        answer['state'] = 'model-unknown'
        answer['model_unknown'] = True
        chosen = [item for item in scoped if item['series'] == 'Universal (13+)']
        notes = []
    else:
        chosen = [item for item in scoped if item['series'] == series] if series else scoped
        if series and not chosen:
            chosen = scoped
            answer['caution'] = 'series-not-in-table'
    groups = {}
    for item in chosen:
        groups.setdefault(item['series'], []).append(item)
    for name, group in groups.items():
        components = []
        for item in group:
            if not any(same_part(item['component'], seen) for seen in components):
                components.append(item['component'])
        if len(components) > 1:
            answer['contested'].append({'series': name, 'components': components})
            continue
        best = max(group, key=lambda item: (ORDER.get(item['confidence'], 0), len(str(item['component']))))
        answer['series'].append(_row(best))
    for item in notes:
        answer['notes'].append({'series': item['series'], 'text': item['component'],
                                'confidence': item['confidence']})
    references = [item for item in data()['reference'] if item['decimal'] == number]
    answer['reference'] = references
    readings = []
    for item in references:
        if not any(same_part(item['component'], seen) for seen in readings):
            readings.append(item['component'])
    if len(readings) > 1 and not answer['caution']:
        answer['caution'] = 'reference-conflict' if not series else answer['caution']
    if answer['contested'] or answer['caution'] == 'reference-conflict':
        answer['state'] = 'contested'
    elif answer['series']:
        answer['state'] = 'ready'
    elif answer['state'] == 'model-unknown':
        pass                      # keep the flag: the code is known, the phone is not
    else:
        answer['state'] = 'contested' if answer['notes'] else 'unknown'
    return answer


def keyword(name):
    """The named-sensor table: a sensor name points at a part, never at a bitmask."""
    wanted = str(name or '').strip().lower()
    if not wanted:
        return None
    for item in data()['keywords']:
        head = item['keyword'].split('/')[0].strip().lower()
        if head and (head == wanted or head in wanted.split()):
            answer = dict(item)
            # One workbook row names no part of its own: it says "Same as above", which is
            # an instruction to the reader of the sheet, not a part. On screen it would be
            # a part name that means nothing, so the row keeps its meaning and loses it.
            if str(answer.get('part', '')).strip().lower().startswith('same as above'):
                answer['part'] = ''
                answer['part_refers_to_row'] = True
            return answer
    return None


def mentioned(text):
    """Keyword names that appear in the log as words, so a daemon name is not lost."""
    low = str(text or '').lower()
    hits = []
    for item in data()['keywords']:
        head = item['keyword'].split('/')[0].strip().lower()
        if head and re.search(r'(?<![a-z0-9])' + re.escape(head) + r'(?![a-z0-9])', low) and head not in hits:
            hits.append(head)
    return hits


def contested(name):
    """A keyword two workbooks read differently. Both readings are returned; neither wins."""
    wanted = str(name or '').strip().lower()
    if not wanted:
        return None
    for item in data()['contested']:
        key = item['keyword'].lower()
        if key == wanted or re.search(r'(?<![a-z0-9])' + re.escape(key) + r'(?![a-z0-9])', wanted):
            return item
    return None


def analyse(text, product='', chip=''):
    """Every layer the log carries, each answered by its own table.

    `chip` is what the capture states about its own silicon, when it states it. It is
    carried beside the answer and never used to pick a series: the sensor table is keyed
    by model, and a chip is not a model.
    """
    layers = route(text)
    series = series_for(product) or series_for(text)
    model_known = bool(series) or not str(product or '').strip()
    answer = {'series': series, 'model_unknown': not model_known, 'chip': chip,
              'sensor': [], 'iboot': [], 'named': [], 'contested': []}
    for value in layers['sensor']:
        answer['sensor'].append(lookup(value, series, model_known))
    for value in layers['iboot']:
        answer['iboot'].append({'value': value,
                                'note': t('Номера паник iBoot — отдельная таблица, это не коды датчиков.')})
    names = list(layers['named'])
    for name in mentioned(text):
        if layers['sensor'] and ('sensor array' in name or name.startswith('smc panic')):
            continue
        if name not in [item.lower() for item in names]:
            names.append(name)
    for name in names:
        item = keyword(name)
        found = contested(name)
        if found:
            answer['contested'].append(found)
            continue
        answer['named'].append({'name': name, 'part': item['part'] if item else '',
                                'action': item['action'] if item else '',
                                'known': bool(item)})
    return answer
