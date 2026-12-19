"""The radios card: identity and state a paired phone reports, and the rows no PC can measure.

The approved matrix's own shape for this card: five rows are reads over the paired, unlocked
link, and two are marked "not measurable from a PC in any mode". So this card is mostly honest
absences, and it says that on the page instead of dressing a key that did not answer as a radio
that is missing.

Two rules from the matrix travel with the values:

- an absent key means "not reported by this iOS", not "the radio is missing". Published key lists
  are old, so a key that does not come back is reported as that, with the key name printed;
- NoTelephonyCapabilty means a Wi-Fi-only device, not a dead modem, and a missing baseband
  section on a cellular model is a real finding. The card states which of the two it is looking
  at instead of guessing.

Nothing here is measured, scored or simulated. The cellular signal test and the GPS fix have no
host path at all: field-test mode is a dialer code on the device, and the developer service can
only set a simulated location, which is the opposite of reading the device's own fix.
"""
import plistlib
import re

import core as c

# The lockdown keys the matrix names, and the field each one fills. Read from the phone's own
# single ideviceinfo answer, so the card costs no extra query per key.
KEYS = (
    ('wifi_address', 'WiFiAddress'),
    ('bluetooth_address', 'BluetoothAddress'),
    ('baseband_version', 'BasebandVersion'),
    ('baseband_status', 'BasebandStatus'),
    ('baseband_serial', 'BasebandSerialNumber'),
    ('baseband_chip', 'BasebandChipID'),
    ('sim_status', 'SIMStatus'),
    ('sim_iccid', 'IntegratedCircuitCardIdentity'),
    ('imei', 'InternationalMobileEquipmentIdentity'),
    ('telephony', 'NoTelephonyCapabilty'),
)

# The card's rows in the matrix's own order, with the mode letter the matrix gives each one.
# The last two carry no mode: the matrix writes "-" because there is no host path at all.
ROWS = (
    (1, 'wifi_address', 'U'),
    (2, 'bluetooth_address', 'U'),
    (3, 'wifi_interface', 'U'),
    (4, 'baseband', 'U'),
    (5, 'sim_state', 'U'),
    (6, 'cellular_test', '-'),
    (7, 'gps_fix', '-'),
)
# What the technician does on the device instead, as keys the page translates.
INSTEAD = {'cellular_test': 'field-test-on-device',
           'gps_fix': 'gps-on-device'}

# Field name to the lockdown key it came from, so a row can print its own source.
_KEY_OF = {field: key for field, key in KEYS}

BASEBAND_KEYS = ('baseband_version', 'baseband_status', 'baseband_serial', 'baseband_chip')
SIM_KEYS = ('sim_status', 'sim_iccid')


def _field(key, value='', source='', state='not-reported', reason='', extra=None):
    return {'key': key, 'value': value, 'source': source, 'state': state, 'reason': reason,
            'extra': extra or {}}


def lines(text):
    """The key: value lines ideviceinfo prints, as a dictionary. Anything else is not a value."""
    return {key: value.strip() for key, value in
            re.findall(r'(?m)^([A-Za-z0-9_]+):[ \t]*(.*)$', text or '') if value.strip()}


def info(root):
    """The phone's own identity answer, unparsed: one call, every key it chooses to print."""
    import extensions as x

    udid = x.normal_id(root)
    tool = x.tool(root, 'ideviceinfo')
    rc, out = c.command([tool, '-u', udid], c.env_for(root), 30)
    return {'rc': rc, 'text': out or ''}


def wifi_group(root):
    """The relay's Wi-Fi group: raw interface data, which the matrix calls raw evidence."""
    import extensions as x

    udid = x.normal_id(root)
    tool = x.tool(root, 'idevicediagnostics')
    rc, out = c.command([tool, '-u', udid, '-q', 'WiFi'], c.env_for(root), 60)
    return {'rc': rc, 'text': out or ''}


def _wifi_pairs(text):
    """Whatever the Wi-Fi group answered, as key=value, without judging any of it."""
    try:
        data = plistlib.loads((text or '').encode('utf-8'))
    except Exception:  # noqa: BLE001 - unreadable output is no answer, not a crash
        return []
    found = []

    def walk(node, prefix=''):
        if isinstance(node, dict):
            for key, value in node.items():
                walk(value, (prefix + '/' if prefix else '') + str(key))
        elif isinstance(node, list):
            for item in node:
                walk(item, prefix)
        elif isinstance(node, (str, int, float, bool)) and prefix:
            found.append('%s=%s' % (prefix, node))

    walk(data)
    return sorted(found)


