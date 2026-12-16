"""The battery numbers the phone keeps about itself, read over the diagnostics relay.

A charge percentage says how full the cell is, not how much life is left in it. The
numbers that answer that are the cycle count, the capacity the battery was designed for
against the capacity it holds when full, and its temperature. They sit in the power-source
entry of the phone's IORegistry, and the relay answers that entry on request.

Where the key names and their units come from: pymobiledevice3,
services/diagnostics.py, BatteryInfo.from_ioregistry and get_battery. It asks the relay
for EntryClass IOPMPowerSource, reads capacities in milliampere-hours, Temperature in
hundredths of a degree Celsius, and notes that newer iOS versions moved Temperature off
the entry into the BatteryData of the AppleSmartBatteryPack entry. libimobiledevice's own
tool asks by entry name rather than by class, so that is what this module asks for, and
the answer is read by key name, never by position.

Nothing is filled in from another key. A key the phone does not send stays absent, and the
page says the phone did not report it.
"""

import plistlib

import core as c

# The key names as the phone spells them, most specific first. Capacities moved between
# the entry and its BatteryData dictionary across iOS versions, so every dictionary in the
# answer is searched, not only the top one.
WANTED = (
    ('cycle_count', ('CycleCount',)),
    ('design_capacity', ('DesignCapacity',)),
    ('full_charge_capacity', ('FullChargeCapacity', 'AppleRawMaxCapacity', 'NominalChargeCapacity')),
    ('temperature', ('Temperature',)),
    ('level', ('CurrentCapacity',)),
    ('voltage', ('Voltage',)),
    ('amperage', ('InstantAmperage', 'Amperage')),
)

# What is asked, in order, and what an answer from each one means. The power-source entry
# is the source the research names. The gas-gauge domain is the relay's other battery
# report and is asked second, so a phone that answers neither is described as silent
# rather than shown as healthy.
SOURCES = (
    ('entry:IOPMPowerSource', ('ioregentry', 'IOPMPowerSource')),
    ('domain:GasGauge', ('diagnostics', 'GasGauge')),
)
# Where newer iOS versions keep the temperature the entry stopped publishing.
PACK = ('entry:AppleSmartBatteryPack', ('ioregentry', 'AppleSmartBatteryPack'))

# A temperature from the power-source entry is in hundredths of a degree Celsius. The
# gas-gauge domain does not state a unit anywhere the sources name, so it stays raw.
HUNDREDTHS = 'celsius_hundredths'
UNSTATED = 'unstated'


def _walk(node, out):
    """Every number in the answer, by the key it was found under, first one wins."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key not in out and isinstance(value, (int, float)) and not isinstance(value, bool):
                out[key] = value
            _walk(value, out)
    elif isinstance(node, list):
        for item in node:
            _walk(item, out)


def parse(text):
    """The battery numbers in one relay answer, as {name: integer}.

    The tool prints an XML property list. Anything that is not one is an empty answer, not
    a crash and not a zero: a missing number must never read as a measured one.
    """
    try:
        data = plistlib.loads((text or '').encode('utf-8'))
    except Exception:  # noqa: BLE001 - unreadable output is "no answer"
        return {}
    flat = {}
    _walk(data, flat)
    values = {}
    for name, keys in WANTED:
        for key in keys:
            if key in flat:
                values[name] = int(flat[key])
                break
    return values


def temperature_celsius(values, source):
    """The temperature in degrees Celsius, or None when the unit is not established.

    Only the power-source entry is documented in hundredths; a value from any other source
    is returned as None here so the page shows the raw number instead of a converted one
    the sources do not support.
    """
    raw = values.get('temperature')
    if raw is None or source != 'entry:IOPMPowerSource':
        return None
    return round(raw / 100.0, 2)


def _ask(root, args):
    import extensions as x

    udid = x.normal_id(root)
    tool = x.tool(root, 'idevicediagnostics')
    return c.command([tool, '-u', udid, *args], c.env_for(root), 60)


def read(root):
    """Read the battery numbers once, and say which request answered.

    Returns state 'reported' with the values and the source that gave them, or 'empty' with
    every request that was tried and what each one did. A phone that answers nothing is
    reported as silent; it is never reported as a healthy battery.
    """
    tried = []
    problems = []
    values = {}
    source = ''
    for ident, args in SOURCES:
        tried.append(ident)
        try:
            rc, out = _ask(root, args)
        except Exception as e:  # noqa: BLE001 - no device, no engine: a state, not a crash
            problems.append('%s: %s' % (ident, e))
            continue
        got = parse(out)
        if got:
            values, source = got, ident
            break
        problems.append('%s: %s' % (ident, 'exit %d' % rc if rc else 'answered without the counters'))
    if values and 'temperature' not in values:
        tried.append(PACK[0])
        try:
            rc, out = _ask(root, PACK[1])
            got = parse(out)
            if 'temperature' in got:
                values['temperature'] = got['temperature']
                values['temperature_source'] = PACK[0]
        except Exception as e:  # noqa: BLE001
            problems.append('%s: %s' % (PACK[0], e))
    if not values:
        return {'state': 'empty', 'source': '', 'values': {}, 'tried': tried,
                'reason': '; '.join(problems)}
    values['source'] = source
    values['temperature_unit'] = HUNDREDTHS if source == 'entry:IOPMPowerSource' else UNSTATED
    return {'state': 'reported', 'source': source, 'values': values, 'tried': tried,
            'reason': '; '.join(problems)}
