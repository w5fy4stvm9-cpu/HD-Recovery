"""iBoot panic codes: every reading the sources carry, kept apart on purpose.

The two workbooks behind this layer disagree on nine codes, and the master says of itself
that it is unverified by any log database. A repeated DEC is a collision point, not a
diagnosis, so this module never returns one answer for a code: it returns each source's
reading, with where it came from and how well it is evidenced, and what would settle it.
"""
import json
import re
from pathlib import Path

import devicetable

DATA = Path(__file__).resolve().parent / 'iboot_codes.json'
ORDER = {'numeric': 0, 'master': 1, 'case': 2, 'registry': 3}
_cache = {}


def data():
    if 'value' not in _cache:
        try:
            _cache['value'] = json.loads(DATA.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            _cache['value'] = {'codes': {}, 'strings': [], 'filemap': []}
    return _cache['value']


def parse_code(text):
    """A bare iBoot panic code from a technician: 224, 190, 536, or "iBoot Panic :190".

    iBoot panic codes are decimal. A 0x number is not one of them: it is a crash-log number
    out of a panic-full report, a different object, and answering it from this table would
    answer a question nobody asked. Returns the decimal the tables are keyed by, or 0 when
    the text holds no decimal code.
    """
    raw = str(text or '').strip()
    if not raw or is_crash_log(raw):
        return 0
    # "190:245" is the code and its offset; "iBoot Panic :190" is the code alone. The first
    # number in the text is the code in both, because the offset only ever follows a colon
    # that already had a number in front of it.
    numbers = re.findall(r'\d{1,10}', raw)
    return int(numbers[0]) if numbers else 0


def is_crash_log(text):
    """True when the text carries a 0x number, which belongs to a crash log and not to a code."""
    return bool(re.search(r'(?i)\b0x[0-9a-f]+', str(text or '')))


PRODUCT_TYPE = re.compile(r'(?i)\biPhone\s*\d{1,2}\s*,\s*\d{1,2}\b')
CHIP = re.compile(r'(?i)\bA1[0-9](?:\s*pro)?\b')
T_NUMBER = re.compile(r'(?i)\bT(\d{4})\b')
CPID = re.compile(r'(?i)(?:0x)?([0-9a-f]{4})\b')


def models():
    """Who names a chip: both sheets, kept apart, because they disagree from A14 up."""
    return list(data().get('models') or [])


def resolve_model(text):
    """What the model field names, and every sheet that says so.

    The sheets carry families, not ProductTypes, so a ProductType is answered with that fact
    and the four forms that do resolve, instead of a chip guessed for it.
    """
    raw = str(text or '').strip()
    out = {'input': raw, 'kind': 'none', 'chips': [], 'readings': [], 'conflict': False, 'reason': ''}
    if not raw:
        return out
    rows = models()
    if PRODUCT_TYPE.search(raw):
        out['kind'] = 'product_type'
        out['reason'] = 'product_type_not_in_sources'
        return out
    chip = CHIP.search(raw)
    if chip:
        out['kind'] = 'chip'
        out['chips'] = [re.sub(r'\s+', ' ', chip.group(0).upper())]
        out['readings'] = [row for row in rows if row['chip'].upper() == out['chips'][0]]
        return out
    t_number = T_NUMBER.search(raw)
    if t_number:
        out['kind'] = 't_number'
        out['readings'] = [row for row in rows if (row.get('t_number') or '').upper() == 'T' + t_number.group(1)]
        out['chips'] = sorted({row['chip'] for row in out['readings']})
        if not out['chips']:
            out['reason'] = 'not_in_sources'
        return out
    cpid = CPID.search(raw)
    if cpid:
        out['kind'] = 'cpid'
        out['readings'] = [row for row in rows if row['cpid'].lower() == cpid.group(1).lower()]
        out['chips'] = sorted({row['chip'] for row in out['readings']})
        out['conflict'] = len(out['chips']) > 1
        # Apple's own file decides. Where it names this chip for a model, the sheets' numbers
        # for it are not a second opinion: they are the ones Apple contradicts, so they are
        # recorded as corrected and not shown beside the answer. Where Apple has never read
        # this number, the sheets keep their disagreement and both readings stay.
        apple = devicetable.by_chip(cpid.group(1))
        out['apple_models'] = [row['product_type'] for row in apple]
        if apple:
            out['apple'] = [{'product_type': row['product_type'], 'chip': row['chip'],
                             'chip_name': row.get('chip_name', ''),
                             'chip_name_source': row.get('chip_name_source', ''),
                             'chip_name_confirmed': row.get('chip_name_confirmed'),
                             'board': row['board'],
                             'build': row['build'], 'ipsw_url': row['ipsw_url']} for row in apple]
            out['corrected'] = [{'source': row['source'], 'chip': row['chip'], 'cpid': row['cpid'],
                                 'family': row['family']} for row in out['readings']]
            out['readings'] = []
            out['chips'] = sorted({row.get('chip_name') or '' for row in apple} - {''})
            out['conflict'] = False
        else:
            # Apple's file has no model for this number, so there is no Apple line to carry a
            # name. The name a source gives the number is still worth showing, with its source,
            # because the technician typed the number and this is what is known about it.
            named = devicetable.chip_name(cpid.group(1))
            if named:
                out['chip_name'] = named['name']
                out['chip_name_source'] = named['source']
                out['chip_name_confirmed'] = named['confirmed']
                # the number he typed, so the line reads on its own without the Apple row
                out['chip_name_chip'] = '0x' + cpid.group(1).lower()
        if not out['chips'] and not out.get('chip_name'):
            out['reason'] = 'not_in_sources'
        return out
    needle = re.sub(r'(?i)\bfamily\b', '', raw).strip().lower()
    hits = [row for row in rows if needle and needle in row['family'].lower()]
    if hits:
        out['kind'] = 'family'
        out['readings'] = hits
        out['chips'] = sorted({row['chip'] for row in hits})
        out['conflict'] = len(out['chips']) > 1
        return out
    out['reason'] = 'not_recognised'
    return out


def derive_model(text):
    """The model a capture states about itself: its chip, else nothing at all.

    A panic report carries it twice, as CPID:8120 in the panic string and as
    "socId":"8120" in the metadata line, and both are the same number. Neither is a guess:
    the capture is saying which silicon it came from.
    """
    raw = str(text or '')
    found = re.search(r'(?i)CPID:(?:0x)?([0-9a-f]{4})', raw)
    if not found:
        found = re.search(r'(?i)"socId"\s*:\s*"?(?:0x)?([0-9a-f]{4,8})"?', raw)
    return '0x' + found.group(1).lower() if found else ''


def _scope_of(reading):
    """What a reading is scoped to: its SoC family, or its device, or nothing."""
    if reading.get('source') == 'numeric':
        return reading.get('soc', '')
    if reading.get('source') == 'case':
        return reading.get('device', '')
    return ''


def lookup(text, model=''):
    """Every reading for one code, and whether it was written for this model at all.

    The model is part of the key: a reading scoped to A16 is not an answer for an A15, and
    the answer says so instead of handing it over anyway.
    """
    code = parse_code(text)
    if is_crash_log(text):
        # A 0x value is a crash-log number. Say which object this is instead of answering it
        # as a code, and send the technician to the report it came from.
        return {'code': 0, 'known': False, 'conflict': False, 'settled': None, 'readings': [],
                'groups': [], 'in_scope': [], 'out_of_scope': [], 'soc': '', 'model': resolve_model(model),
                'settle': '', 'crash_log': True}
    entry = data()['codes'].get(str(code)) if code else None
    if not entry:
        return {'code': code, 'known': False, 'conflict': False, 'readings': [],
                'groups': [], 'in_scope': [], 'out_of_scope': [], 'soc': '',
                'model': resolve_model(model), 'settle': ''}
    resolved = resolve_model(model)
    chips = resolved['chips']
    readings = sorted(entry['readings'], key=lambda item: ORDER.get(item['source'], 9))
    for item in readings:
        scope = _scope_of(item)
        item['scope'] = scope
        if not scope:
            item['scope_state'] = 'any'          # not a claim about a model
        elif not chips:
            item['scope_state'] = 'unknown'      # scoped, but no model was given
        elif any(chip in scope.upper() for chip in chips):
            item['scope_state'] = 'in'
        elif item.get('source') == 'case' and any(chip in str(item.get('soc', '')).upper() for chip in chips):
            item['scope_state'] = 'in'
        else:
            item['scope_state'] = 'out'
    in_scope = [item for item in readings if item['scope_state'] in ('in', 'any')]
    out_scope = [item for item in readings if item['scope_state'] == 'out']
    groups = []
    if not chips:
        # No model: group by what each reading is scoped to, so nothing is blended.
        seen = {}
        for item in readings:
            label = item['scope'] or ''
            seen.setdefault(label, []).append(item)
        groups = [{'scope': label, 'readings': rows} for label, rows in seen.items()]
    settled = entry.get('settled') or None
    conflict = False if settled else bool(entry.get('conflict'))
    settle = ('Этот номер имеет несколько значений. Решают полный журнал, слой паники и модель с SoC, а не сам номер.'
              if conflict else
              'Этот код есть только в одном источнике, и он не проверен по снятым журналам.')
    return {'code': code, 'known': True, 'conflict': conflict, 'settled': settled, 'readings': readings,
            'groups': groups, 'in_scope': in_scope, 'out_of_scope': out_scope,
            'soc': ' · '.join(chips), 'model': resolved, 'settle': settle}


def strings():
    """The 76 UART panic phrases, by boot stage. Phrases, not captured device cases."""
    return list(data().get('strings') or [])


def filemap():
    """The boot-stage file:line map for A11 to A19. Reference, not a diagnosis."""
    return list(data().get('filemap') or [])
