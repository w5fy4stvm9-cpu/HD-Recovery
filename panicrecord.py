"""The fault analyzer card: what the analyzer can obtain from the PC, and what it cannot.

Every row here is one question a technician asks about a panic. A row carries a value only when
the report, the reference dataset or the sensor map actually yields it, and the value carries the
source it came from. Where the answer cannot be had from a computer, the row says so and says what
to do on the device instead.

Nothing in this file decides whether a phone is faulty. The analyzer's own rule is kept: the same
sentence has to be true of a healthy phone that hung, so no row here names a part, calls a fault
hardware, or offers a repair.
"""
import panicsensors
from i18n import t

# The three rows no computer can answer, with the reason and what the technician does instead.
CANNOT = (
    {'key': 'state_at_panic', 'reason': 'happened-in-the-past', 'instead': 'reproduce-on-device'},
    {'key': 'symbols', 'reason': 'needs-the-matching-kernelcache', 'instead': 'keep-the-kernelcache'},
    {'key': 'hardware_or_software', 'reason': 'no-verdict-this-reading-does-not-make',
     'instead': 'no-verdict-note'},
)


def _field(key, value='', source='', state='not-reported', reason='', extra=None):
    return {'key': key, 'value': value, 'source': source, 'state': state, 'reason': reason,
            'extra': extra or {}}


def record(reader=None, pulled=0):
    """The card's rows for the report that is open, or for a session with none open."""
    reader = reader or {}
    state = reader.get('state') or ''
    blob = reader.get('blob') or ''
    fields = []

    if state == 'ok':
        name = reader.get('name') or (t('вставленный текст') if reader.get('pasted') else '')
        where = 'pasted' if reader.get('pasted') else ('file' if reader.get('path') else 'phone')
        fields.append(_field('report', name or '', where, 'read', '',
                             {'path': reader.get('path') or '', 'pulled': pulled}))
    elif state == 'failed':
        fields.append(_field('report', '', '', 'not-reported', 'read-failed',
                             {'message': reader.get('message') or ''}))
    else:
        fields.append(_field('report', '', '', 'not-reported', 'no-report-open',
                             {'pulled': pulled}))

    if state == 'ok':
        parts = [reader.get('product') or '', reader.get('os_version') or '',
                 reader.get('build') or '', reader.get('date') or '']
        value = ' · '.join(part for part in parts if part)
        missing = [name for name, part in zip(('product', 'os_version', 'build', 'date'), parts)
                   if not part]
        if value:
            fields.append(_field('fields', value, 'the report header', 'read', '',
                                 {'missing': missing}))
        else:
            fields.append(_field('fields', '', 'the report header', 'not-reported',
                                 'no-header-fields', {}))

        reason = reader.get('reason') or ''
        fields.append(_field('reason', reason, 'the panic line', 'read' if reason else 'not-reported',
                             '' if reason else 'no-panic-line'))

        verdict = reader.get('verdict') or {}
        if verdict.get('kind'):
            fields.append(_field('signature', verdict.get('kind'), 'the panic text',
                                 'read', '', {'evidence': verdict.get('evidence') or ''}))
        else:
            fields.append(_field('signature', '', 'the panic text', 'not-reported',
                                 'no-known-signature', {}))

        codes = reader.get('codes') or []
        if codes:
            fields.append(_field('codes', '', 'the reference dataset', 'read', '',
                                 {'codes': codes}))
        else:
            fields.append(_field('codes', '', 'the reference dataset', 'not-reported',
                                 'no-known-code', {}))

        routed = panicsensors.route(blob)
        named = [name for name in routed.get('named') or []]
        sensors = [hex(value) for value in routed.get('sensor') or []]
        iboot = [str(value) for value in routed.get('iboot') or []]
        if named or sensors or iboot:
            fields.append(_field('sensors', '', 'the log sensor lines', 'read', '',
                                 {'named': named, 'array': sensors, 'iboot': iboot,
                                  'series': panicsensors.series_for(reader.get('product'))}))
        else:
            fields.append(_field('sensors', '', 'the log sensor lines', 'not-reported',
                                 'no-sensor-lines', {}))
    else:
        for key, reason in (('fields', 'no-report-open'), ('reason', 'no-report-open'),
                            ('signature', 'no-report-open'), ('codes', 'no-report-open'),
                            ('sensors', 'no-report-open')):
            fields.append(_field(key, '', '', 'not-reported', reason, {}))

    for row in CANNOT:
        fields.append(_field(row['key'], '', '', 'not-obtainable', row['reason'],
                             {'instead': row['instead']}))
    return {'fields': fields, 'report': {'state': state, 'pulled': pulled}}
