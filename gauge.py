"""The battery numbers the phone keeps about itself, read over the diagnostics relay.

A charge percentage says how full the cell is, not how much life is left in it. The numbers
that answer that are the cycle count, the capacity the battery was designed for against the
capacity it holds when full, and its temperature.

Where they live, and where each name comes from:

  * AppleSmartBattery, a single IORegistry entry, carries the battery's own serial, the cycle
    count and the capacities (libimobiledevice issue 1645, 2025-02-15, shows that node
    answering `idevicediagnostics ioregentry AppleSmartBattery` from the Windows tool);
  * the power-source entry AppleARMPMUCharger is the one older tools read, and it is the name
    libimobiledevice's own usage line gives;
  * IOPMPowerSource is the class pymobiledevice3 asks for, with capacities in
    milliampere-hours, Temperature in hundredths of a degree Celsius, and the note that newer
    iOS versions moved Temperature into the BatteryData of the AppleSmartBatteryPack entry;
  * the gas-gauge domain is the relay's other battery report, and the only unit it states is
    none, so a temperature from there stays raw.

Every source is asked and the answers are merged by key, because a model may publish the
capacities on one entry and the temperature on another. Each value keeps the name of the
source it came from, so the page can show it. Nothing is filled in from another key, and a
phone that answers none of them is described as silent rather than shown as healthy.
"""

import plistlib

import core as c

# The key names as the phone spells them, most specific first. Capacities moved between the
# entry and its BatteryData dictionary across iOS versions, so every dictionary in the answer
# is searched, not only the top one.
WANTED = (
    ('cycle_count', ('CycleCount',)),
    ('design_capacity', ('DesignCapacity',)),
    ('full_charge_capacity', ('FullChargeCapacity', 'AppleRawMaxCapacity', 'NominalChargeCapacity')),
    ('temperature', ('Temperature',)),
    ('level', ('CurrentCapacity',)),
    ('voltage', ('Voltage',)),
    ('amperage', ('InstantAmperage', 'Amperage')),
    ('battery_serial', ('Serial', 'BatterySerialNumber')),
)

# Asked in this order. A later source fills only the keys the earlier ones did not answer.
SOURCES = (
    ('entry:AppleSmartBattery', ('ioregentry', 'AppleSmartBattery')),
    ('entry:IOPMPowerSource', ('ioregentry', 'IOPMPowerSource')),
    ('entry:AppleARMPMUCharger', ('ioregentry', 'AppleARMPMUCharger')),
    ('domain:GasGauge', ('diagnostics', 'GasGauge')),
)
# Where newer iOS versions keep the temperature the power-source entry stopped publishing.
PACK = ('entry:AppleSmartBatteryPack', ('ioregentry', 'AppleSmartBatteryPack'))

# The sources whose temperature is documented in hundredths of a degree Celsius.
HUNDREDTHS_SOURCES = ('entry:IOPMPowerSource', 'entry:AppleARMPMUCharger', 'entry:AppleSmartBatteryPack')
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

    The tool prints an XML property list. Anything that is not one is an empty answer, not a
    crash and not a zero: a missing number must never read as a measured one.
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

    Only the sources whose unit is documented are converted; a value from any other source is
    returned as None so the page shows the raw number instead of a converted one the sources
    do not support.
    """
    raw = values.get('temperature')
    if raw is None or source not in HUNDREDTHS_SOURCES:
        return None
    return round(raw / 100.0, 2)


def _ask(root, args):
    import extensions as x

    udid = x.normal_id(root)
    tool = x.tool(root, 'idevicediagnostics')
    return c.command([tool, '-u', udid, *args], c.env_for(root), 60)


def read(root):
    """Ask every source once, merge what answered, and say where each number came from.

    Returns state 'reported' with the values, the per-field source map and the list of sources
    that answered, or 'empty' with every request that was tried and what each one did.
    """
    tried = []
    problems = []
    answered = []
    values = {}
    sources = {}
    for ident, args in SOURCES:
        tried.append(ident)
        try:
            rc, out = _ask(root, args)
        except Exception as e:  # noqa: BLE001 - no device, no engine: a state, not a crash
            problems.append('%s: %s' % (ident, e))
            continue
        got = parse(out)
        if not got:
            problems.append('%s: %s' % (ident, 'exit %d' % rc if rc else 'answered without the counters'))
            continue
        answered.append(ident)
        for name, value in got.items():
            if name not in values:
                values[name] = value
                sources[name] = ident
            elif name == 'temperature' and sources.get(name) not in HUNDREDTHS_SOURCES \
                    and ident in HUNDREDTHS_SOURCES:
                # A temperature whose unit is stated is worth more than one whose is not.
                values[name] = value
                sources[name] = ident
    if values and sources.get('temperature') not in HUNDREDTHS_SOURCES:
        tried.append(PACK[0])
        try:
            rc, out = _ask(root, PACK[1])
            got = parse(out)
            if 'temperature' in got:
                values['temperature'] = got['temperature']
                sources['temperature'] = PACK[0]
                if PACK[0] not in answered:
                    answered.append(PACK[0])
        except Exception as e:  # noqa: BLE001
            problems.append('%s: %s' % (PACK[0], e))
    if not values:
        return {'state': 'empty', 'source': '', 'values': {}, 'sources': {}, 'answered': [],
                'tried': tried, 'reason': '; '.join(problems)}
    temperature_source = sources.get('temperature', '')
    values['source'] = answered[0] if answered else ''
    values['sources'] = dict(sources)
    values['answered'] = list(answered)
    values['temperature_source'] = temperature_source
    values['temperature_unit'] = HUNDREDTHS if temperature_source in HUNDREDTHS_SOURCES else UNSTATED
    return {'state': 'reported', 'source': values['source'], 'values': values,
            'sources': dict(sources), 'answered': list(answered), 'tried': tried,
            'reason': '; '.join(problems)}
