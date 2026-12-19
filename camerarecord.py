"""The camera identity record: the module serials, the flags the phone publishes, read only.

The node family and the key shape are the ones the approved matrix names: the camera nodes
AppleH4CamIn through AppleH20CamIn, asked newest first, and the per-position key
<Position>CameraModuleSerialNumString, which is the key libimobiledevice issue 1623 shows a real
value under. Which positions exist is the phone's answer, never this program's assumption: a model
with no depth camera simply does not publish a depth serial.

Two things this record refuses to do. It does not turn the phone's own booleans into a verdict:
the Expected and Active flags are printed as the keys and values the phone published, and the
validation keys are labelled raw evidence, because the matrix says they are present on some
generations only and are never a verdict. And it does not name a camera "original" or "replaced":
that claim needs the reference values a vendor programmer holds, not a reading.

The one grouping this file does add is by position name: the front module is the TrueDepth camera
and the BackDepth module is the depth camera. That is a naming of positions, not a reading, and it
is labelled as such where it is shown.
"""
import plistlib
import re

import iornodes

SERIAL_SUFFIX = 'CameraModuleSerialNumString'
# The words the matrix uses for these flags. A key that contains one of them is printed with its
# raw value; nothing is interpreted.
FLAG_WORDS = ('Expected', 'Active', 'Present')
VALIDATION = re.compile(r'validat', re.I)
# Position name to the camera it belongs to, in the phone's own position words.
#
# The TrueDepth camera is the front IR module, and the phone publishes its serial under its own
# key, FrontIRCameraModuleSerialNumberString. Mapping the plain Front position to truedepth made
# the page print the front camera's serial a second time under a depth heading, with the front
# camera's own source beside it: one reading dressed as two. A position the phone does not
# publish stays unread rather than borrowing a neighbour's value.
DEPTH_POSITIONS = {'FrontIR': 'truedepth', 'BackDepth': 'lidar'}


def scalars(text):
    """Every string, number and boolean in one entry, by the key it was found under."""
    try:
        data = plistlib.loads((text or '').encode('utf-8'))
    except Exception:  # noqa: BLE001 - unreadable output is no answer
        return {}

    found = {}

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if isinstance(value, (str, int, float)) and key not in found:
                    found[key] = value
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data)
    return found


def _field(key, value='', source='', state='not-reported', reason='', extra=None):
    return {'key': key, 'value': value, 'source': source, 'state': state, 'reason': reason,
            'extra': extra or {}}


def _pairs(values):
    return ['%s=%s' % (key, value) for key, value in sorted(values.items())]


def record(root):
    """The camera record: serials by position, the flags, and what this reading cannot decide."""
    tried = []
    answer = {'state': 'absent', 'node': '', 'values': {}, 'raw': '', 'reason': ''}
    for node in iornodes.CAMERA_NODES:
        tried.append(node)
        got = iornodes.entry(root, node)
        if got['state'] == 'reported':
            answer = got
            break
    values = answer.get('values') or {}
    raw = scalars(answer.get('raw') or '')
    node = answer['node']

    serials = {}
    for key, value in values.items():
        if key.endswith(SERIAL_SUFFIX) and len(key) > len(SERIAL_SUFFIX):
            serials[key[:-len(SERIAL_SUFFIX)]] = value

    fields = []
    if serials:
        fields.append(_field('module_serials', '', node, 'read', '',
                             {'positions': [{'position': position, 'serial': serial,
                                             'source': '%s/%s%s' % (node, position, SERIAL_SUFFIX)}
                                            for position, serial in sorted(serials.items())]}))
    elif answer['state'] == 'reported':
        fields.append(_field('module_serials', '', node, 'not-reported', 'no-serial-key',
                             {'keys': sorted(values)}))
    else:
        fields.append(_field('module_serials', '', '', 'no-node', answer.get('reason') or 'no_entry',
                             {'tried': tried}))

    depth = {}
    for position, kind in DEPTH_POSITIONS.items():
        if position in serials:
            depth[kind] = {'position': position, 'serial': serials[position],
                           'source': '%s/%s%s' % (node, position, SERIAL_SUFFIX),
                           'same_row': position in serials}
    if depth:
        fields.append(_field('depth_serials', '', node, 'read', '', {'depth': depth}))
    elif answer['state'] == 'reported':
        fields.append(_field('depth_serials', '', node, 'not-reported', 'no-depth-serial',
                             {'positions': sorted(serials)}))
    else:
        fields.append(_field('depth_serials', '', '', 'no-node', answer.get('reason') or 'no_entry',
                             {'tried': tried}))

    flags = {key: value for key, value in raw.items()
             if any(word in key for word in FLAG_WORDS)}
    if flags:
        fields.append(_field('flags', '', node, 'read', '', {'published': _pairs(flags)}))
    else:
        fields.append(_field('flags', '', node if answer['state'] == 'reported' else '',
                             'not-reported' if answer['state'] == 'reported' else 'no-node',
                             'no-flag-key' if answer['state'] == 'reported' else 'no_entry',
                             {'tried': tried} if answer['state'] != 'reported' else {'keys': sorted(raw)}))

    validation = {key: value for key, value in raw.items() if VALIDATION.search(key)}
    if validation:
        # The matrix's own sentence: raw evidence, never a verdict.
        fields.append(_field('validation', '', node, 'read', '', {'published': _pairs(validation)}))
    else:
        fields.append(_field('validation', '', node if answer['state'] == 'reported' else '',
                             'not-reported' if answer['state'] == 'reported' else 'no-node',
                             'no-validation-key' if answer['state'] == 'reported' else 'no_entry',
                             {'tried': tried} if answer['state'] != 'reported' else {'keys': sorted(raw)}))

    # Image quality is the matrix's mode-M row: it runs on the phone and a person judges it.
    fields.append(_field('image_quality', '', '', 'not-measurable', 'human-judged'))

    return {'fields': fields,
            'nodes': {'camera': {'node': node, 'state': answer['state'],
                                 'reason': answer.get('reason', ''), 'tried': tried}},
            'positions': sorted(serials)}
