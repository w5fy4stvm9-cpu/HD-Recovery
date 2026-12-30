"""The direction of a phone's crashes: every report in the folder, for this phone, counted.

One report says what happened once. A direction is a comparison of repetition over time, so this
reads the whole folder rather than one session: a phone that comes back to the bench days later
would show no direction at all if only today's pull counted.

Four rules, and why each one is here:

- **This phone only.** A report belongs to the phone that wrote it, and a folder can hold
  reports from several phones. A report whose product is not the connected phone's is ignored,
  and the card says how many were set aside rather than silently dropping them.
- **One incident counts once.** The same report pulled in two sessions carries the same
  incident_id. It is counted once, by that id.
- **Two dates.** The event's own timestamp from inside the file, and the date the file was
  pulled, because a phone can hold a crash from three days ago that was only copied today.
  Neither date alone tells a technician what he is looking at.
- **Three kinds, as everywhere else.** Counts over time with their dates are readings; a
  fingerprint joined to a row of the link table is a link; memory pressure across several
  reports is a hypothesis with what would confirm it and what would kill it. "Four panics in
  six weeks, all panic-full, no Jetsam events" is a reading. "The board is failing" is not.

The card names the question each family answers instead of ranking the families: a panic points
at the kernel, a Jetsam event at memory, a CPU resource limit at a runaway process, an app crash
at one application. None of them is "worse" than another; they are different questions.
"""
import json
import os
from datetime import datetime
from pathlib import Path

from . import claim as C
from . import jetsam
from . import links as L

PANIC_TYPES = ('210', '211')
CPU_LIMIT = '288'
JETSAM = '298'
APP_CRASH = '109'

# What each family can and cannot tell you, as catalogue keys.
FAMILY_QUESTION = {
    'panic': 'вопрос семейства: паника ядра',
    'jetsam': 'вопрос семейства: нехватка памяти',
    'cpu': 'вопрос семейства: процесс съел ресурс',
    'app': 'вопрос семейства: падение приложения',
    'other': 'вопрос семейства: другой отчёт',
}

WHAT_REPORTS = 'отчётов у этого телефона'
# Without a connected phone there is no "this phone": the same count is then the folder's own,
# and it says so rather than attributing another device's reports to a phone that is not here.
WHAT_IN_FOLDER = 'отчётов в папке'
WHAT_PANICS = 'из них паник'
WHAT_JETSAM = 'из них Jetsam'
WHAT_PERIOD = 'период отчётов'
WHAT_SET_ASIDE = 'отчётов других телефонов отложено'

STATEMENT = 'Похоже, телефон был под нехваткой памяти в нескольких отчётах.'
CONFIRMS = 'Подтвердит: ещё один отчёт этого телефона с убийством на vm-pageshortage или compressor-space.'
KILLS = 'Отменит: у этого телефона больше нет отчётов с убийством по причине нехватки памяти.'


def family(name, bug_type):
    """Which family a report belongs to, by its type first and its name second."""
    kind = str(bug_type or '')
    lower = str(name or '').lower()
    if kind in PANIC_TYPES or lower.startswith('panic'):
        return 'panic'
    if kind == JETSAM or lower.startswith('jetsam'):
        return 'jetsam'
    if kind == CPU_LIMIT:
        return 'cpu'
    if kind == APP_CRASH or lower.endswith('.crash') or lower.endswith('.ips'):
        return 'app'
    return 'other'


def _header(text):
    first = str(text or '').split('\n', 1)[0].strip()
    if not first.startswith('{'):
        return {}
    try:
        parsed = json.loads(first)
    except ValueError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _body(text):
    parts = str(text or '').split('\n', 1)
    if len(parts) < 2:
        return {}
    try:
        parsed = json.loads(parts[1])
    except ValueError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _when(value):
    text = str(value or '').strip()
    for shape in ('%Y-%m-%d %H:%M:%S.%f %z', '%Y-%m-%d %H:%M:%S %z', '%Y-%m-%d %H:%M:%S'):
        try:
            return datetime.strptime(text, shape).strftime('%Y-%m-%d %H:%M')
        except ValueError:
            continue
    return text[:16]


