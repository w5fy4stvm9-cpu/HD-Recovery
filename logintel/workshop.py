"""The workshop's memory: the codes that linked to nothing, kept as cases a technician can close.

A panic whose code the link table does not name leaves a question on the bench: something
happened, nobody can say what it was, and the answer will come from the repair that follows.
This module keeps those questions as cases, and keeps them honest:

- **A case is what a technician observed on a real board.** It carries the phone it came from
  (its ECID and serial), the board, the code exactly as the panic wrote it, the report it was
  read in, and the moment the panic happened. Nothing in it is inferred: no part, no cause, no
  guess at what the code means. A case opened from a panic whose code the table cannot name has
  an empty target, and it stays empty.
- **A case that has not been given an outcome stays open and says so.** Nothing fills it in
  later from the link table: if the table learns the code next month, the case does not quietly
  acquire a cause it never had. What the table says today is a separate reading, shown beside
  the case, not inside it.
- **An outcome is a reading of what he did, not proof of what was wrong.** The technician's own
  words, with the moment he wrote them, and the sentence that says exactly that: the case is
  closed by what was done, and the cause is not established by closing it.

Three things a case needs a decision on, and the defaults this build takes, each written here
so it can be changed in one place:

  naming    a case is named by its own number in the order it was opened, with the phone's
            serial: WS-<serial>-<n>. A name is stable and says nothing about the code.
  identity  two panics are the same case when they come from the same phone and carry the same
            code exactly as written. A second panic of that code adds an occurrence to the case
            already open instead of opening a second one.
  closing   a case closes when an outcome is recorded, and only then. Nothing closes it by age,
            by a later table row, or by another panic arriving.
"""
import json
import os
import re
import threading
import time
from pathlib import Path

from . import claim as C

FILENAME = 'workshop_cases.json'
FORMAT = 1
LOCK = threading.RLock()

WHAT_CASE = 'случай'
WHAT_OPEN = 'открытых случаев'
WHAT_OUTCOME = 'исход случая — это чтение того, что было сделано, а не доказательство причины'
# The table learning the code does not close the case: it adds a note the technician can act on.
WHAT_NOTE = 'в таблице появилась строка для этого кода; случай всё ещё открыт'
WHAT_CLOSED = 'закрытых случаев'
WHAT_WITHOUT = 'случаев без исхода'

CODE = re.compile(r'\b(0x[0-9a-fA-F]{2,8})\b')
CALLER = re.compile(r'caller\s+0x[0-9a-fA-F]+')


def path(folder=None):
    """Where the cases live: one file in the app's own data folder, and nowhere else."""
    if folder:
        return Path(folder) / FILENAME
    import core as c
    return c.DATA / FILENAME


