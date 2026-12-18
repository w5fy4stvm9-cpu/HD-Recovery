"""The sensors and buttons card: two presence reads, three rows no PC can produce.

The approved matrix is plain about this card. Sensor values need a device-side app, and the
sensor-streaming projects that do it are a second product; buttons have no host path on iOS at
all, and the factory Diags tool that tests them is not the retail diagnostics mode; the Face ID
test runs on the phone and a person judges it. So three of the five rows say exactly that and
give the technician the device step instead.

The two reads are presence only, and the matrix says what that is worth: the TrueDepth or Touch ID
stack is instantiated, which does not mean Face ID unlocks or that a finger is recognised. A node
that does not answer is reported with the names that were tried, and that is a different sentence
from a phone whose biometric failed.
"""
import iornodes

# The driver nodes the matrix names, asked in this order. The first that answers is the evidence.
FACEID_NODES = ('ApplePearlSEPDriver', 'AppleH16PearlCam', 'AppleH13PearlCam', 'AppleH10PearlCam')
TOUCHID_NODES = ('AppleMesaSEPDriver', 'AppleSandDollar')

# The card's rows in the matrix's order, with the mode letter the matrix gives each one.
ROWS = (
    (1, 'sensor_values', '-'),
    (2, 'button_test', '-'),
    (3, 'faceid_presence', 'U'),
    (4, 'touchid_presence', 'U'),
    (5, 'faceid_test', 'M'),
)
# What the technician does on the device instead, as keys the page translates.
INSTEAD = {'sensor_values': 'sensor-app-on-device',
           'button_test': 'button-checklist-on-device',
           'faceid_test': 'faceid-test-on-device'}


def _field(key, value='', source='', state='not-reported', reason='', extra=None):
    return {'key': key, 'value': value, 'source': source, 'state': state, 'reason': reason,
            'extra': extra or {}}


def _presence(root, nodes, key, label):
    """The first node of `nodes` that answers, or the names that did not."""
    tried = []
    for node in nodes:
        tried.append(node)
        answer = iornodes.entry(root, node)
        if answer['state'] == 'reported':
            return _field(key, node, node, 'read', '',
                          {'node': node, 'published': sorted(answer['values']),
                           'note': 'presence-only'})
    return _field(key, '', '', 'no-node', 'no-node-answered',
                  {'tried': list(nodes), 'note': 'not-this-model'})


def record(root):
    """The five rows: two presence reads and three honest absences."""
    fields = [
        _field('sensor_values', '', '', 'not-measurable', 'needs-device-app',
               {'instead': INSTEAD['sensor_values']}),
        _field('button_test', '', '', 'not-measurable', 'no-host-path',
               {'instead': INSTEAD['button_test']}),
        _presence(root, FACEID_NODES, 'faceid_presence', 'Face ID'),
        _presence(root, TOUCHID_NODES, 'touchid_presence', 'Touch ID'),
        _field('faceid_test', '', '', 'on-device', 'mode-M',
               {'instead': INSTEAD['faceid_test']}),
    ]
    ordered = []
    by_key = {field['key']: field for field in fields}
    for number, key, mode in ROWS:
        by_key[key]['n'], by_key[key]['mode'] = number, mode
        ordered.append(by_key[key])
    return {'fields': ordered,
            'nodes': {'faceid': {'node': ordered[2]['value'] or '',
                                 'tried': ordered[2]['extra'].get('tried') or list(FACEID_NODES)},
                      'touchid': {'node': ordered[3]['value'] or '',
                                  'tried': ordered[3]['extra'].get('tried') or list(TOUCHID_NODES)}}}
