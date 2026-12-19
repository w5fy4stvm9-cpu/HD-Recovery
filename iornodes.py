"""Single IORegistry entries over the diagnostics relay.

MobileGestalt is not the way to a component serial on iOS 17.4 and later: that request type
answers MobileGestaltDeprecated to every key (libimobiledevice issue 1542, opened 2024-03-13,
still open). The relay itself still answers there, and one request inside it returns a single
IORegistry entry by node name: `idevicediagnostics ioregentry <node>`. Issue 1645 shows
AppleARMPMUCharger and AppleSmartBattery answering that way from the Windows tool; issue 1623
shows a camera node's plist carrying BackSuperWideCameraModuleSerialNumString with a real
value beside its Expected booleans; issue 1278 names the camera nodes AppleH4CamIn through
AppleH20CamIn. The display value is Panel_ID in the IOService plane, which is where a
sysdiagnose reader takes it when raw-panel-serial-number is missing (iphonepartscheck.com,
2026-12-04).

What this module will not do is claim a node exists on a model. A node that does not answer is
reported as absent for that generation, with the names that were tried, and that is a
different sentence from a phone that refused.
"""

import plistlib

import core as c

# Newest first: a phone that has a camera node answers the first or second name it is asked.
CAMERA_NODES = tuple('AppleH%dCamIn' % n for n in range(20, 3, -1))
# Three names, asked in this order, because no public source names the display node for every
# generation: the first one that actually publishes a panel key is the one the row reports.
DISPLAY_NODES = ('AppleCLCD2', 'AppleCLCD', 'AppleDCP')
CAMERA_KEY_SUFFIX = 'CameraModuleSerialNumString'
DISPLAY_KEYS = ('Panel_ID', 'PanelSerialNumber', 'RawPanelSerialNumber')


def _kind(kinds):
    """The one word that describes the whole probe.

    A service that never started or a phone that is not there explains every missing node at
    once, so those win over "no such entry"; otherwise the answer is that the relay had no
    such entry.
    """
    for kind in ('no_service', 'no_device', 'failed'):
        if kind in kinds:
            return kind
    return 'no_entry'


def parse(text):
    """Every non-empty string in one entry, by the key it was found under."""
    try:
        data = plistlib.loads((text or '').encode('utf-8'))
    except Exception:  # noqa: BLE001 - unreadable output is no entry
        return {}

    found = {}

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if isinstance(value, str) and value.strip() and key not in found:
                    found[key] = value.strip()
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data)
    return found


def failure_kind(rc, out):
    """Why an entry did not come back, in the tool's own words.

    "The relay says there is no such entry" and "the relay never answered" are different
    problems: the first is a node this generation does not publish, the second is a service
    that did not start or a phone that is not there. The strings are the ones
    idevicediagnostics prints on each path.
    """
    text = out or ''
    if 'Could not start diagnostics service' in text:
        return 'no_service'
    if 'No device found' in text:
        return 'no_device'
    if 'Unable to retrieve IORegistry' in text:
        return 'no_entry'
    if rc:
        return 'failed'
    return 'empty_entry'


def entry(root, node):
    """One entry by node name: reported, or absent with the kind of absence."""
    import extensions as x

    udid = x.normal_id(root)
    tool = x.tool(root, 'idevicediagnostics')
    rc, out = c.command([tool, '-u', udid, 'ioregentry', node], c.env_for(root), 30)
    values = parse(out)
    if values:
        # `raw` is the answer as the phone gave it, so a caller that needs numbers and booleans
        # as well as strings does not have to ask the phone a second time.
        return {'state': 'reported', 'node': node, 'values': values, 'reason': '', 'raw': out or ''}
    return {'state': 'absent', 'node': node, 'values': {}, 'reason': failure_kind(rc, out),
            'detail': (out or '').strip()[:200]}


def cameras(root):
    """The camera module serials, from the first camera node that answers.

    The keys are <position>CameraModuleSerialNumString, so the position is the part of the
    key name the phone chose: Front, Back, BackSuperWide, BackTelephoto, BackDepth. Nothing
    here decides which of them a model has; the phone names the ones it carries.
    """
    tried = []
    kinds = []
    for node in CAMERA_NODES:
        tried.append(node)
        answer = entry(root, node)
        if answer['state'] != 'reported':
            kinds.append(answer['reason'])
            continue
        found = {}
        for key, value in answer['values'].items():
            if key.endswith(CAMERA_KEY_SUFFIX) and len(key) > len(CAMERA_KEY_SUFFIX):
                found[key[:-len(CAMERA_KEY_SUFFIX)]] = value
        if found:
            # `raw` is the answer as the phone gave it, so a caller that needs a serial the
            # position keys do not cover (the dot projector, the proximity sensor) reads it
            # from the same answer instead of asking the phone a second time.
            return {'state': 'reported', 'node': node, 'values': found, 'tried': tried,
                    'reason': '', 'raw': answer.get('raw') or ''}
    return {'state': 'absent', 'node': '', 'values': {}, 'tried': tried,
            'reason': _kind(kinds), 'detail': 'no camera node answered', 'raw': ''}


def display(root):
    """The panel value from the display node, or the nodes that did not answer."""
    tried = []
    kinds = []
    for node in DISPLAY_NODES:
        tried.append(node)
        answer = entry(root, node)
        if answer['state'] != 'reported':
            kinds.append(answer['reason'])
            continue
        for key in DISPLAY_KEYS:
            if answer['values'].get(key):
                return {'state': 'reported', 'node': node, 'values': {'panel': answer['values'][key]},
                        'tried': tried, 'reason': ''}
    return {'state': 'absent', 'node': '', 'values': {}, 'tried': tried,
            'reason': _kind(kinds), 'detail': 'no display node answered'}
