"""Which approved rows a read we already have can fill, and the honest words for each one.

Nothing here measures anything by itself and nothing here invents a number: a row is filled only
from the source the approved matrix names for it, and a row whose source did not answer is left
out of the answer, so the screen keeps saying that row is unread rather than showing a blank or
a zero.

The matrix's own caveats travel with the values: a nominal capacity never answers for the
full-charge row, a capacity is never derived by dividing a percentage, a temperature whose unit
two sources disagree about is shown raw with both readings named, and a trusted-battery flag of
0 is "not verified" rather than "failed".
"""
import math
import re

BATTERY = 'Battery and charging'
STORAGE = 'Storage'
SOC = 'SoC, RAM and performance'

# The gauge keys that may stand for the full-charge row. NominalChargeCapacity is deliberately
# not one of them even though the gauge falls back to it: the matrix gives that figure its own row.
FULL_CHARGE_KEYS = ('FullChargeCapacity', 'AppleRawMaxCapacity')

CHARGING_KEYS = ('BatteryIsCharging', 'ExternalConnected', 'FullyCharged', 'ExternalChargeCapable')


def _leaf(key):
    """The plist key at the end of the path the gauge reports for a reading.

    The gauge now keeps the whole path a number was found at (`BatteryData.FullChargeCapacity`),
    because the same key name means different things at different depths on iOS 27. A row's
    source is still the key the matrix names, so the comparison is made on the leaf, and the
    path stays in the note where it tells the technician where the number was.
    """
    return str(key or '').rsplit('.', 1)[-1]


