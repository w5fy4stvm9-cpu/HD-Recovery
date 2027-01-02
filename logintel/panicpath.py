"""A panic, followed from its own lines to the parts the link table names.

Idea 2. Four modules already read a panic - panicread for the report, panicref for the codes it
carries, panicsensors for the sensors it mentions, panicrank for what to check first - and this
one puts them on the same line as the link table. It does not re-read the panic and it does not
decide anything the others already decided.

The layers, kept apart:

  reading     the panic's own words: the message line with the number of the line it stands on,
              and every code the text carries, each with its line. A reading is the file talking.
  link        a code joined to a row of logintel_links.json, because that row's pattern is what
              the text matched. Where the table has no row for a code, there is no link line -
              the same honest shape the jetsam reader keeps, and a test states it.
  hypothesis  what the linked parts together might mean, and only when a link exists to stand on.
              It carries what would confirm it and what would kill it, and it never says a part
              is bad.

Nothing here writes, sends or touches a device: a panic is read from a file that is already on
disk.
"""
import re

import panicread
import panicsensors

from . import claim as C
from . import links as L

PANIC_LINE = re.compile(r'panic\(cpu (\d+) caller (0x[0-9a-fA-F]+)\): (.*)$')
CODE = re.compile(r'\b(0x[0-9a-fA-F]{2,8})\b')
I2C = re.compile(r'\b(i2c\d|spmi\d|smc)\b', re.I)

STATEMENT = 'Похоже, паника указывает на {target} — это версия, а не результат'
CONFIRMS = 'тот же код в другой панике этого же телефона'
KILLS = 'код меняется от паники к панике, или проверка на стенде говорит, что деталь цела'


def _lines(text):
    return str(text or '').splitlines()


def readings(text):
    """What the panic text itself says, each with the line it stands on."""
    out = []
    for number, line in enumerate(_lines(text), 1):
        hit = PANIC_LINE.search(line)
        if hit:
            out.append(C.reading(line.strip(), str(number)))
            break
    for number, line in enumerate(_lines(text), 1):
        hit = CODE.search(line)
        if hit and 'panic(' not in line:
            out.append(C.reading(line.strip(), str(number)))
            break
    return out


def codes(text):
    """Every hex code the text carries, with the line it was found on, in order."""
    found = []
    for number, line in enumerate(_lines(text), 1):
        for match in CODE.finditer(line):
            value = match.group(1)
            if value.lower() not in [item[0].lower() for item in found]:
                found.append((value, number))
    return found


def claims(text, board='', limit=8):
    """The panic as claims, and the counts of what linked and what did not."""
    made = readings(text)
    summary = {'readings': len(made), 'codes': len(codes(text)), 'linked': 0, 'unlinked': [],
               'matched': [], 'unresolved': 0, 'board': board, 'hypotheses': []}
    if not made:
        return made, summary
    table = L.table()
    seen, shown_parts = set(), set()
    for value, number in codes(text):
        found = table.find('panic', value, board=board or None)
        # A row that matched but whose source never said which models it covers is not used as
        # the answer for this phone: it is counted, and the card says so, because an unresolved
        # scope is not evidence for this board.
        summary['unresolved'] += len(found.get('unresolved') or [])
        # A row that actually matched is the only thing that can become a link. A wordless row
        # is read from both lists: it can never be a link, and the hypothesis is the only place
        # it may speak, so an unknown model range does not silence it - the card keeps counting
        # those rows out loud while the hypothesis says what would confirm or kill it.
        pairs = ([(hit, True) for hit in (found.get('matched') or [])]
                 + [(hit, False) for hit in (found.get('unresolved') or [])])
        for hit, scoped in pairs:
            row = hit['row']
            # A row with no certainty word never becomes a link line, but it can still stand as
            # a hypothesis when its source gave a step that would confirm it: the tag stays true
            # of the row, and the hypothesis is what the row can feed.
            if row.get('link_status') != L.LINK_STATUS:
                step = str(row.get('verification_step') or '').strip()
                kind = row.get('verification_kind') or ('step' if step else '')
                if (row.get('claim_tier') == 'CONDITIONAL_HINT' and kind == 'step' and step
                        and row['rule_id'] not in seen):
                    try:
                        made.append(C.hypothesis('Это совпадает с правилом {rule} из таблицы',
                                                 {'rule': row['rule_id']}, made[:1],
                                                 step, KILLS))
                        seen.add(row['rule_id'])
                        summary.setdefault('hypotheses', []).append(row['rule_id'])
                    except C.ClaimError:
                        pass
                continue
            if not scoped:
                # Not a link: an unresolved scope is not evidence for this board.
                continue
            # Two sources can name the same code and the same part - the panic reference and the
            # sensor table both do - and "Tail Flex Cable" and "Tail flex cable" are one part.
            # The card shows the mapping once; the second row is counted, not printed twice.
            part = str(row['mapped_target']['name'] or '').strip().casefold()
            if (row['rule_id'] in seen or (value, part) in shown_parts
                    or len(summary['matched']) >= limit):
                summary['repeated'] = summary.get('repeated', 0) + 1
                continue
            shown_parts.add((value, part))
            label = row['source_ref'].get('label') or ''
            certainty = label if row['source_ref'].get('label_kind') == 'confidence' else ''
            try:
                made.append(C.link(value, row['mapped_target']['name'],
                                   row['mapped_target']['kind'], L.NAME, row['rule_id'],
                                   label, certainty, rests_on=made[:1]))
            except C.ClaimError:
                continue
            seen.add(row['rule_id'])
            summary['matched'].append({'code': value, 'rule': row['rule_id'],
                                       'target': row['mapped_target']['name']})
            summary['linked'] += 1
        if not any(item['code'] == value for item in summary['matched']):
            summary['unlinked'].append(value)
    links = [item for item in made if item.kind == C.LINK]
    if links:
        targets = [item.target for item in links]
        try:
            made.append(C.hypothesis(STATEMENT, {'target': '، '.join(targets[:3])},
                                     list(made[:1]) + [links[0]], CONFIRMS, KILLS))
        except C.ClaimError:
            pass
    return made, summary
