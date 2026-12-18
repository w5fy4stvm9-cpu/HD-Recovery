"""The storage card: the two numbers the phone really gives, and the three rows it does not.

The matrix is careful here. Total and free space are real numbers from com.apple.disk_usage, and
the "full storage" case that starts most recovery jobs shows up in them first. The per-app
breakdown is real too, but it is the Apps page's read (installation_proxy), not a second query
here. The NAND diagnostic group exists as a query and its returned structure is undocumented, so
it is shown as raw evidence and never as a number. The NAND maker needs a sysdiagnose, which is a
heavy pull with a privacy cost, and wear, bad blocks and lifetime writes are not exposed by iOS to
any host tool at all.

Nothing here estimates what is left, and no row prints a zero for an absence.
"""
import matrix_readings as m

CARD = m.STORAGE

# The card's rows in the matrix's order, with the mode letter the matrix gives each one.
ROWS = (
    (1, 'capacity', 'U'),
    (2, 'per_app', 'U'),
    (3, 'nand_group', 'U'),
    (4, 'nand_maker', 'U'),
    (5, 'wear', '-'),
)
# What the technician does instead, as keys the page translates.
INSTEAD = {'per_app': 'per-app-on-apps-page',
           'nand_maker': 'nand-maker-needs-sysdiagnose',
           'wear': 'wear-not-exposed'}

# The four keys the matrix names for row 1, in the order it lists them.
DISK_KEYS = ('TotalDataCapacity', 'TotalDataAvailable', 'TotalDiskCapacity', 'AmountDataAvailable')


def _field(key, value='', source='', state='not-reported', reason='', extra=None):
    return {'key': key, 'value': value, 'source': source, 'state': state, 'reason': reason,
            'extra': extra or {}}


def nand_group(root):
    """The NAND diagnostic group as the relay answers it, unparsed on purpose."""
    import extensions as x

    udid = x.normal_id(root)
    tool = x.tool(root, 'idevicediagnostics')
    import core as c
    rc, out = c.command([tool, '-u', udid, 'diagnostics', 'NAND'], c.env_for(root), 60)
    return {'rc': rc, 'text': out or ''}


def record(root):
    """Five rows: two real reads, one raw read, and two the phone does not give."""
    try:
        domains = m.read(root)
    except Exception as error:  # noqa: BLE001 - a refused domain is a state, not a crash
        domains = {'disk': '', 'problems': [str(error)[:200]]}
    disk_text = domains.get('disk') or ''
    lines = m._answer_lines(disk_text)
    readings = m.storage_from_domain(disk_text)

    fields = []
    reading = readings.get((CARD, 1))
    if reading:
        published = ['%s=%s' % (key, lines[key]) for key in DISK_KEYS if lines.get(key)]
        fields.append(_field('capacity', '', 'com.apple.disk_usage', 'read', '',
                             {'value': reading.get('value'), 'note': reading.get('note'),
                              'published': published}))
    else:
        fields.append(_field('capacity', '', '', 'no-answer' if not disk_text.strip()
                             else 'not-reported',
                             'source-silent' if not disk_text.strip() else 'key-not-returned',
                             {'keys': list(DISK_KEYS)}))

    # Row 2 is real, and it is read on another page: the per-app sizes come from
    # installation_proxy, which is the Apps page's query, not a second one taken here.
    fields.append(_field('per_app', '', '', 'elsewhere', 'read-on-apps-page',
                         {'instead': INSTEAD['per_app']}))

    # Row 3: the group exists, its structure is undocumented. Raw text, labelled as raw.
    group = nand_group(root)
    text = (group.get('text') or '').strip()
    if text and not group.get('rc'):
        fields.append(_field('nand_group', '', 'diagnostics relay, NAND group', 'read', '',
                             {'raw': text[:1500], 'note': 'structure-undocumented'}))
    else:
        fields.append(_field('nand_group', '', '', 'no-answer', 'source-silent',
                             {'note': 'structure-undocumented'}))

    fields.append(_field('nand_maker', '', '', 'not-measured-here', 'needs-sysdiagnose',
                         {'instead': INSTEAD['nand_maker']}))
    fields.append(_field('wear', '', '', 'not-measurable', 'no-host-path',
                         {'instead': INSTEAD['wear']}))

    ordered = []
    by_key = {field['key']: field for field in fields}
    for number, key, mode in ROWS:
        by_key[key]['n'], by_key[key]['mode'] = number, mode
        ordered.append(by_key[key])
    return {'fields': ordered,
            'nodes': {'disk_usage': {'state': 'reported' if disk_text.strip() else 'empty'},
                      'nand': {'state': 'reported' if text and not group.get('rc') else 'empty'}}}
