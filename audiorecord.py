"""The audio card: the one thing a PC can read here, and what to do instead for the rest.

The approved matrix is blunt about this card: a computer cannot play a tone into the phone or
record from its microphone in any mode, and the tests that do exist run on the phone itself, in
Apple's diagnostics mode, judged by a person. So this record reads the amplifier nodes and, for
every other row, says why it cannot be measured here and what the technician can do on the device
instead. Nothing is invented and no test is simulated.

The amplifier rows are presence only, which the matrix says in its own words: a dead speaker with
a live amplifier looks exactly the same.
"""
import iornodes

# The driver nodes the matrix names for the speaker amplifier, newest first.
AMP_NODES = ('AppleCS35L27Amp', 'AppleCS35L26Amp')

# Every row of the card, with the state this program can honestly give it and, where the work
# belongs on the phone, what to do there. The wording of each "instead" is the matrix's own
# guidance, turned into a key the page translates.
ROWS = (
    {'key': 'amplifier', 'mode': 'U'},
    {'key': 'tone_from_pc', 'mode': '-', 'instead': 'speaker-test-on-device'},
    {'key': 'record_from_pc', 'mode': '-', 'instead': 'mic-test-on-device'},
    {'key': 'speaker_test', 'mode': 'M', 'instead': 'speaker-test-on-device'},
    {'key': 'mic_test', 'mode': 'M', 'instead': 'mic-test-on-device'},
    {'key': 'factory_loopback', 'mode': 'F', 'instead': 'needs-signed-diag-image'},
)


def _field(key, value='', source='', state='not-measurable', reason='', extra=None):
    return {'key': key, 'value': value, 'source': source, 'state': state, 'reason': reason,
            'extra': extra or {}}


def record(root):
    """The amplifier nodes, and one row per matrix row with its honest state."""
    tried = []
    answer = {'state': 'absent', 'node': '', 'values': {}, 'reason': ''}
    for node in AMP_NODES:
        tried.append(node)
        got = iornodes.entry(root, node)
        if got['state'] == 'reported':
            answer = got
            break

    fields = []
    for row in ROWS:
        if row['key'] == 'amplifier':
            if answer['state'] == 'reported':
                fields.append(_field('amplifier', '', answer['node'], 'read', '',
                                     {'node': answer['node'],
                                      'published': ['%s=%s' % (k, v) for k, v in sorted(answer['values'].items())],
                                      'note': 'presence-only'}))
            else:
                fields.append(_field('amplifier', '', '', 'no-node',
                                     answer.get('reason') or 'no_entry', {'tried': tried}))
            continue
        state = 'on-device' if row['mode'] == 'M' else (
            'not-reachable' if row['mode'] == 'F' else 'not-measurable')
        fields.append(_field(row['key'], '', '', state, 'mode-' + row['mode'],
                             {'instead': row.get('instead', '')}))
    return {'fields': fields,
            'nodes': {'amp': {'node': answer['node'], 'state': answer['state'],
                              'reason': answer.get('reason', ''), 'tried': tried}}}
