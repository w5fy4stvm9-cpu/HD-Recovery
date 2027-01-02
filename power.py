"""What the phone says about charging right now, field by field, and where each one came from.

The bench question is narrow: is this phone taking current, how warm is the battery, how many
cycles has it done, and what is the charge voltage. Two reads answer it, both through tools this
program already spawns for device data - nothing new is added to the payload:

  * `ideviceinfo -q com.apple.mobile.battery` - the phone's own charging state. The approved
    capability matrix names this domain for its charging-state row (BatteryIsCharging,
    ExternalConnected, FullyCharged), and it is the one source that states the state instead of
    leaving it to be read out of a sign.
  * `idevicediagnostics ioregentry ...` - the battery entry, through gauge.read, which already
    merges AppleSmartBattery, IOPMPowerSource, AppleARMPMUCharger, the gas-gauge domain and the
    pack entry, and refuses a capacity whose unit it cannot establish.

What each field is, and why one can be absent:

  current      InstantAmperage, in mA. The sign is the phone's own: the matrix's current-draw
               row states that negative is discharge on Apple's gauge. The direction word shown
               beside the number comes from the phone's BatteryIsCharging when that answered,
               and from the sign alone when it did not - never from both guessed at once.
  voltage      Voltage, in mV.
  temperature  Temperature, converted to Celsius only where the source's unit is documented
               (gauge.HUNDREDTHS_SOURCES). Anywhere else the raw number travels with the reason
               `unit_unstated`, and the page prints it raw rather than as a converted value no
               source supports.
  cycles       CycleCount, the pack's own counter when it answered, exactly as gauge chooses.

A field that did not arrive is listed in `missing_fields` with the key that was looked for and
why it is not there: the entry answered without that key, or no entry answered at all. Nothing
here is computed into a value the phone did not send - no current out of a voltage, no
temperature out of a resistance, no "health" out of one number.

Mode: every field needs a booted, paired, unlocked phone. The diagnostics relay does not exist
in Recovery or DFU, so the card compares the mode this reading was taken in with the mode the
phone is in now, and prints the reading as last-known with its moment rather than as current.
"""
import re
from datetime import datetime

import core as c
import extensions as x
import gauge

# The fields the panel shows, in the order it names them. Each is answered by one of the two
# reads above; none of them is derived from another.
FIELDS = ('current_ma', 'temperature_c', 'cycle_count', 'voltage_mv')

# Why a field is not on the panel. Short tokens: the page turns each one into a sentence in the
# technician's language, and a token cannot drift into being a sentence of its own.
NOT_IN_ENTRY = 'not_in_entry'
NO_ANSWER = 'no_answer'
UNIT_UNSTATED = 'unit_unstated'

CHARGING_DOMAIN = 'com.apple.mobile.battery'


def _domain(root):
    """The phone's own battery domain as {key: text}, or {} when it did not answer.

    One call, not one per key: the domain prints every key it carries in a single answer.
    """
    try:
        udid = x.normal_id(root)
        tool = x.tool(root, 'ideviceinfo')
        rc, out = c.command([tool, '-u', udid, '-q', CHARGING_DOMAIN], c.env_for(root), 20)
    except Exception:  # noqa: BLE001 - no device, no engine: an empty answer, not a crash
        return {}
    if rc != 0:
        return {}
    return {key.strip(): value.strip() for key, value in
            re.findall(r'(?m)^([A-Za-z]+):[ \t]*([^\r\n]*)', out or '')}


def _flag(text):
    """The phone's own true/false, as a boolean, or None when it did not say."""
    word = str(text or '').strip().lower()
    if word in ('true', '1', 'yes'):
        return True
    if word in ('false', '0', 'no'):
        return False
    return None


def _number(text):
    try:
        return int(str(text).strip())
    except (TypeError, ValueError):
        return None


def _field(value, key, source, unit=''):
    return {'value': value, 'key': key, 'source': source, 'unit': unit}


def _direction(charging, current):
    """Which way the current is going, from the phone's flag first and the sign second."""
    if charging is True:
        return 'charging'
    if current is None:
        return ''
    if charging is False:
        return 'discharging' if current < 0 else ('idle' if current == 0 else '')
    # No flag: the matrix documents the sign on Apple's gauge, so negative and zero still answer.
    if current < 0:
        return 'discharging'
    if current == 0:
        return 'idle'
    return ''


