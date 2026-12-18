"""The display identity record: what this phone says about its panel, read only.

Every field is read from the IORegistry path the approved matrix names for it, and every field
carries the node and the key it came from, so a technician can see the evidence rather than a
value that appeared from nowhere. Nothing here writes to the phone, and nothing here holds a
vendor's data: this is a reading, not a programmer.

Where a key name is not named by any source, the field says so and shows what the phone itself
publishes on that node instead of guessing which of its keys is the one a vendor tool would call
by a particular name. Where a node is named per generation, the table of names is the matrix's,
and the name that actually answered is printed.

The card is the matrix's own seven rows, in its order, each carrying the mode letter the matrix
gives it. Four are reads over the paired, unlocked link. Three cannot be produced by a computer
at all: the pixel test and the touch test run on the phone and a person judges them, and the
screen capture needs the developer service this build does not have. Those three say that
plainly and say what the technician does on the device instead. None of them is simulated.
"""
import re

import iornodes

# The matrix's own table for the authentication node: 15 Pro and later, 11 and 12, 12 mini and
# 12 Pro Max, and the I2C relay the older phones answer through. Asked in that order; the one
# that answers is the evidence.
AUTH_NODES = ('mogul-display', 'roswell', 'babbage', 'RoswellAuthI2CRelayInterface')
# The flag names the matrix lists for that node, including the variants it names.
AUTH_FLAGS = ('auth-passed', 'AuthPassed', 'PrimaryAuthPassed', 'auth_passed')
# The touch stack: the two names the matrix gives, and the SPI name he named himself. Asked in
# this order; the first that answers is the one the record shows.
TOUCH_NODES = ('AppleMultitouchDevice', 'AppleMultitouchSPI', 'AppleEmbeddedTouchEEPROMDriver')
# The four sub-keys he says the touch chip id can appear under. They are candidates, never the
# answer: Apple renames sub-keys between the Roswell, Babbage and Mogul generations.
CANDIDATE_KEYS = ('ConfigID', 'FirmwareVersion', 'ProductID', 'ChipID')
# A shape, not a vendor table: one capital letter and one to three capitals or digits covers the
# codes he gave (B388, G3P, C1). It only decides whether a candidate is marked as chip-shaped;
# the raw string is always printed beside it.
CHIP_SHAPE = re.compile(r'^[A-Z][0-9A-Z]{1,3}$')
# The keys the matrix names for the panel serial, in the order the existing reader asks them.
SERIAL_KEYS = iornodes.DISPLAY_KEYS

# The card's rows in the matrix's own order: the number it gives the row, the field, and the mode
# letter. U is a read over the paired, unlocked link; M is a test that runs on the phone and a
# person judges; D needs the developer service. The three that a computer cannot produce are the
# last three, and each carries what to do on the device instead.
MATRIX_ROWS = (
    (1, 'module_serial', 'U'),
    (2, 'display_ic', 'U'),
    (3, 'driver_presence', 'U'),
    (4, 'touch_presence', 'U'),
    (5, 'pixel_test', 'M'),
    (6, 'multitouch_test', 'M'),
    (7, 'screen_capture', 'D'),
)
# What the technician does instead, as a key the page translates. The wording is the matrix's own
# guidance for that row.
INSTEAD = {'pixel_test': 'pixel-test-on-device',
           'multitouch_test': 'multitouch-test-on-device',
           'screen_capture': 'capture-needs-developer-service'}
# Readings this record adds beside the matrix rows: the touch node's published keys and the display
# node's LCD string. They carry no matrix number, because the matrix does not ask for them; they
# are the evidence the rows above rest on.
EXTRA_ROWS = ('touch_ic', 'lcd_string')
MODE_OF = {key: mode for _, key, mode in MATRIX_ROWS}
NUMBER_OF = {key: number for number, key, _ in MATRIX_ROWS}

LCD = re.compile(r'lcd', re.I)


def _field(key, value='', source='', state='not-reported', reason='', extra=None):
    return {'key': key, 'value': value, 'source': source, 'state': state, 'reason': reason,
            'extra': extra or {}}


