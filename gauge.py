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

iOS 27 changed the layout of that entry, not the readability of it (capax issue 2 and
Phosphor issue 86, both September 2026, show the same entry from two phones):

  * CycleCount is still a top-level number;
  * the milliampere-hour capacities moved into a nested BatteryData dictionary
    (DesignCapacity, FullChargeCapacity, NominalChargeCapacity), and AppleRawMaxCapacity or
    DesignCapacity may be absent altogether;
  * MaxCapacity and CurrentCapacity at the top level are percentages now, and so is the
    gas gauge's FullChargeCapacity. Read as mAh, a 100 there is how a phone came to be
    reported as a 100 mAh battery with 100% health.

So the layout is not assumed here. Every dictionary in the answer is searched, a capacity at
or below the percentage ceiling is never taken as milliampere-hours, the gas gauge's capacity
has to agree with the design capacity before it is used at all, and the ratio the page shows
is FullChargeCapacity against DesignCapacity, which is a capacity ratio and not the number
Settings calls Maximum Capacity. A phone that answers nothing is described as silent rather
than shown as healthy, and the fields it did not report are named one by one.

Two counters, not one. The entry's top level carries CycleCount, and the pack entry
AppleSmartBatteryPack carries the pack's own BatteryData.CycleCount. On a phone whose battery
or board has been through this bench the two can differ, and then two tools quote two numbers
for one battery with equal confidence. The pack's number is read beside the first and both are
returned, so the page can name the one it shows and the one it does not.
"""

import plistlib

import core as c

# The names a reading can carry. Everything outside this set is meta about the reading.
NAMES = ('cycle_count', 'design_capacity', 'full_charge_capacity', 'nominal_capacity',
         'max_capacity_percent', 'current_capacity_percent', 'current_capacity_mah',
         'temperature', 'voltage', 'amperage', 'battery_serial',
         'trusted_battery', 'auth_pass')

# The numbers the page shows, in the order it names the ones it did not get.
WANTED = ('cycle_count', 'design_capacity', 'full_charge_capacity', 'temperature',
          'voltage', 'amperage')

# A capacity at or below this is a percentage, never milliampere-hours: iOS 27 reports
# MaxCapacity and the gas gauge's FullChargeCapacity as 0-100, and no phone battery is 100 mAh.
PERCENT_CEILING = 100

# A gas-gauge capacity is accepted only when it agrees with the design capacity, because that
# domain states no unit and on iOS 27 it answers in percent.
GAS_GAUGE_RATIO = (0.4, 1.3)

# The key names as the phone spells them, most specific first. Capacities moved between the
# entry and its BatteryData dictionary across iOS versions, so every dictionary in the answer
# is searched, not only the top one.
CAPACITIES = (('design_capacity', ('DesignCapacity',)),
              ('full_charge_capacity', ('FullChargeCapacity', 'AppleRawMaxCapacity')),
              ('nominal_capacity', ('NominalChargeCapacity',)))
PERCENTAGES = ('max_capacity_percent', 'current_capacity_percent')
PLAIN = (('cycle_count', ('CycleCount',)),
         ('temperature', ('Temperature',)),
         ('voltage', ('Voltage',)),
         ('amperage', ('InstantAmperage', 'Amperage')),
         # The two the diagnostics matrix has its own row for. A zero is an answer here and not
         # a missing number: TrustedBatteryEnabled = 0 means iOS skips the battery check on this
         # model, which is "not checked", never "failed".
         ('trusted_battery', ('TrustedBatteryEnabled',)),
         ('auth_pass', ('TrustedBatteryAuthPass',)))

# The charger's own report, which sits inside the battery entry while a charger is connected.
# Absent with no charger is a state, not a missing number: a phone on battery has no adapter.
ADAPTER = (('adapter_watts', 'Watts', 'W'), ('adapter_current_ma', 'Current', 'mA'),
           ('adapter_voltage_mv', 'Voltage', 'mV'), ('adapter_family', 'FamilyCode', ''))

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


def _plist(text):
    """The answer as a dictionary, or None when it is not one.

    Anything that is not a property list is an empty answer, not a crash and not a zero: a
    missing number must never read as a measured one.
    """
    try:
        data = plistlib.loads((text or '').encode('utf-8'))
    except Exception:  # noqa: BLE001 - unreadable output is "no answer"
        return None
    return data if isinstance(data, dict) else None


def _entries(node, path=()):
    """Every (path, key, value) in the answer, so a number keeps the place it was found.

    The path is what separates a top-level percentage from a nested milliampere-hour: the
    same key name means different things at different depths on iOS 27.
    """
    if isinstance(node, dict):
        for key, value in node.items():
            yield path, str(key), value
            yield from _entries(value, path + (str(key),))
    elif isinstance(node, list):
        for index, item in enumerate(node):
            yield from _entries(item, path + (str(index),))


def _number(entries, keys, nested_first):
    """(value, path) of the first of `keys` that carries a number, or (None, '')."""
    for key in keys:
        found = [(path, value) for path, name, value in entries
                 if name == key and isinstance(value, (int, float)) and not isinstance(value, bool)]
        if not found:
            continue
        found.sort(key=lambda item: 0 if (bool(item[0]) == nested_first) else 1)
        path, value = found[0]
        return int(value), '.'.join(path + (key,))
    return None, ''


# The battery's serial is the one reading that is a string in the plist. A walk that only keeps
# numbers leaves its row permanently empty, which is what it did before the string pass existed.
TEXT = (('battery_serial', ('Serial', 'BatterySerialNumber')),)


def _string(entries, keys):
    """(value, path) of the first of `keys` that carries a non-empty string, or (None, '')."""
    for key in keys:
        for path, name, value in entries:
            if name == key and isinstance(value, str) and value.strip():
                return value.strip(), '.'.join(path + (key,))
    return None, ''


def capacity_ratio(design, full):
    """FullChargeCapacity against DesignCapacity, as a whole percentage, or None.

    This is a capacity ratio: it is not the number Settings calls Maximum Capacity, which is
    kept in the phone's own analytics and is not in this entry at all.
    """
    if not design or not full or design <= 0 or full <= 0:
        return None
    return int(round(full * 100.0 / design))


def layout(values):
    """Which shape the entry had: nested, flat, percent-only, or nothing to tell."""
    if values.get('design_capacity') or values.get('full_charge_capacity'):
        keys = values.get('keys') or {}
        if '.' in (keys.get('design_capacity') or '') or '.' in (keys.get('full_charge_capacity') or ''):
            return 'nested'
        return 'flat'
    if values.get('max_capacity_percent') is not None:
        return 'percent'
    return 'unknown'


def parse(text):
    """The battery numbers in one relay answer, as {name: integer} plus what they came from.

    The tool prints an XML property list. Capacities are searched for nested-first, because
    that is where iOS 27 keeps the milliampere-hour values; a number at or below the
    percentage ceiling is kept as a percentage under its own name and never as a capacity.
    """
    data = _plist(text)
    if data is None:
        return {}
    entries = list(_entries(data))
    values, keys, units = {}, {}, {}

    for name, names in PLAIN:
        value, path = _number(entries, names, nested_first=False)
        if value is not None:
            values[name] = value
            keys[name] = path

    for name, names in TEXT:
        value, path = _string(entries, names)
        if value is not None:
            values[name] = value
            keys[name] = path

    for name, names in CAPACITIES:
        value, path = _number(entries, names, nested_first=True)
        if value is not None and value > PERCENT_CEILING:
            values[name] = value
            keys[name] = path
            units[name] = 'mAh'

    # MaxCapacity is a percentage on iOS 27 and the full-charge capacity in mAh before it, so
    # the size of the number decides which one this is.
    value, path = _number(entries, ('MaxCapacity',), nested_first=False)
    if value is not None:
        if value <= PERCENT_CEILING:
            values['max_capacity_percent'] = value
            keys['max_capacity_percent'] = path
            units['max_capacity_percent'] = 'percent'
        elif 'full_charge_capacity' not in values:
            values['full_charge_capacity'] = value
            keys['full_charge_capacity'] = path
            units['full_charge_capacity'] = 'mAh'

    value, path = _number(entries, ('CurrentCapacity',), nested_first=False)
    if value is not None:
        if value <= PERCENT_CEILING:
            values['current_capacity_percent'] = value
            keys['current_capacity_percent'] = path
            units['current_capacity_percent'] = 'percent'
        else:
            values['current_capacity_mah'] = value
            keys['current_capacity_mah'] = path
            units['current_capacity_mah'] = 'mAh'

    for name, key, _unit in ADAPTER:
        for path, found, value in entries:
            if found == key and 'AdapterDetails' in path \
                    and isinstance(value, (int, float)) and not isinstance(value, bool):
                values[name] = int(value)
                keys[name] = '.'.join(path + (key,))
                break

    if not values:
        return {}
    values['keys'] = keys
    values['units'] = units
    values['layout'] = layout(values)
    ratio = capacity_ratio(values.get('design_capacity'), values.get('full_charge_capacity'))
    if ratio is not None:
        values['capacity_ratio'] = ratio
    values['missing'] = [name for name in WANTED if values.get(name) is None]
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


def _complete(values):
    """True when every number the page shows was read with a unit that is stated."""
    if any(values.get(name) is None for name in ('cycle_count', 'design_capacity',
                                                 'full_charge_capacity', 'voltage', 'amperage')):
        return False
    return values.get('temperature_unit') in (HUNDREDTHS,)


def read(root):
    """Ask every source once, merge what answered, and say where each number came from.

    Returns state 'reported' with the values, the per-field source map and the list of sources
    that answered, or 'empty' with every request that was tried and what each one did. The
    sources after the first complete answer are not asked: five processes per card read is
    not worth a number the entry already carried.
    """
    tried = []
    problems = []
    answered = []
    values = {}
    sources = {}
    keys = {}
    units = {}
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
        for name in NAMES:
            if got.get(name) is None:
                continue
            if name not in values:
                values[name] = got[name]
                sources[name] = ident
                keys[name] = (got.get('keys') or {}).get(name, '')
                units[name] = (got.get('units') or {}).get(name, UNSTATED)
            elif name == 'temperature' and sources.get(name) not in HUNDREDTHS_SOURCES \
                    and ident in HUNDREDTHS_SOURCES:
                # A temperature whose unit is stated is worth more than one whose is not.
                values[name] = got[name]
                sources[name] = ident
                keys[name] = (got.get('keys') or {}).get(name, '')
                units[name] = (got.get('units') or {}).get(name, UNSTATED)
        temperature_source = sources.get('temperature', '')
        values['temperature_unit'] = (HUNDREDTHS if temperature_source in HUNDREDTHS_SOURCES
                                      else UNSTATED)
        if _complete(values):
            break
    # The gas gauge states no unit, so its capacity is used only when it agrees with the
    # design capacity: on iOS 27 that domain answers 100, which is a percentage.
    if sources.get('full_charge_capacity') == 'domain:GasGauge':
        design = values.get('design_capacity')
        ratio = capacity_ratio(design, values.get('full_charge_capacity'))
        low, high = GAS_GAUGE_RATIO
        if ratio is None or not (low * 100 <= ratio <= high * 100):
            refused = values.pop('full_charge_capacity', None)
            sources.pop('full_charge_capacity', None)
            keys.pop('full_charge_capacity', None)
            units.pop('full_charge_capacity', None)
            problems.append('domain:GasGauge: FullChargeCapacity %s is not a capacity this phone agrees with'
                            % refused)
    # The pack entry answers two questions, so it is read once and both answers come from the
    # same reply: the temperature newer iOS versions moved there, and the pack's own counter.
    pack_values = None

    def read_pack():
        tried.append(PACK[0])
        try:
            rc, out = _ask(root, PACK[1])
        except Exception as e:  # noqa: BLE001
            problems.append('%s: %s' % (PACK[0], e))
            return {}
        return parse(out)

    if values and sources.get('temperature') not in HUNDREDTHS_SOURCES:
        pack_values = read_pack()
        if 'temperature' in pack_values:
            values['temperature'] = pack_values['temperature']
            sources['temperature'] = PACK[0]
            keys['temperature'] = (pack_values.get('keys') or {}).get('temperature', '')
            units['temperature'] = (pack_values.get('units') or {}).get('temperature', UNSTATED)
            if PACK[0] not in answered:
                answered.append(PACK[0])
    # The pack keeps a cycle counter of its own, and it is not always the number the entry's top
    # level carries: the same phone can show one count in AppleSmartBattery and another in the
    # pack's BatteryData, which is how two tools read two different counts off one battery and
    # both quote the phone. Both are read, and the page names the second one beside the first
    # instead of leaving the technician to guess which counter he is looking at.
    if values.get('cycle_count') is not None:
        if pack_values is None:
            pack_values = read_pack()
        if pack_values.get('cycle_count') is not None:
            # The pack's counter is the battery's own: it is the cell's gauge, and it is the
            # number the phone's own battery screen and every reference tool show. When the
            # entry's top level says something else, that number keeps its own name instead of
            # being averaged away, so the row can lead with the battery's count and still show
            # what the other counter says.
            pack_count = pack_values['cycle_count']
            values['cycle_count_pack'] = pack_count
            sources['cycle_count_pack'] = PACK[0]
            keys['cycle_count_pack'] = (pack_values.get('keys') or {}).get('cycle_count', '')
            if values.get('cycle_count') is not None and values['cycle_count'] != pack_count:
                values['cycle_count_entry'] = values['cycle_count']
                sources['cycle_count_entry'] = sources.get('cycle_count', '')
                keys['cycle_count_entry'] = keys.get('cycle_count', '')
                values['cycle_count'] = pack_count
                sources['cycle_count'] = PACK[0]
                keys['cycle_count'] = keys.get('cycle_count_pack', '')
            if PACK[0] not in answered:
                answered.append(PACK[0])
    if not values:
        return {'state': 'empty', 'source': '', 'values': {}, 'sources': {}, 'answered': [],
                'tried': tried, 'reason': '; '.join(problems)}
    ratio = capacity_ratio(values.get('design_capacity'), values.get('full_charge_capacity'))
    if ratio is not None:
        values['capacity_ratio'] = ratio
    temperature_source = sources.get('temperature', '')
    values['source'] = answered[0] if answered else ''
    values['sources'] = dict(sources)
    values['answered'] = list(answered)
    values['keys'] = dict(keys)
    values['units'] = dict(units)
    values['temperature_source'] = temperature_source
    values['temperature_unit'] = (HUNDREDTHS if temperature_source in HUNDREDTHS_SOURCES
                                  else UNSTATED)
    values['layout'] = layout(values)
    values['missing'] = [name for name in WANTED if values.get(name) is None]
    return {'state': 'reported', 'source': values['source'], 'values': values,
            'sources': dict(sources), 'answered': list(answered), 'tried': tried,
            'reason': '; '.join(problems)}