def brief(answer, domain=None, mode='booted', at=None):
    """The battery card's numbers from one gauge answer, with the charging state beside them.

    The keys the card already reads keep their names and their meaning, so this stands in for
    the one-shot brief the device card took before; `fields` and `missing_fields` are the new
    half: one entry per number the panel shows, carrying the key it came from, and one entry per
    number that did not arrive, carrying the key that was asked for.
    """
    answer = answer or {}
    values = answer.get('values') or {}
    keys = values.get('keys') or {}
    sources = values.get('sources') or {}
    domain = domain or {}
    fields, missing = {}, []
    answered = bool(values)

    def absent(name, key, reason=None):
        missing.append({'name': name, 'key': key,
                        'reason': reason or (NOT_IN_ENTRY if answered else NO_ANSWER)})

    current = values.get('amperage')
    if current is not None:
        fields['current_ma'] = _field(int(current), keys.get('amperage', ''),
                                      sources.get('amperage', ''), 'mA')
    else:
        absent('current_ma', 'InstantAmperage')

    voltage = values.get('voltage')
    if voltage is not None:
        fields['voltage_mv'] = _field(int(voltage), keys.get('voltage', ''),
                                      sources.get('voltage', ''), 'mV')
    else:
        absent('voltage_mv', 'Voltage')

    temperature = values.get('temperature')
    celsius = gauge.temperature_celsius(values, values.get('temperature_source', ''))
    if celsius is not None:
        fields['temperature_c'] = _field(celsius, keys.get('temperature', ''),
                                         sources.get('temperature', ''), 'C')
    elif temperature is not None:
        # The number arrived and its unit did not: it is carried raw, and named as raw.
        fields['temperature_raw'] = _field(int(temperature), keys.get('temperature', ''),
                                           sources.get('temperature', ''), '')
        absent('temperature_c', 'Temperature', UNIT_UNSTATED)
    else:
        absent('temperature_c', 'Temperature')

    cycles = values.get('cycle_count')
    if cycles is not None:
        fields['cycle_count'] = _field(int(cycles), keys.get('cycle_count', ''),
                                       sources.get('cycle_count', ''), '')
    else:
        absent('cycle_count', 'CycleCount')

    charging = _flag(domain.get('BatteryIsCharging'))
    external = _flag(domain.get('ExternalConnected'))
    fully = _flag(domain.get('FullyCharged'))
    return {
        'state': 'reported' if values else 'empty',
        'mode': mode,
        'at': at or datetime.now().isoformat(timespec='seconds'),
        'cycle_count': values.get('cycle_count'),
        'cycle_count_pack': values.get('cycle_count_pack'),
        'cycle_count_entry': values.get('cycle_count_entry'),
        'design_capacity': values.get('design_capacity'),
        'full_charge_capacity': values.get('full_charge_capacity'),
        'capacity_ratio': values.get('capacity_ratio'),
        'max_capacity_percent': values.get('max_capacity_percent'),
        'temperature': values.get('temperature'),
        'temperature_celsius': celsius,
        'voltage': values.get('voltage'),
        'amperage': values.get('amperage'),
        'source': values.get('source', ''),
        'layout': values.get('layout', ''),
        'missing': values.get('missing') or list(gauge.WANTED),
        'fields': fields,
        'missing_fields': missing,
        'charging': charging,
        'external': external,
        'fully_charged': fully,
        'charge_percent': _number(domain.get('BatteryCurrentCapacity')),
        'direction': _direction(charging, current),
        # The charger's own report, when one is connected. Each number is the adapter's, not the
        # phone's, and the card that shows them says so; with no charger every one is None and
        # `present` is False, which is a phone on battery rather than a reading that failed.
        'adapter': {'watts': values.get('adapter_watts'),
                    'current_ma': values.get('adapter_current_ma'),
                    'voltage_mv': values.get('adapter_voltage_mv'),
                    'family': values.get('adapter_family'),
                    'present': any(values.get(name) is not None for name, _key, _unit in gauge.ADAPTER),
                    'source': 'AdapterDetails' if any(values.get(name) is not None
                                                      for name, _key, _unit in gauge.ADAPTER) else ''},
        'answered': list(answer.get('answered') or []),
        'reason': answer.get('reason', ''),
    }


def read(root, mode='booted', at=None):
    """One reading: the battery entry, the charging domain, and where each number came from.

    Never raises. A read that failed is a state with the reason on it, because a card that says
    nothing is indistinguishable from a phone that has nothing to say.
    """
    try:
        answer = gauge.read(root)
    except Exception as error:  # noqa: BLE001 - no engine, no device: a state, not a crash
        answer = {'state': 'empty', 'values': {}, 'reason': str(error)[:200]}
    return brief(answer, _domain(root), mode=mode, at=at)