def _pairs(values):
    """Every string the node published, as key=value, for a field whose key name is the phone's."""
    return ['%s=%s' % (key, value) for key, value in values.items()]


def record(root):
    """The matrix's seven rows, in its order, plus the two readings they rest on."""
    panel = iornodes.display(root)
    auth = {'state': 'absent', 'node': '', 'values': {}, 'tried': [], 'reason': ''}
    for node in AUTH_NODES:
        auth['tried'].append(node)
        answer = iornodes.entry(root, node)
        if answer['state'] == 'reported':
            auth = {**answer, 'tried': auth['tried']}
            break
    touch = {'state': 'absent', 'node': '', 'values': {}, 'tried': [], 'reason': ''}
    for node in TOUCH_NODES:
        touch['tried'].append(node)
        answer = iornodes.entry(root, node)
        if answer['state'] == 'reported':
            touch = {**answer, 'tried': touch['tried']}
            break

    fields = {}

    # Row 1, the panel serial: the key the matrix names, from the display node that answered.
    serial = ''
    serial_key = ''
    for key in SERIAL_KEYS:
        if panel['values'].get(key):
            serial, serial_key = panel['values'][key], key
            break
    if serial:
        fields['module_serial'] = _field('module_serial', serial,
                                         '%s/%s' % (panel['node'], serial_key), 'read')
    elif panel['state'] == 'reported':
        fields['module_serial'] = _field('module_serial', '', panel['node'], 'not-reported',
                                        'no-serial-key', {'keys': sorted(panel['values'])})
    else:
        fields['module_serial'] = _field('module_serial', '', '', 'no-node',
                                        panel.get('reason', 'no_entry'),
                                        {'tried': panel.get('tried') or list(iornodes.DISPLAY_NODES)})

    # Row 2, the authentication result: the flag behind iOS's own "Unknown Part" display warning.
    flag_value, flag_key = '', ''
    for key in AUTH_FLAGS:
        if auth['values'].get(key):
            flag_value, flag_key = auth['values'][key], key
            break
    if flag_value:
        # The matrix gives this flag's meaning in its own words, so the row states it. A value
        # that is neither 1 nor 0 carries no note: the matrix says nothing about a third reading.
        note = {'1': 'auth-passed', '0': 'auth-failed'}.get(str(flag_value).strip(), '')
        # The sentence about the "Unknown Part" warning is the approved matrix's, and the card
        # says so: Apple's own page on that label lists the reasons for it and does not tie them
        # to this flag, so the claim is attributed rather than presented as Apple's.
        fields['display_ic'] = _field('display_ic', flag_value,
                                      '%s/%s' % (auth['node'], flag_key), 'read', '',
                                      {'note': note, 'attribution': 'auth-attribution'}
                                      if note else {'attribution': 'auth-attribution'})
    elif auth['state'] == 'reported':
        fields['display_ic'] = _field('display_ic', '', auth['node'], 'not-reported',
                                      'no-auth-flag', {'keys': sorted(auth['values'])})
    else:
        # The matrix's own sentence: an absent node is "not reported", not "failed".
        fields['display_ic'] = _field('display_ic', '', '', 'no-node',
                                      auth.get('reason', 'no_entry'), {'tried': list(AUTH_NODES)})

    # Row 3, driver presence: whether the display driver node exists at all. The matrix calls this
    # weak but real, and the note key says so rather than dressing it up as a diagnosis.
    if panel['state'] == 'reported':
        fields['driver_presence'] = _field('driver_presence', panel['node'], panel['node'], 'read',
                                           '', {'note': 'weak-evidence'})
    else:
        fields['driver_presence'] = _field('driver_presence', '', '', 'no-node',
                                           panel.get('reason', 'no_entry'),
                                           {'tried': panel.get('tried') or list(iornodes.DISPLAY_NODES)})

    # Row 4, touch controller presence: the stack is instantiated. It says nothing about whether
    # the digitiser reports touches, which is the matrix's own limit on this row.
    if touch['state'] == 'reported':
        fields['touch_presence'] = _field('touch_presence', touch['node'], touch['node'], 'read',
                                          '', {'note': 'presence-only'})
    else:
        fields['touch_presence'] = _field('touch_presence', '', '', 'no-node',
                                          touch.get('reason', 'no_entry'), {'tried': TOUCH_NODES})

    # Rows 5 and 6, the pixel test and the touch test: on the phone, judged by a person. The PC
    # cannot start them, read them or score them, so the row says that and gives the device step.
    fields['pixel_test'] = _field('pixel_test', '', '', 'on-device', 'mode-M',
                                  {'instead': INSTEAD['pixel_test']})
    fields['multitouch_test'] = _field('multitouch_test', '', '', 'on-device', 'mode-M',
                                       {'instead': INSTEAD['multitouch_test']})

    # Row 7, the screen capture: it needs the developer service, and this build does not have it.
    # What it would prove is bounded: a phone with a dead panel still returns a perfect capture.
    fields['screen_capture'] = _field('screen_capture', '', '', 'not-in-this-build', 'mode-D',
                                      {'instead': INSTEAD['screen_capture']})

    # Beside the matrix rows: the touch node's own strings. No source names which key of the touch
    # node is the IC, so the field does not pick one: it says that plainly and shows every key the
    # node did publish, with the four candidate names marked as candidates.
    if touch['state'] == 'reported':
        candidates = []
        for key in CANDIDATE_KEYS:
            value = touch['values'].get(key)
            if value:
                candidates.append({'key': key, 'value': value,
                                   'chip_shaped': bool(CHIP_SHAPE.match(str(value).strip()))})
        fields['touch_ic'] = _field('touch_ic', '', touch['node'], 'not-reported',
                                    'key-not-named-by-any-source',
                                    {'node': touch['node'], 'published': _pairs(touch['values']),
                                     'candidates': candidates})
    else:
        fields['touch_ic'] = _field('touch_ic', '', '', 'no-node', touch.get('reason', 'no_entry'),
                                    {'tried': TOUCH_NODES})

    # Beside the matrix rows: whatever the display node publishes under a key that says LCD.
    lcd = {key: value for key, value in (panel['values'] or {}).items() if LCD.search(key)}
    if lcd:
        key = sorted(lcd)[0]
        fields['lcd_string'] = _field('lcd_string', lcd[key],
                                      '%s/%s' % (panel['node'], key), 'read')
    elif panel['state'] == 'reported':
        fields['lcd_string'] = _field('lcd_string', '', panel['node'], 'not-reported',
                                      'no-lcd-key', {'keys': sorted(panel['values'])})
    else:
        fields['lcd_string'] = _field('lcd_string', '', '', 'no-node',
                                      panel.get('reason', 'no_entry'),
                                      {'tried': panel.get('tried') or list(iornodes.DISPLAY_NODES)})

    # The order the card prints: the matrix rows by their own number, then the two readings, each
    # stamped with the number and mode the matrix gives it so the page can show both.
    ordered = []
    for number, key, mode in MATRIX_ROWS:
        fields[key]['n'], fields[key]['mode'] = number, mode
        ordered.append(fields[key])
    for key in EXTRA_ROWS:
        fields[key]['n'], fields[key]['mode'] = 0, 'U'
        ordered.append(fields[key])

    return {'fields': ordered,
            'nodes': {'display': {'node': panel['node'], 'state': panel['state'],
                                  'reason': panel.get('reason', ''),
                                  'tried': list(panel.get('tried') or [])},
                      'auth': {'node': auth['node'], 'state': auth['state'],
                               'reason': auth.get('reason', ''), 'tried': list(auth['tried'])},
                      'touch': {'node': touch['node'], 'state': touch['state'],
                                'reason': touch.get('reason', ''), 'tried': list(touch['tried'])}},
            'payloads': payload_map(auth['node'])}


def payload_map(auth_node=''):
    """What this phone itself shows about a payload, and the list this build does not have.

    There is no document anywhere in what he sent, in the matrix, or in this program that lists
    the models a display-data payload is known to exist for, so none is invented. What can be
    said is grounded in the phone: whether it exposes a display authentication node at all. That
    is what the record says, in those words, and never "a payload exists for this model".
    """
    return {'state': 'node-exposed' if auth_node else 'no-node', 'node': auth_node,
            'models': [], 'reason': 'no-list-in-this-build'}
