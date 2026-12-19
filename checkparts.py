"""The check-parts screen: the serial the phone reports, our own first sighting, and the factory column.

The report this screen follows has three columns: the factory value, the value read from the phone,
and a result of MSG or Normal. Only the middle column exists on the phone. The factory value is not
on the phone at all: the third-party tools upload it to their own archive the first time the phone
connects to their service, and the comparison happens on their server; the other place a factory
value exists is the NAND SysCfg block, which is read with a programmer or from a dump, never over
the cable. So this screen prints, per part:

  * the serial the phone reports, with the node or lockdown key it came from;
  * our own first sighting of that serial on this phone, with its date, which is a real comparison
    we can make and check;
  * in the factory column, the sentence saying where that value actually lives and that it is not
    obtainable from the phone.

It prints no MSG, no Normal, and no word like original, genuine or replaced. A blank factory cell
would read as a match - the report itself shows factory NA beside result Normal for two addresses -
so the column carries the sentence instead of a blank.

Two ambiguities in that report are stated on the screen rather than resolved here: its "Cellular
Address" is an address, not the baseband serial, so the modem row prints the baseband serial,
version, chip id and IMEI separately and says so; and a Wi-Fi-only model has no modem and no SIM,
which is said per row instead of showing an empty box.
"""
import re

import core as c
import parts
import radiosrecord

# The rows, in the order the report lists them, with the parts the app already reads.
ROWS = (
    ('display', 'display'),
    ('battery', 'battery'),
    ('rear_camera', 'rear_camera'),
    ('front_camera', 'front_camera'),
    ('main_board', 'main_board'),
    ('modem', 'modem'),
    ('sim', 'sim'),
    ('wifi', 'wifi'),
    ('bluetooth', 'bluetooth'),
)

# The MobileGestalt key each part answers under, where one exists.
MG_KEY = {'display': 'PanelSerialNumber', 'battery': 'BatterySerialNumber',
          'rear_camera': 'RearFacingCameraModuleSerialNumber',
          'front_camera': 'FrontFacingCameraModuleSerialNumber',
          'main_board': 'MLBSerialNumber', 'wifi': 'WiFiAddress', 'bluetooth': 'BluetoothAddress'}

# The lockdown keys for the two cellular rows and the two addresses.
LOCKDOWN = {'wifi': ('WiFiAddress',), 'bluetooth': ('BluetoothAddress',),
            'modem': ('BasebandSerialNumber', 'BasebandVersion', 'BasebandChipID',
                      'InternationalMobileEquipmentIdentity'),
            'sim': ('SIMStatus', 'IntegratedCircuitCardIdentity')}

# Our first-seen record is keyed by parts.py's own part names, so the two screens share one file.
HISTORY_KEY = {'display': 'screen', 'battery': 'battery', 'rear_camera': 'rear_camera',
               'front_camera': 'front_camera', 'main_board': 'mlb', 'wifi': 'wifi',
               'bluetooth': 'bluetooth'}

FACTORY_WHERE = {'vendor-archive': 'vendor-archive', 'nand-syscfg': 'nand-syscfg'}


def _row(part, state, value='', source='', extra=None, reason=''):
    return {'part': part, 'state': state, 'value': value, 'source': source, 'reason': reason,
            'extra': extra or {}, 'first': {'state': 'unknown'}, 'factory': {}}


def _first_seen(part, history_entry, value):
    """Our own comparison: first sighting, unchanged, changed, or not reported now.

    The cellular rows have no entry in that record - it stores the serials parts.py reads - so they
    say there is no record rather than claiming a first sighting they never had.
    """
    if not history_entry:
        return {'state': 'no-record'}
    if part not in HISTORY_KEY:
        return {'state': 'no-record', 'when': history_entry.get('last') or history_entry.get('seen') or ''}
    serials = history_entry.get('serials') or {}
    when = history_entry.get('last') or history_entry.get('seen') or ''
    before = serials.get(HISTORY_KEY.get(part, part)) or ''
    if not value:
        return {'state': 'not-reported-now', 'when': when, 'before': before}
    if not before:
        return {'state': 'first', 'when': when}
    if before == value:
        return {'state': 'same', 'when': when}
    return {'state': 'changed', 'when': when, 'before': before}


