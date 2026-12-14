"""Read the phone's component and battery records through the diagnostics relay.

The relay (com.apple.mobile.diagnostics_relay) answers in a normal paired session, which is
the same state the device card already needs: connected, unlocked, trusted. Nothing here
puts the phone into another mode.

Two things this module refuses to do, because the interface must not do them either:
- It never invents a value. A field the node does not carry comes back with `present`
  false, so the card can say "not available in this mode" in that spot.
- It never passes a derived number off as a reading. Health percent is arithmetic on two
  readings and carries `computed=True` with the two values it came from.
"""
import plistlib
import subprocess

# Node names are the relay's own keys for `ioregentry`. AppleSmartBattery carries the
# battery records; AppleARMPMUCharger carries the charger side. Both are named in
# libimobiledevice issue 1645 and in idevicediagnostics' own help
# (tools/idevicediagnostics.c, CMD_IOREGISTRY_ENTRY).
BATTERY_NODE = 'AppleSmartBattery'
CHARGER_NODE = 'AppleARMPMUCharger'

# Battery fields, in the order the reference page lists them. Left side is our field id,
# right side is the list of keys we will accept from the node, most specific first. A node
# that carries none of them yields present=False rather than a zero.
BATTERY_FIELDS = (
    ('design_capacity', ('DesignCapacity',)),
    ('current_capacity', ('AppleRawCurrentCapacity', 'CurrentCapacity')),
    ('max_capacity', ('AppleRawMaxCapacity', 'MaxCapacity')),
    ('cycle_count', ('CycleCount',)),
    ('temperature', ('Temperature',)),
    ('voltage', ('Voltage',)),
    ('serial', ('Serial', 'BatterySerialNumber')),
)

CHARGER_FIELDS = (
    ('charging', ('IsCharging',)),
    ('external_connected', ('ExternalConnected',)),
    ('watts', (('AdapterDetails', 'Watts'),)),
    ('adapter_voltage', (('AdapterDetails', 'Voltage'),)),
    ('adapter_current', (('AdapterDetails', 'Current'),)),
)


def _dig(d, path):
    cur = d
    for part in path:
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def parse_entry(raw):
    """Parse what `idevicediagnostics ioregentry <node>` prints.

    The tool prints an XML plist for the entry. Anything that is not a plist raises,
    because a silent empty dict would render as a card full of dashes on a phone that
    actually answered.
    """
    data = raw if isinstance(raw, bytes) else raw.encode('utf-8')
    if not data.strip():
        raise ValueError('ioregentry printed nothing')
    try:
        node = plistlib.loads(data)
    except Exception as exc:  # noqa: BLE001 - re-raised with the reason kept
        raise ValueError('ioregentry did not print a plist: %s' % exc)
    if not isinstance(node, dict):
        raise ValueError('ioregentry printed %s, not a dictionary' % type(node).__name__)
    return node


def fields_from(node, spec):
    """Pull the spec'd fields out of one node. Absent stays absent."""
    out = []
    for field_id, keys in spec:
        value, used = None, None
        for key in keys:
            value = _dig(node, (key,) if isinstance(key, str) else key)
            if value is not None:
                used = key if isinstance(key, str) else '.'.join(key)
                break
        out.append({'id': field_id, 'key': used, 'value': value, 'present': value is not None})
    return out


def health(current, design):
    """Current over design, marked as arithmetic rather than a reading.

    Design capacity is the denominator the phone reports for a new cell; the ratio is our
    division, so the caller shows it as computed and shows both inputs beside it.
    """
    try:
        current, design = int(current), int(design)
    except (TypeError, ValueError):
        return None
    if design <= 0 or current < 0:
        return None
    return {'percent': round(current * 100.0 / design, 1), 'computed': True,
            'from': {'current_capacity': current, 'design_capacity': design}}


# A charge rate below this is what the reference tool calls slow. The number is ours, so
# the interface states it beside the value instead of repeating the tool's label as if the
# phone had said it.
SLOW_WATTS = 5.0


def charge_state(node):
    """Live charge state and wattage from the charger node, or an explicit absence."""
    rows = {row['id']: row for row in fields_from(node, CHARGER_FIELDS)}
    charging = rows['charging']['value']
    watts = rows['watts']['value']
    out = {'charging': charging, 'watts': watts,
           'present': charging is not None or watts is not None}
    if isinstance(watts, (int, float)) and watts > 0:
        out['slow'] = watts < SLOW_WATTS
        out['slow_threshold_watts'] = SLOW_WATTS
    else:
        # No adapter wattage: say so rather than hold the last number on screen.
        out['slow'] = None
        out['slow_threshold_watts'] = SLOW_WATTS
    return out
