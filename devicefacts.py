"""One place that reads the facts a booted, trusted phone will part with, and the thresholds we own.

Three of these facts are the phone's own numbers and are reported as they arrive: the battery
level, the cycle count, the capacity it was built with against what it holds now, the voltage,
the signed instantaneous current, the free space, the activation state. Two of the sentences
beside them are ours, and they are marked as ours in the code and on the page:

  * the charge-current bands. The phone reports a signed value in mA and says nothing about
    what it means. 500 mA and up is charging normally; 100 to 500 is low, and the sentence
    sends the technician to another cable and another charger first, because that is where a
    low reading usually comes from; under 100 mA no real charging is happening. In every case
    the number and its direction are printed before any sentence, and no band ever names a
    failed component. A technician who replaces a charging IC because our number told him to
    is a technician we cost money.
  * the free-space bands. Below 1 GB warns, below 200 MB names low free space as a likely
    cause of a boot loop, and the actual figure is printed beside the sentence every time.

Nothing here writes to the phone, and nothing here invents a value: a fact the phone did not
report is absent and the caller says so, rather than showing a zero that looks like a reading.
"""
import re

# Our thresholds, not the phone's. They are a judgement about what a technician should be
# told, and they belong to this program. Change them here, with the sentence they drive.
CHARGE_NORMAL_MA = 500
CHARGE_LOW_MA = 100
STORAGE_LOW_BYTES = 1_000_000_000          # 1 GB
STORAGE_CRITICAL_BYTES = 200_000_000       # 200 MB

CHARGE_BANDS = (
    # (key, sentence key the page turns into the technician's language)
    ('normal', 'charging_normally'),
    ('low', 'charging_low_try_cable_and_charger'),
    ('none', 'charging_not_happening'),
)

STORAGE_BANDS = (
    ('ok', 'storage_ok'),
    ('low', 'storage_low'),
    ('critical', 'storage_bootloop_cause'),
)

INT = re.compile(r'-?\d+')


def _int(value):
    """An integer the phone printed, or None. Never a guess and never a zero for silence."""
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    text = str(value).strip()
    match = INT.fullmatch(text)
    return int(match.group(0)) if match else None


def charge(amperage):
    """The signed current as the phone reported it, with the band that belongs to it.

    `direction` is read from the sign and nothing else: positive is current going in,
    negative is current coming out. A missing value is None, not zero.
    """
    ma = _int(amperage)
    if ma is None:
        return {'ma': None, 'direction': None, 'band': None, 'sentence': None}
    direction = 'in' if ma > 0 else ('out' if ma < 0 else 'none')
    if ma >= CHARGE_NORMAL_MA:
        band, sentence = 'normal', 'charging_normally'
    elif ma >= CHARGE_LOW_MA:
        band, sentence = 'low', 'charging_low_try_cable_and_charger'
    else:
        band, sentence = 'none', 'charging_not_happening'
    return {'ma': ma, 'direction': direction, 'band': band, 'sentence': sentence,
            'threshold': {'normal': CHARGE_NORMAL_MA, 'low': CHARGE_LOW_MA}}


def storage(free_bytes, total_bytes=None):
    """Free space in bytes with the band that belongs to it, and the figure to print."""
    free = _int(free_bytes)
    total = _int(total_bytes)
    if free is None:
        return {'free_bytes': None, 'free_gb': None, 'total_bytes': total, 'band': None,
                'sentence': None}
    if free < STORAGE_CRITICAL_BYTES:
        band, sentence = 'critical', 'storage_bootloop_cause'
    elif free < STORAGE_LOW_BYTES:
        band, sentence = 'low', 'storage_low'
    else:
        band, sentence = 'ok', 'storage_ok'
    return {'free_bytes': free, 'free_gb': round(free / 1_000_000_000, 2), 'total_bytes': total,
            'band': band, 'sentence': sentence,
            'threshold': {'low_bytes': STORAGE_LOW_BYTES, 'critical_bytes': STORAGE_CRITICAL_BYTES}}


def battery(fields):
    """The battery facts as the phone reported them, with the derived ones marked as derived.

    `fields` is what gauge.py and ideviceinfo already lift: level, cycle_count,
    design_capacity, full_charge_capacity, voltage, temperature, amperage.
    """
    out = {'level': _int(fields.get('level')), 'cycles': _int(fields.get('cycle_count')),
           'design_capacity': _int(fields.get('design_capacity')),
           'full_capacity': _int(fields.get('full_charge_capacity')),
           'voltage_mv': _int(fields.get('voltage')),
           'temperature': fields.get('temperature'),
           'charge': charge(fields.get('amperage')),
           'health_percent': None}
    design, full = out['design_capacity'], out['full_capacity']
    if design and full and design > 0:
        # Health is the phone's two numbers divided, so it is derived and labelled as such:
        # the phone reports capacities, not a health percentage.
        out['health_percent'] = round(full * 100.0 / design, 1)
        out['health_derived'] = True
    return out


def facts(identity=None, battery_fields=None, storage_free=None, storage_total=None):
    """One object for the page: identity as printed, battery, storage, activation.

    Identity comes from the lockdown answer as it arrived; nothing is normalised and no
    field is filled from a neighbour. Activation carries the limit in its own words because
    the phone can say Activated or Unactivated and cannot say whether Find My is on.
    """
    identity = dict(identity or {})
    return {
        'identity': identity,
        'battery': battery(battery_fields or {}),
        'storage': storage(storage_free, storage_total),
        'activation': {
            'state': identity.get('ActivationState') or '',
            'passcode_protected': identity.get('PasswordProtected') or '',
            # The limit is part of the fact, not a footnote: there is no lockdown key for
            # Find My or iCloud activation lock, so this program cannot answer it.
            'find_my_readable': False,
        },
    }