def load(folder=None):
    target = path(folder)
    if not target.is_file():
        return {'version': FORMAT, 'cases': {}}
    try:
        raw = json.loads(target.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {'version': FORMAT, 'cases': {}}
    if not isinstance(raw, dict) or not isinstance(raw.get('cases'), dict):
        return {'version': FORMAT, 'cases': {}}
    raw['version'] = FORMAT
    return raw


def save(store, folder=None):
    target = path(folder)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + '.tmp')
    temp.write_text(json.dumps(store, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(temp, target)
    return target


def _stamp(when=None):
    return when or time.strftime('%Y-%m-%d %H:%M')


def _key(serial, code):
    return '%s|%s' % (str(serial or '').strip(), str(code or '').strip())


def open_case(store, code, serial='', ecid='', product='', board='', incident='',
              event_at='', line='', when=None):
    """Open a case for a code the table could not name, or add this panic to the one open.

    The code is kept exactly as the panic wrote it, because a technician comparing his own file
    with this list must see the same characters. Nothing else about the code is filled in.
    """
    code = str(code or '').strip()
    if not code:
        raise ValueError('a case needs the code the panic wrote')
    cases = store.setdefault('cases', {})
    key = _key(serial or ecid, code)
    record = cases.get(key)
    occurrence = {'incident': str(incident or ''), 'event_at': str(event_at or ''),
                  'line': str(line or ''), 'at': _stamp(when)}
    if record is None:
        number = len(cases) + 1
        record = {'id': 'WS-%s-%d' % (str(serial or ecid or 'phone'), number),
                  'code': code, 'serial': str(serial or ''), 'ecid': str(ecid or ''),
                  'product': str(product or ''), 'board': str(board or ''),
                  'opened_at': _stamp(when), 'status': 'open',
                  'occurrences': [occurrence], 'outcome': None}
        cases[key] = record
        return record
    record.setdefault('occurrences', []).append(occurrence)
    return record


def codes_in_message(text):
    """The codes the panic itself wrote, in the order it wrote them.

    Only the panic's own message line and the debugger message are read. A backtrace is full of
    addresses that look exactly like codes, and a case opened on a stack address would be a case
    about nothing - so an address in a backtrace never becomes one.
    """
    import panicread
    report = panicread.read_text(text) if hasattr(panicread, 'read_text') else {}
    lines = []
    for field in ('panic_message', 'debugger_message'):
        value = str((report or {}).get(field) or '')
        if value:
            lines.append(value)
    # The caller address is part of the panic's own line, and it is an address, not a code: it is
    # the same on every panic of that kernel and would open a case about nothing.
    lines = [CALLER.sub('', line) for line in lines]
    found = []
    for line in lines:
        for match in CODE.finditer(line):
            value = match.group(1)
            if value.lower() not in [item.lower() for item in found]:
                found.append(value)
    return found


def from_panic(store, text, serial='', ecid='', product='', board='', incident='',
               event_at='', when=None):
    """Turn the codes of one panic that the table cannot name into open cases.

    A code the table already names is not a case: the answer is in the table, and a case would
    be a question that has been answered. A code it cannot name becomes one, with the phone, the
    board, the code as written and the report it came from - and nothing else.
    """
    from . import links as L
    table = L.table()
    opened, known = [], []
    for code in codes_in_message(text):
        hit = table.find('panic', code, board=board or None)
        if (hit.get('matched') or []):
            known.append(code)
            continue
        opened.append(open_case(store, code, serial=serial, ecid=ecid, product=product,
                                board=board, incident=incident, event_at=event_at, when=when))
    return {'opened': opened, 'known': known}


def record_outcome(store, case_id, text, when=None, what_was_done=''):
    """Close a case with the technician's own words. Only he closes it, and only with words."""
    text = ' '.join(str(text or '').split())
    if not text:
        raise ValueError('an outcome is the technician\'s own words, and this one is empty')
    for record in (store.get('cases') or {}).values():
        if record.get('id') != case_id:
            continue
        record['outcome'] = {'text': text, 'at': _stamp(when),
                             'what_was_done': str(what_was_done or '')}
        record['status'] = 'closed'
        return record
    raise KeyError(case_id)


def note_table(store, table=None):
    """Say, on a case the table can now name, that the table has added a link for its code.

    The note is information for the technician, not an answer: the case stays open, because the
    program does not close a case and does not decide that the new row is the cause. He sees that
    there is something new to try, and closing it stays his.
    """
    from . import links as L
    table = table or L.table()
    noted = []
    for record in (store.get('cases') or {}).values():
        if record.get('status') != 'open':
            continue
        hit = table.find('panic', record.get('code') or '', board=record.get('board') or None)
        matched = hit.get('matched') or []
        if not matched:
            continue
        rule = matched[0]['row']
        record['table_note'] = {'rule': rule['rule_id'],
                                'target': rule['mapped_target']['name'],
                                'at': _stamp()}
        noted.append(record['id'])
    return noted


def cases_for(store, serial=''):
    """Every case for this phone, open first, each as it stands."""
    found = [record for record in (store.get('cases') or {}).values()
             if not serial or record.get('serial') == serial]
    found.sort(key=lambda record: (record.get('status') != 'open', record.get('opened_at', '')))
    return found


def counts(store, serial=''):
    found = cases_for(store, serial)
    opened = [record for record in found if record.get('status') == 'open']
    return {'open': len(opened), 'closed': len(found) - len(opened),
            'without_outcome': len(opened), 'total': len(found)}


def claims(store, serial=''):
    """The cases as claims: one reading per case, and the closing sentence on a closed one."""
    found = cases_for(store, serial)
    made = []
    summary = counts(store, serial)
    made.append(C.count(WHAT_OPEN, summary['open'], 'workshop_cases.json: status open'))
    if summary['closed']:
        made.append(C.count(WHAT_CLOSED, summary['closed'], 'workshop_cases.json: status closed'))
    readings = list(made)
    for record in found:
        text = '%s · %s' % (record['id'], record['code'])
        if record.get('product'):
            text += ' · ' + record['product']
        made.append(C.count(WHAT_CASE, text, 'workshop_cases.json: %s' % record['id']))
        note = record.get('table_note') or {}
        if note.get('target'):
            # New information, not a new answer: the case is still open and still his to close.
            made.append(C.count(WHAT_NOTE, '%s — %s' % (note.get('rule', ''),
                                                        note.get('target', '')),
                                'workshop_cases.json: %s table_note' % record['id']))
        outcome = record.get('outcome') or {}
        if outcome.get('text'):
            # The outcome is what he did, in his own words, with the moment he wrote it - and
            # the label itself says it is not proof of a cause, so the sentence cannot be read
            # as one.
            made.append(C.count(WHAT_OUTCOME, '%s — %s' % (outcome['text'], outcome.get('at', '')),
                                'workshop_cases.json: %s outcome' % record['id']))
    return made, summary