def scan(folder, product=''):
    """Every report in the folder, one per incident, with the phone it belongs to.

    A report whose product is not the one asked for is kept aside, not dropped: the card prints
    how many, so a technician knows the folder holds more than this phone.
    """
    root = Path(folder)
    found, set_aside = [], 0
    seen = set()
    for path in sorted(root.glob('*')):
        if not path.is_file() or path.suffix.lower() not in ('.ips', '.crash'):
            continue
        try:
            text = path.read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        head = _header(text)
        payload = _body(text) if head else {}
        bug_type = str(head.get('bug_type') or payload.get('bug_type') or '')
        incident = str(head.get('incident_id') or payload.get('incident') or '')
        this_product = str(payload.get('product') or '')
        if product and this_product and this_product != product:
            set_aside += 1
            continue
        key = incident or '%s|%s' % (path.name, head.get('timestamp') or '')
        if key in seen:
            continue
        seen.add(key)
        try:
            pulled = datetime.fromtimestamp(path.stat().st_mtime).strftime('%Y-%m-%d %H:%M')
        except OSError:
            pulled = ''
        found.append({'path': str(path), 'name': path.name, 'bug_type': bug_type,
                      'incident': incident, 'product': this_product,
                      'event_at': _when(head.get('timestamp')),
                      'pulled_at': pulled,
                      'family': family(path.name, bug_type),
                      'reason': _reason(payload)})
    return found, set_aside


def _reason(payload):
    for entry in payload.get('processes') or []:
        if isinstance(entry, dict) and entry.get('reason'):
            return str(entry.get('reason'))
    return ''


def claims(folder, product=''):
    """The folder as claims: counts with their dates, a link per fingerprint the table carries,
    and one hypothesis when the reports themselves show a memory shortage."""
    found, set_aside = scan(folder, product)
    made = []
    made.append(C.count(WHAT_REPORTS if product else WHAT_IN_FOLDER, len(found),
                        'folder: one per incident_id'))
    if set_aside:
        made.append(C.count(WHAT_SET_ASIDE, set_aside, 'folder: other products'))
    if not found:
        return made, {'reports': [], 'set_aside': set_aside}
    counts = {'panic': 0, 'jetsam': 0, 'cpu': 0, 'app': 0, 'other': 0}
    for report in found:
        counts[report['family']] = counts.get(report['family'], 0) + 1
    made.append(C.count(WHAT_PANICS, counts['panic'], 'folder: bug_type 210 / panic-*'))
    made.append(C.count(WHAT_JETSAM, counts['jetsam'], 'folder: bug_type 298'))
    dates = sorted(report['event_at'] for report in found if report['event_at'])
    if dates:
        # The dates are numbers, and in a right-to-left sentence two numeric runs swap ends.
        # They are wrapped in a left-to-right isolate so the range reads oldest first on any
        # page, whatever the language of the sentence around it.
        made.append(C.count(WHAT_PERIOD, '\u2066%s → %s\u2069' % (dates[0], dates[-1]),
                            'folder: header timestamps'))
    readings = list(made)

    table = L.table()
    by_id = {row['rule_id']: row for row in table.rows}
    for report in found:
        rule = report['reason']
        if not rule or rule not in by_id:
            continue
        entry = by_id[rule]
        label = entry['source_ref'].get('label') or ''
        try:
            made.append(C.link(rule, entry['mapped_target']['name'],
                               entry['mapped_target']['kind'], L.NAME, rule, label,
                               label if entry['source_ref'].get('label_kind') == 'confidence' else '',
                               rests_on=readings))
        except C.ClaimError:
            continue

    shortage = [report for report in found
                if report['reason'] and report['reason'] in jetsam.SHORTAGE]
    if shortage:
        try:
            made.append(C.hypothesis(STATEMENT, {}, readings, CONFIRMS, KILLS))
        except C.ClaimError:
            pass
    return made, {'reports': found, 'set_aside': set_aside, 'counts': counts}