def build(values=None, lines=None, nodes=None, history=None):
    """The nine rows from the three sources the app already reads, and nothing inferred.

    `values` is the MobileGestalt answer, `lines` the lockdown key/value pairs, `nodes` the
    IORegistry strings this screen uses (panel serial, battery serial, camera positions), and
    `history` this phone's earlier sighting from the parts history file.
    """
    values = values or {}
    lines = lines or {}
    nodes = nodes or {}
    history = history or {}
    rows = []

    def from_nodes(part, node_value, node_source, mg_key):
        if node_value:
            return _row(part, 'read', node_value, node_source)
        if values.get(mg_key):
            return _row(part, 'read', values[mg_key], 'MobileGestalt/%s' % mg_key)
        tried = [node_source] if node_source else []
        if mg_key:
            tried.append('MobileGestalt/%s' % mg_key)
        return _row(part, 'not-reported', reason='key-not-returned', extra={'tried': tried})

    rows.append(from_nodes('display', nodes.get('display_serial', ''), nodes.get('display_source', ''),
                           MG_KEY['display']))
    rows.append(from_nodes('battery', nodes.get('battery_serial', ''), nodes.get('battery_source', ''),
                           MG_KEY['battery']))
    for part, position in (('rear_camera', 'Back'), ('front_camera', 'Front')):
        rows.append(from_nodes(part, (nodes.get('cameras') or {}).get(position, ''),
                               'camera node/%sCameraModuleSerialNumString' % position,
                               MG_KEY[part]))
    rows.append(from_nodes('main_board', '', '', MG_KEY['main_board']))

    # Cellular: a Wi-Fi-only device says so, and that is not a fault.
    telephony = str(lines.get('NoTelephonyCapabilty') or '').strip().lower()
    wifi_only = telephony in ('true', '1', 'yes')
    for part in ('modem', 'sim'):
        published = ['%s=%s' % (key, lines[key]) for key in LOCKDOWN[part] if lines.get(key)]
        if wifi_only:
            rows.append(_row(part, 'not-applicable', extra={'note': 'wifi-only'}))
        elif published:
            # The baseband serial arrives base64: the phone answers '7hb2yQ==' where every other
            # tool prints ee16f6c9 for the same bytes. The row shows the hex, and the raw string
            # stays in the row's published list.
            shown = c.decoded_serial(lines[LOCKDOWN[part][0]]) if part == 'modem' else lines[LOCKDOWN[part][0]]
            rows.append(_row(part, 'read', shown, 'lockdown/%s' % LOCKDOWN[part][0],
                             {'published': published}))
        else:
            rows.append(_row(part, 'not-reported', reason='key-not-returned',
                             extra={'tried': ['lockdown/%s' % k for k in LOCKDOWN[part]]}))

    for part in ('wifi', 'bluetooth'):
        key = LOCKDOWN[part][0]
        if lines.get(key):
            rows.append(_row(part, 'read', lines[key], 'lockdown/%s' % key))
        elif values.get(MG_KEY[part]):
            rows.append(_row(part, 'read', values[MG_KEY[part]], 'MobileGestalt/%s' % MG_KEY[part]))
        else:
            rows.append(_row(part, 'not-reported', reason='key-not-returned',
                             extra={'tried': ['lockdown/%s' % key, 'MobileGestalt/%s' % MG_KEY[part]]}))

    for row in rows:
        row['first'] = _first_seen(row['part'], history, row['value'] if row['state'] == 'read' else '')
        # The factory column, per row: where the value lives, and that the phone does not have it.
        row['factory'] = {'state': 'not-on-phone',
                          'where': FACTORY_WHERE['nand-syscfg'] if row['part'] == 'main_board'
                          else FACTORY_WHERE['vendor-archive']}
    return {'rows': rows, 'raw': raw_rows(rows)}


def raw_rows(rows):
    """The strings the phone actually returned, in the order the table above shows them.

    This is not a register dump. A register-level read needs the RFFE link, and that path does not
    exist in this build, so the table says what it is: the exact string behind each status, with the
    key it came from, so an odd serial can be looked at character for character. The cellular rows
    answered several keys each, and every one of them is listed rather than the first alone.
    """
    out = []
    index = 0
    for row in rows:
        if row['state'] != 'read':
            continue
        published = (row.get('extra') or {}).get('published') or []
        pairs = []
        for item in published:
            key, _, value = str(item).partition('=')
            if value:
                pairs.append((key, value, 'lockdown/%s' % key))
        if not pairs:
            pairs = [(row['source'].rsplit('/', 1)[-1] if row['source'] else row['part'],
                      row['value'], row['source'])]
        for key, value, source in pairs:
            out.append({'index': '%02X' % index, 'key': key, 'value': value, 'source': source})
            index += 1
    return out


def record(root, history=None):
    """Read the three sources this screen needs and build the table."""
    import extensions as x
    import iornodes

    udid, mg = x.part_serials(root)
    values = dict((mg or {}).get('values') or {})
    try:
        lines = radiosrecord.lines(radiosrecord.info(root).get('text') or '')
    except Exception:  # noqa: BLE001 - no lockdown answer is a state, not a crash
        lines = {}

    nodes = {}
    display = iornodes.display(root)
    if display.get('state') == 'reported':
        nodes['display_serial'] = (display.get('values') or {}).get('panel') or ''
        nodes['display_source'] = '%s/Panel_ID' % (display.get('node') or '')
    battery = iornodes.entry(root, 'AppleSmartBattery')
    if battery.get('state') == 'reported':
        nodes['battery_serial'] = (battery.get('values') or {}).get('Serial') or ''
        nodes['battery_source'] = 'AppleSmartBattery/Serial'
    cameras = iornodes.cameras(root)
    if cameras.get('state') == 'reported':
        nodes['cameras'] = dict(cameras.get('values') or {})
    # The logic board's serial lives in MobileGestalt, which iOS 17.4 closed. Another tool on
    # the same phone prints it, so a route exists: the lockdown cache is the one other place the
    # system keeps values it has already answered with, and it is asked here rather than claimed
    # to be impossible. A phone that does not answer it leaves the row as it was.
    if not (values.get(MG_KEY['main_board']) or '').strip():
        cached = x.lockdown_value(root, 'com.apple.mobile.lockdown_cache', MG_KEY['main_board'])
        if re.fullmatch(r'[A-Z0-9]{8,20}', cached or ''):
            nodes['board_serial'] = cached
            nodes['board_source'] = 'lockdown_cache/%s' % MG_KEY['main_board']
    return build(values, lines, nodes, history or {})