def record(root):
    """Five rows read from the phone, two that no PC can measure, each saying which it is."""
    answer = info(root)
    values = lines(answer.get('text') or '') if not answer.get('rc') else {}
    # BasebandSerialNumber is base64 of the raw bytes; the card shows the hex every other tool
    # shows for the same phone, and the encoded string stays in the published list.
    if values.get('BasebandSerialNumber'):
        values['BasebandSerialNumber'] = c.decoded_serial(values['BasebandSerialNumber'])
    group = wifi_group(root)
    fields = {}

    # Row 1 and row 2: the two addresses, each with the lockdown key it came from. The matrix's
    # caveat is the row's own note: a key that did not come back is this iOS not reporting it.
    for key, field, source_key in (('wifi_address', 'wifi_address', 'WiFiAddress'),
                                   ('bluetooth_address', 'bluetooth_address', 'BluetoothAddress')):
        value = values.get(source_key, '')
        if value:
            fields[field] = _field(field, value, 'lockdown/%s' % source_key, 'read')
        else:
            fields[field] = _field(field, '', '', 'not-reported', 'key-not-returned',
                                   {'key': source_key, 'note': 'absent-is-not-missing'})

    # Row 3: the relay's Wi-Fi group, shown as the raw pairs it answered with.
    pairs = _wifi_pairs(group.get('text') or '')
    if pairs:
        fields['wifi_interface'] = _field('wifi_interface', '', 'diagnostics relay, WiFi group',
                                          'read', '', {'published': pairs[:40],
                                                       'note': 'raw-evidence'})
    else:
        fields['wifi_interface'] = _field('wifi_interface', '', '', 'not-reported', 'no-answer',
                                          {'group': 'WiFi', 'note': 'raw-evidence'})

    # Row 4: the baseband section, which is what a cellular model answers and a Wi-Fi-only phone
    # does not. The row says which of the two the answer looks like, and never calls it a fault.
    published = [(field, values[key]) for field, key in KEYS
                 if field in BASEBAND_KEYS and values.get(key)]
    imei = values.get(_KEY_OF['imei'], '')
    if published:
        fields['baseband'] = _field('baseband', published[0][1], 'lockdown/%s' % _KEY_OF[published[0][0]],
                                    'read', '', {'published': ['%s=%s' % (f, v) for f, v in published],
                                                 'note': 'baseband-caveat'})
    elif values.get(_KEY_OF['telephony']):
        # The phone says it has no telephony at all: that is a Wi-Fi-only device, not a dead modem.
        fields['baseband'] = _field('baseband', '', '', 'not-applicable', 'no-telephony',
                                    {'telephony': values.get(_KEY_OF['telephony']),
                                     'note': 'wifi-only'})
    else:
        fields['baseband'] = _field('baseband', '', '', 'not-reported', 'no-baseband-section',
                                    {'keys': [f for f, _k in KEYS if f in BASEBAND_KEYS],
                                     'imei': imei, 'note': 'baseband-caveat'})

    # Row 5: whether a SIM is in and readable. Nothing about carrier, signal or registration.
    sim = [(field, values[key]) for field, key in KEYS if field in SIM_KEYS and values.get(key)]
    if sim:
        fields['sim_state'] = _field('sim_state', sim[0][1], 'lockdown/%s' % _KEY_OF[sim[0][0]],
                                     'read', '', {'published': ['%s=%s' % (f, v) for f, v in sim],
                                                  'note': 'sim-caveat'})
    else:
        fields['sim_state'] = _field('sim_state', '', '', 'not-reported', 'key-not-returned',
                                     {'keys': [f for f, _k in KEYS if f in SIM_KEYS],
                                      'note': 'sim-caveat'})

    # Rows 6 and 7: no host path in any mode. Field-test mode is a dialer code on the device, and
    # a simulated location is the opposite of reading the device's own fix.
    fields['cellular_test'] = _field('cellular_test', '', '', 'not-measurable', 'no-pc-path',
                                     {'instead': INSTEAD['cellular_test']})
    fields['gps_fix'] = _field('gps_fix', '', '', 'not-measurable', 'no-pc-path',
                               {'instead': INSTEAD['gps_fix']})

    ordered = []
    for number, key, mode in ROWS:
        fields[key]['n'], fields[key]['mode'] = number, mode
        ordered.append(fields[key])

    return {'fields': ordered,
            'nodes': {'lockdown': {'state': 'reported' if values else 'no-answer',
                                   'keys': len(values)},
                      'wifi': {'state': 'reported' if pairs else 'no-answer'}}}