def _int(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _gb(size):
    """A size with its unit, isolated so an Arabic sentence does not put the unit before the number.

    The isolate characters are invisible: they only tell the renderer that "41.2 GB" is one
    left-to-right run inside a right-to-left sentence.
    """
    return '\u2066%.1f GB\u2069' % (size / 1073741824.0)


def _answer_lines(text):
    return {key: value.strip() for key, value in re.findall(r'(?m)^([A-Za-z0-9_]+):[ \t]*(.*)$', text or '')}


def _truth(value):
    return str(value).strip().lower() in ('true', '1', 'yes')


def _text(value):
    """A number or a key the phone wrote: shown exactly as it came."""
    return {'text': value}


def _key(source, **params):
    """A sentence from the catalogue: the page translates it in the reader's own language."""
    return {'key': source, 'params': {name: str(value) for name, value in params.items()}}


def _reading(value, note=None, caveat=False):
    return {'value': value, 'note': note or {}, 'caveat': caveat}


def battery_from_domain(text):
    """Rows 9 and 10 from `ideviceinfo -q com.apple.mobile.battery`, the source the matrix names."""
    lines = _answer_lines(text)
    out = {}
    flags = [(key, lines[key]) for key in CHARGING_KEYS if key in lines]
    if flags:
        connected = _truth(lines.get('ExternalConnected'))
        parts = [_key('Подключён к питанию' if connected else 'Не подключён к питанию')]
        if connected and _truth(lines.get('BatteryIsCharging')):
            parts.append(_key('Идёт заряд'))
        if connected and _truth(lines.get('FullyCharged')):
            parts.append(_key('Заряд завершён'))
        out[(BATTERY, 9)] = _reading({'parts': parts, 'join': ' · '},
                                     _text(' · '.join('%s=%s' % (key, value) for key, value in flags)))
    level = _int(lines.get('BatteryCurrentCapacity'))
    # A charge level is a percentage. A figure above 100 is not one, and printing it with a % sign
    # would turn a different quantity into a charge reading.
    if level is not None and 0 <= level <= 100:
        out[(BATTERY, 10)] = _reading(_text('%d%%' % level),
                                      _key('MaxCapacity на iOS 27 — это процент, а не ёмкость: делить нельзя.'))
    return out


def battery_from_gauge(answer):
    """Rows 1-8, 11 and 12 from the gauge read, each from the key the matrix names for it."""
    values = (answer or {}).get('values') or {}
    keys = values.get('keys') or {}
    sources = values.get('sources') or {}
    out = {}

    def note_for(name):
        node = sources.get(name, '')
        key = keys.get(name, '')
        return _key('Из записи {node}, ключ {key}', node=node, key=key) if node or key else {}

    design = _int(values.get('design_capacity'))
    if design is not None and _leaf(keys.get('design_capacity')) == 'DesignCapacity':
        out[(BATTERY, 1)] = _reading(_text('%d mAh' % design), note_for('design_capacity'))

    full = _int(values.get('full_charge_capacity'))
    if full is not None and _leaf(keys.get('full_charge_capacity')) in FULL_CHARGE_KEYS:
        out[(BATTERY, 2)] = _reading(_text('%d mAh' % full), note_for('full_charge_capacity'))

    nominal = _int(values.get('nominal_capacity'))
    if nominal is not None and _leaf(keys.get('nominal_capacity')) == 'NominalChargeCapacity':
        out[(BATTERY, 3)] = _reading(_text('%d mAh' % nominal), note_for('nominal_capacity'))

    if design and nominal:
        # The matrix's own formula, labelled as computed. It is not Settings' number and the row
        # says so instead of being presented as one.
        percent = int(math.ceil(nominal / float(design) * 100))
        out[(BATTERY, 4)] = _reading(
            _text('%d%%' % percent),
            _key('Посчитано по формуле из матрицы: NominalChargeCapacity / DesignCapacity ({nominal} / {design} mAh). Это не значение из Settings.',
                 nominal=nominal, design=design))

    cycles = _int(values.get('cycle_count'))
    if cycles is not None:
        out[(BATTERY, 5)] = _reading(_text('%d' % cycles), note_for('cycle_count'))

    amperage = _int(values.get('amperage'))
    if amperage is not None:
        out[(BATTERY, 6)] = _reading(_text('%d mA' % amperage), _key('Знак как у Apple: отрицательное значение — разряд.'))

    voltage = _int(values.get('voltage'))
    if voltage is not None:
        out[(BATTERY, 7)] = _reading(_text('%d mV' % voltage), note_for('voltage'))

    temperature = _int(values.get('temperature'))
    if temperature is not None:
        # Two sources disagree about the unit, so the raw number is shown and both readings are
        # named. A converted value here would be this program picking a side.
        out[(BATTERY, 8)] = _reading(
            _text('%d' % temperature),
            _key('Сырое число из plist. Источники расходятся в единице: pymobiledevice3 говорит о сотых долях градуса, матрица говорит о градусах Цельсия.'),
            caveat=True)

    serial = str(values.get('battery_serial') or '').strip()
    serial = serial if serial else ''
    if serial and keys.get('battery_serial'):
        out[(BATTERY, 11)] = _reading(_text(serial), note_for('battery_serial'))

    trusted = _int(values.get('trusted_battery'))
    if trusted is not None:
        text = 'TrustedBatteryEnabled = %d' % trusted
        passed = _int(values.get('auth_pass'))
        if passed is not None:
            text += ' · TrustedBatteryAuthPass = %d' % passed
        out[(BATTERY, 12)] = _reading(
            _text(text), _key('Значит iOS не запускает проверку на этой модели: «не проверено», а не «не прошло».') if trusted == 0 else {})
    return out


def storage_from_domain(text):
    """Row 1 from `ideviceinfo -q com.apple.disk_usage`, the two keys the matrix names."""
    lines = _answer_lines(text)
    total = _int(lines.get('TotalDataCapacity'))
    free = _int(lines.get('TotalDataAvailable'))
    if total is None or free is None:
        return {}
    return {(STORAGE, 1): _reading(
        _key('{free} свободно из {total}', free=_gb(free), total=_gb(total)),
        _key('TotalDataCapacity и TotalDataAvailable из com.apple.disk_usage.'))}


def soc_from_fields(fields):
    """Rows 1 and 2 from the lockdown identity the device card already reads."""
    fields = fields or {}
    out = {}
    chip = str(fields.get('chip_id') or '').strip()
    board = str(fields.get('board_id') or '').strip()
    if chip or board:
        parts = []
        if chip:
            parts.append('ChipID %s' % chip)
        if board:
            parts.append('BoardId %s' % board)
        detail = [str(fields.get(key) or '').strip() for key in ('hardware_platform', 'cpu', 'hardware')]
        extra = ' · '.join(part for part in detail if part)
        note = _key('ChipID, BoardId и HardwarePlatform из lockdown.')
        out[(SOC, 1)] = _reading(_text(' · '.join(parts)),
                                 {'parts': [note, _text(extra)]} if extra else note)
    version = str(fields.get('version') or '').strip()
    build = str(fields.get('build') or '').strip()
    if version or build:
        text = version + (' (%s)' % build if build else '')
        out[(SOC, 2)] = _reading(_text(text.strip()), _key('ProductVersion и BuildVersion из lockdown.'))
    return out


def build(fields=None, disk_text='', battery_text='', gauge_answer=None):
    """Every row this pass can fill, keyed by (card, row number). Rows left out stay unread."""
    readings = {}
    readings.update(battery_from_gauge(gauge_answer))
    readings.update(battery_from_domain(battery_text))
    readings.update(storage_from_domain(disk_text))
    readings.update(soc_from_fields(fields))
    return readings


def read(root):
    """The two domain answers the storage and charging rows rest on, one query each.

    A failed query is an empty answer with its reason kept, never a zero: a row with no answer
    stays unread and says why.
    """
    import core as c
    import extensions as x

    udid = x.normal_id(root)
    tool = x.tool(root, 'ideviceinfo')
    out = {'disk': '', 'battery': '', 'problems': []}
    for name, domain in (('disk', 'com.apple.disk_usage'), ('battery', 'com.apple.mobile.battery')):
        try:
            rc, text = c.command([tool, '-u', udid, '-q', domain], c.env_for(root), 30)
        except Exception as error:  # noqa: BLE001 - no phone is a state, not a crash
            out['problems'].append('%s: %s' % (domain, error))
            continue
        if rc == 0:
            out[name] = text or ''
        else:
            out['problems'].append('%s: exit %d' % (domain, rc))
    return out
