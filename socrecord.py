"""The SoC, RAM and performance card: two identity reads and four rows a PC cannot produce.

The matrix's shape. Chip and board identity and the iOS build are lockdown reads and are real.
RAM size went away with the MobileGestalt relay on iOS 17.4 and later, so the row says that
instead of printing a number from a path that no longer answers. CPU and GPU load have no sampling
command in the current CLI; per-process energy and traffic exist and are not a benchmark. A
benchmark score is an on-device app. Thermals have no iOS equivalent of Android's thermal zones
over USB, and the only thermal number this program can show is the battery's, which is on the
battery card and is the battery's, not the SoC's.

The marketing name of a chip is not read here either: the matrix says to map the identifiers in
your own table, so this card prints the identifiers and no name.
"""
CARD = 'SoC, RAM and performance'

ROWS = (
    (1, 'soc_identity', 'U'),
    (2, 'ios_build', 'U'),
    (3, 'ram', 'U'),
    (4, 'load', 'D'),
    (5, 'benchmark', '-'),
    (6, 'thermals', '-'),
)
INSTEAD = {'load': 'load-needs-sampling-command',
           'benchmark': 'benchmark-on-device',
           'thermals': 'battery-temperature-only'}

# The lockdown keys the matrix names for row 1, in its order, and the field each one fills in the
# device card's own read.
IDENTITY = (('ChipID', 'chip_id'), ('HardwarePlatform', 'hardware_platform'),
            ('BoardId', 'board_id'), ('CPUArchitecture', 'cpu'),
            ('HardwareModel', 'hardware'), ('ProductType', 'product'),
            ('UniqueChipID', 'ecid'), ('DieID', 'die_id'))


def _field(key, value='', source='', state='not-reported', reason='', extra=None):
    return {'key': key, 'value': value, 'source': source, 'state': state, 'reason': reason,
            'extra': extra or {}}


def record(fields):
    """Five rows from the identity the device card already read, and four honest absences."""
    fields = fields or {}
    out = []

    published = []
    for key, field in IDENTITY:
        value = str(fields.get(field) or '').strip()
        if value:
            published.append('%s=%s' % (key, value))
    if published:
        out.append(_field('soc_identity', '', 'lockdown', 'read', '',
                          {'published': published, 'note': 'identifiers-only'}))
    else:
        out.append(_field('soc_identity', '', '', 'not-reported', 'key-not-returned',
                          {'keys': [key for key, _f in IDENTITY]}))

    version = str(fields.get('version') or '').strip()
    build = str(fields.get('build') or '').strip()
    if version or build:
        text = version + (' (%s)' % build if build else '')
        out.append(_field('ios_build', text, 'lockdown/ProductVersion, BuildVersion', 'read'))
    else:
        out.append(_field('ios_build', '', '', 'not-reported', 'key-not-returned',
                          {'keys': ['ProductVersion', 'BuildVersion']}))

    out.append(_field('ram', '', '', 'not-reported', 'mobilegestalt-unavailable',
                      {'keys': ['MobileGestalt physical-memory'],
                       'note': 'mobilegestalt-17-4'}))
    out.append(_field('load', '', '', 'not-measurable', 'no-sampling-command',
                      {'instead': INSTEAD['load']}))
    out.append(_field('benchmark', '', '', 'not-measurable', 'on-device-app',
                      {'instead': INSTEAD['benchmark']}))
    out.append(_field('thermals', '', '', 'not-measurable', 'no-host-path',
                      {'instead': INSTEAD['thermals']}))

    ordered = []
    by_key = {field['key']: field for field in out}
    for number, key, mode in ROWS:
        by_key[key]['n'], by_key[key]['mode'] = number, mode
        ordered.append(by_key[key])
    return {'fields': ordered, 'nodes': {'lockdown': {'state': 'reported' if published else 'empty'}}}
