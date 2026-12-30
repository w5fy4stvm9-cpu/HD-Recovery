"""A JetsamEvent report (bug_type 298), in the three kinds the family is built on.

`JetsamEvent-*.ips` is the memory manager's report: under pressure it killed one or more
processes, and the file is a snapshot of every process and of the device's memory at that
moment. The file is two documents, not one - the first line is a small header JSON and
everything after that newline is the body JSON, usually pretty-printed - so it is never parsed
as a single document.

What this module says, and in which of the three kinds:

  reading     every number comes from the file: how many processes it lists, how many it says
              were killed, the largest process, the page size and the free pages. Each reading
              carries the path inside the file it came from, so the same figure can be found.
  link        a killed process's reason joined to a row of the link table, when the table has a
              row for it. Where the table has none, there is no link line: a reason code is not
              a part, and inventing the join would be the thing this family exists to prevent.
  hypothesis  memory pressure, and only when the report itself shows a kill for a memory
              shortage. It carries what would confirm it and what would kill it, and it never
              says a part is bad or that the memory is faulty.

The entry filter is exact: the first line must be JSON carrying bug_type, 298 for a JetsamEvent
and 288 for the CPU resource limit report. Anything else is refused with a sentence that says
it is not that kind of report - never parsed hopefully.
"""
import json
from pathlib import Path

from . import claim as C
from . import links as L

BUG_TYPE = '298'
CPU_RESOURCE_LIMIT = '288'

# The reasons that say the system was short of memory rather than that one process was large.
# Only these can carry the memory-pressure hypothesis; a per-process-limit kill says the process
# passed its own limit, which is a different statement.
SHORTAGE = ('vm-pageshortage', 'vm-compressor-space-shortage', 'compressor-space',
            'vnode-limit', 'highwater', 'fc-thrashing', 'jettisoned')

# Catalogue keys for the numbers, so a count is named in the language on screen.
WHAT_PROCESSES = 'процессов в отчёте'
WHAT_KILLED = 'из них убито'
WHAT_LARGEST = 'самый большой процесс'
WHAT_PAGE = 'размер страницы в байтах'
WHAT_FREE = 'свободных страниц'

STATEMENT = 'Похоже, телефон был под нехваткой памяти, когда система убивала процессы.'
CONFIRMS = 'Подтвердит: другой процесс в этом же отчёте убит с причиной vm-pageshortage или compressor-space.'
KILLS = 'Отменит: в отчёте нет ни одного процесса, убитого по причине нехватки памяти.'


class NotAReport(ValueError):
    """A file that is not one of these reports. The sentence says which kind it is not."""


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


def body(text):
    parts = str(text or '').split('\n', 1)
    if len(parts) < 2 or not parts[1].strip():
        raise NotAReport('report-has-no-body')
    try:
        parsed = json.loads(parts[1])
    except ValueError:
        raise NotAReport('report-body-is-not-json')
    if not isinstance(parsed, dict):
        raise NotAReport('report-body-is-not-json')
    return parsed


def megabytes(pages, page_size):
    """Pages as megabytes, one decimal, or None when the file does not carry both numbers."""
    try:
        count, size = float(pages), float(page_size)
    except (TypeError, ValueError):
        return None
    if count < 0 or size <= 0:
        return None
    return round(count * size / (1024.0 * 1024.0), 1)


def killed(payload, page_size):
    """The processes the report says were killed: a reason, or the pages released at the kill."""
    out = []
    for entry in payload.get('processes') or []:
        if not isinstance(entry, dict):
            continue
        reason = str(entry.get('reason') or '')
        if not reason and entry.get('killDelta') is None:
            continue
        out.append({'name': str(entry.get('name') or ''), 'pid': entry.get('pid'),
                    'reason': reason,
                    'mb': megabytes(entry.get('rpages'), page_size),
                    'lifetime_mb': megabytes(entry.get('lifetimeMax'), page_size)})
    return out


def parse(path):
    """The file as it is: header, body, and the counts that follow from them."""
    target = Path(path)
    answer = {'state': 'ok', 'path': str(target), 'header': {}, 'body': {}, 'bug_type': '',
              'processes': 0, 'killed': [], 'page_size': None, 'pages': {}, 'reason': ''}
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
    if answer['bug_type'] != BUG_TYPE:
        answer['state'] = ('cpu-resource-limit' if answer['bug_type'] == CPU_RESOURCE_LIMIT
                           else 'not-that-kind-of-report')
        answer['reason'] = answer['bug_type']
        return answer
    try:
        payload = body(text)
    except NotAReport as error:
        answer['state'] = 'unreadable-body'
        answer['reason'] = str(error)
        return answer
    answer['body'] = payload
    status = payload.get('memoryStatus') if isinstance(payload.get('memoryStatus'), dict) else {}
    answer['page_size'] = status.get('pageSize')
    pages = status.get('memoryPages') if isinstance(status.get('memoryPages'), dict) else {}
    answer['pages'] = {str(k): v for k, v in pages.items() if isinstance(v, (int, float))}
    answer['processes'] = len([p for p in payload.get('processes') or [] if isinstance(p, dict)])
    answer['killed'] = killed(payload, answer['page_size'])
    return answer


def claims(path, language=None):
    """The report as claims: readings first, then a link where the table has a row, then a
    hypothesis only when the report itself shows a kill for a memory shortage."""
    card = parse(path)
    if card['state'] != 'ok':
        return [], card
    made = []
    made.append(C.count(WHAT_PROCESSES, card['processes'], 'body.processes'))
    made.append(C.count(WHAT_KILLED, len(card['killed']), 'body.processes[].reason'))
    largest = str(card['body'].get('largestProcess') or '')
    if largest:
        made.append(C.count(WHAT_LARGEST, largest, 'body.largestProcess'))
    if card['page_size'] is not None:
        made.append(C.count(WHAT_PAGE, card['page_size'], 'body.memoryStatus.pageSize'))
    if card['pages'].get('free') is not None:
        made.append(C.count(WHAT_FREE, card['pages']['free'], 'body.memoryStatus.memoryPages.free'))
    readings = list(made)

    table = L.table()
    by_id = {row['rule_id']: row for row in table.rows}
    for row in card['killed']:
        rule = row['reason']
        if not rule or rule not in by_id:
            # No row in the table for this reason: no link line. A reason code is not a part.
            continue
        entry = by_id[rule]
        try:
            made.append(C.link(row['name'], entry['mapped_target']['name'],
                               entry['mapped_target']['kind'], L.NAME, rule,
                               entry['source_ref'].get('label') or '',
                               entry['source_ref'].get('label') if entry['source_ref'].get('label_kind') == 'confidence' else '',
                               rests_on=readings))
        except C.ClaimError:
            continue

    if any(row['reason'] in SHORTAGE for row in card['killed']):
        try:
            made.append(C.hypothesis(STATEMENT, {}, readings, CONFIRMS, KILLS))
        except C.ClaimError:
            pass
    return made, card
