"""A modem crash file, read for what it says about the baseband and nothing more.

Idea 39. A modem crash is the one place in this family where a code can look like a verdict on
the baseband: a file full of baseband lines reads like a diagnosis before anything has been
checked. So the three kinds are kept strictly apart here:

  reading     the file's own header (bug_type, timestamp, os_version, incident_id) and every
              line in it that names the baseband or the modem, quoted with its line number.
              Nothing else is claimed about the file's contents.
  link        a baseband line joined to a row of logintel_links.json whose pattern matched it,
              and no link where the table has no row.
  hypothesis  what the lines together might mean - with what would confirm it and what would
              kill it, and never the sentence "the baseband is failing", which this program
              cannot know from a file.

No field is assumed. The header is read for the four keys above and nothing else; the body is
searched for baseband lines and nothing else; a file that carries none produces readings of the
header and no baseband reading at all, and says so.

Until a real modem crash file has gone through this reader, the shape it expects is the one the
format documents: a first line of JSON carrying bug_type, then the body. The tests use the
repo's real panic sample (which carries no baseband line) and a fixture in that shape.
"""
import json
import re
from pathlib import Path

from . import claim as C
from . import links as L

# The words a baseband line uses in the files this family reads.
BASEBAND = re.compile(r'\b(baseband|modem|bb_[a-z]+|basebandversion|basebandstatus)\b', re.I)
CODE = re.compile(r'\b(0x[0-9a-fA-F]{2,8}|-?\d{1,4})\b')

WHAT_LINES = 'строк про baseband в файле'
WHAT_HEADER = 'ключей в заголовке файла'
STATEMENT = 'Похоже, строки про baseband в этом файле указывают на {target}'
CONFIRMS = 'тот же код в другом файле этого телефона, или восстановление останавливается на модеме'
KILLS = 'тот же код на телефоне, у которого baseband работает, или файл без строк про baseband'


class NotAReport(ValueError):
    """A file that is not a crash report this reader can read."""


def header(text):
    first = str(text or '').split('\n', 1)[0].strip()
    if not first.startswith('{'):
        raise NotAReport('not-that-kind-of-report')
    try:
        parsed = json.loads(first)
    except ValueError:
        raise NotAReport('not-that-kind-of-report')
    if not isinstance(parsed, dict) or not parsed.get('bug_type'):
        raise NotAReport('not-that-kind-of-report')
    return parsed


def baseband_lines(text):
    """Every line that names the baseband or the modem, with the number it stands on."""
    found = []
    for number, line in enumerate(str(text or '').splitlines(), 1):
        if BASEBAND.search(line):
            found.append((number, line.strip()))
    return found


def read(path):
    """The header, the baseband lines, and which of the header's keys the file carried."""
    target = Path(path)
    answer = {'state': 'ok', 'path': str(target), 'header': {}, 'bug_type': '',
              'lines': [], 'carried': [], 'reason': ''}
    try:
        text = target.read_text(encoding='utf-8', errors='replace')
    except OSError as error:
        answer['state'] = 'unreadable'
        answer['reason'] = str(error)[:200]
        return answer
    try:
        head = header(text)
    except NotAReport as error:
        answer['state'] = 'not-that-kind-of-report'
        answer['reason'] = str(error)
        return answer
    answer['header'] = head
    answer['bug_type'] = str(head.get('bug_type') or '')
    for key in ('bug_type', 'timestamp', 'os_version', 'incident_id'):
        if head.get(key) not in (None, ''):
            answer['carried'].append(key)
    answer['lines'] = baseband_lines(text)
    return answer


def claims(path, board=''):
    """The file as claims: the header and the baseband lines read, the table joined, nothing
    said about the baseband being at fault."""
    card = read(path)
    if card['state'] != 'ok':
        return [], card
    made = [C.count(WHAT_HEADER, len(card['carried']), 'header: bug_type, timestamp, os_version, incident_id'),
            C.count(WHAT_LINES, len(card['lines']), 'body: lines naming baseband or modem')]
    readings = list(made)
    for number, line in card['lines']:
        readings.append(C.reading(line, str(number)))
    made.extend(readings[2:])
    table = L.table()
    summary = {'lines': len(card['lines']), 'linked': 0, 'unlinked': 0, 'carried': card['carried']}
    for number, line in card['lines']:
        # Only checkpoints. The table can turn a baseband line into a link, and the rows that
        # describe a checkpoint in the restore path are the ones that answer a modem line. An
        # error code row is not used here, and nothing outside the table is invented.
        hits = [hit for hit in (table.find('restore', line, board=board or None).get('matched') or [])
                if str(hit['row']['rule_id']).startswith('CP-')][:1]
        if not hits:
            summary['unlinked'] += 1
            continue
        row = hits[0]['row']
        label = row['source_ref'].get('label') or ''
        try:
            made.append(C.link(row['match_pattern']['text'], row['mapped_target']['name'],
                               row['mapped_target']['kind'], L.NAME, row['rule_id'], label,
                               label if row['source_ref'].get('label_kind') == 'confidence' else '',
                               rests_on=readings))
        except C.ClaimError:
            summary['unlinked'] += 1
            continue
        summary['linked'] += 1
        summary.setdefault('targets', []).append(row['mapped_target']['name'])
    links = [item for item in made if item.kind == C.LINK]
    if links:
        try:
            made.append(C.hypothesis(STATEMENT, {'target': '، '.join(summary.get('targets', [])[:2])},
                                     list(readings[:1]) + [links[0]], CONFIRMS, KILLS))
        except C.ClaimError:
            pass
    return made, summary
