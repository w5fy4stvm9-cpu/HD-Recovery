"""The battery card: twelve rows, each with its number, the key it came from, and its caveat.

The matrix's battery card is the one with the most numbers, and almost every one of them has a
rule attached that a card can get wrong. Those rules are not re-invented here: the rows are built
by matrix_readings, which already refuses a nominal capacity as the full-charge figure, refuses to
divide a percentage into mAh, shows a temperature whose unit two sources disagree about as the raw
number with both readings named, and calls TrustedBatteryEnabled = 0 "not verified" rather than
"failed". What this module adds is the card's own contract: every row in the matrix's order with
its number and mode, a value only where a key actually answered, and for a row that did not, the
key names the matrix gives it and the reason instead of a blank.

Two things this card will not do. It will not print a health percentage as Settings' "Maximum
Capacity": the row is labelled computed and carries both mAh inputs. And it will not turn an
absent key into a zero: an absent field is "not reported", which is what the matrix says it is.
"""
import matrix_readings as m

CARD = m.BATTERY

# The card's rows in the matrix's own order, with the field each one shows and its mode letter.
ROWS = (
    (1, 'design_capacity', 'U'),
    (2, 'full_charge_capacity', 'U'),
    (3, 'nominal_capacity', 'U'),
    (4, 'health', 'U'),
    (5, 'cycle_count', 'U'),
    (6, 'current_draw', 'U'),
    (7, 'voltage', 'U'),
    (8, 'temperature', 'U'),
    (9, 'charging_state', 'U'),
    (10, 'charge_level', 'U'),
    (11, 'battery_serial', 'U'),
    (12, 'battery_auth', 'U'),
)
FIELD_OF = {number: field for number, field, _mode in ROWS}

# The keys the matrix names for each row, printed when a row is not read so the technician can see
# what was asked for. These are the matrix's own source strings, not an addition.
SOUGHT = {
    1: 'AppleSmartBattery: BatteryData.DesignCapacity (iOS 27) or DesignCapacity (older)',
    2: 'AppleSmartBattery: BatteryData.FullChargeCapacity (iOS 27) or AppleRawMaxCapacity (older)',
    3: 'AppleSmartBattery: BatteryData.NominalChargeCapacity',
    4: 'Computed from NominalChargeCapacity and DesignCapacity',
    5: 'AppleSmartBattery: CycleCount',
    6: 'GasGauge / battery monitor: InstantAmperage or Amperage',
    7: 'GasGauge / battery monitor: Voltage',
    8: 'GasGauge / battery monitor: Temperature',
    9: 'com.apple.mobile.battery: BatteryIsCharging, ExternalConnected, ExternalChargeCapable, FullyCharged',
    10: 'AppleSmartBattery: CurrentCapacity with MaxCapacity as the scale',
    11: 'AppleSmartBattery: Serial',
    12: 'AppleBatteryAuth: TrustedBatteryEnabled, TrustedBatteryAuthPass',
}
# The rows the gauge answers, and the rows the battery domain answers. A row whose source was
# never reached is a different sentence from a row whose source answered without that key.
GAUGE_ROWS = (1, 2, 3, 4, 5, 6, 7, 8, 11, 12)
DOMAIN_ROWS = (9, 10)


def _field(number, state, value=None, note=None, caveat=False, reason='', source=''):
    return {'key': FIELD_OF[number], 'n': number, 'mode': dict((n, mo) for n, _f, mo in ROWS)[number],
            'state': state, 'value': value or {}, 'note': note or {}, 'caveat': bool(caveat),
            'reason': reason, 'source': source, 'sought': SOUGHT.get(number, '')}


def record(root):
    """The twelve rows: read where a key answered, and honestly absent where it did not."""
    import gauge

    try:
        answer = gauge.read(root)
    except Exception as error:  # noqa: BLE001 - a silent gauge is a state, not a crash
        answer = {'state': 'empty', 'values': {}, 'sources': {}, 'problems': [str(error)[:200]]}
    try:
        domains = m.read(root)
    except Exception as error:  # noqa: BLE001 - same for the domain answer
        domains = {'battery': '', 'problems': [str(error)[:200]]}

    readings = m.build({}, '', domains.get('battery') or '', answer)
    sources = (answer.get('values') or {}).get('sources') or {}
    gauge_silent = answer.get('state') != 'reported'
    domain_silent = not (domains.get('battery') or '').strip()

    fields = []
    for number, _field_name, _mode in ROWS:
        reading = readings.get((CARD, number))
        if reading:
            fields.append(_field(number, 'read', reading.get('value'), reading.get('note'),
                                 reading.get('caveat'), source=sources.get(
                                     _SOURCE_NAME.get(number, ''), '')))
            continue
        # Not read. Which reason depends on whether its source was reached at all.
        silent = gauge_silent if number in GAUGE_ROWS else domain_silent
        fields.append(_field(number, 'no-answer' if silent else 'not-reported',
                             reason='source-silent' if silent else 'key-not-returned'))

    return {'fields': fields,
            'nodes': {'gauge': {'state': answer.get('state') or 'empty',
                                'answered': answer.get('answered') or [],
                                'problems': (answer.get('problems') or [])[:3]},
                      'domain': {'state': 'reported' if not domain_silent else 'empty',
                                 'problems': (domains.get('problems') or [])[:3]}}}


# The gauge's own field name for each row, so a read row can print which source answered it.
_SOURCE_NAME = {1: 'design_capacity', 2: 'full_charge_capacity', 3: 'nominal_capacity',
                5: 'cycle_count', 6: 'amperage', 7: 'voltage', 8: 'temperature',
                11: 'battery_serial', 12: 'trusted_battery'}
