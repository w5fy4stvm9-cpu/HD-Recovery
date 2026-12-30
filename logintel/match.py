"""The offline fault matcher: patterns built from the table, ranked by what actually matched.

Idea 29. It answers one question - given what a phone showed, which documented paths does that
touch - and it answers it without writing a single condition of its own.

Three rules, and what each one costs if broken:

1. **A pattern is built from table rows only.** Every condition inside a pattern is a row of
   logintel_links.json: an error code, a checkpoint, a panic code, a register. A condition with
   no row behind it does not exist here, because a pattern is a claim about the workbook and a
   hand-written condition would be a claim about nothing. Patterns are grouped by the part the
   rows point at: the rows that name the same target are the paths to that target.
2. **Rank by how many conditions matched, never by a percentage.** A pattern says "three of
   four", names the three that were read and the one that was missing. A percentage would be a
   number with no source, and it would hide which condition is missing - the one thing a
   technician can go and read.
3. **A catalogue path and a bench-confirmed path must not look alike.** Beside every pattern
   the card shows how many workshop cases carry one of its codes, and what their outcomes were.
   Zero recorded means the path comes out of the workbook and nothing more. Cases with outcomes
   mean a technician has been here before, and the outcomes are his words, not a proof.

Nothing here decides a fault. A pattern that matched every condition is a hypothesis, with what
would confirm it and what would kill it, taken from the catalogue's own sentences.
"""
from . import claim as C
from . import links as L

WHAT_PATTERNS = 'путей, задетых тем, что прочитано'
WHAT_FULL = 'из них совпали все условия'
WHAT_CONFIRMED = 'из них с записанными случаями'
STATEMENT = 'Похоже, путь к {target} подтверждается тем, что прочитано'
CONFIRMS = 'все условия этого пути прочитаны, и хотя бы один случай на стенде закрыт тем же кодом'
KILLS = 'одно из условий не встречается у этого телефона, или закрытые случаи кончились другим ремонтом'


def build(table=None, limit_targets=None):
    """The patterns: rows grouped by the part they point at, each condition a real row."""
    table = table or L.table()
    groups, spelling = {}, {}
    for row in table.rows:
        target = str(row['mapped_target'].get('name') or '').strip()
        if not target:
            continue
        # The same fold he approved for the link table: case and spacing are the sources'
        # formatting, so two rows that name the same part that way are one path. Two genuinely
        # different parts keep their own path.
        key = ' '.join(target.split()).casefold()
        spelling.setdefault(key, target)
        groups.setdefault(key, []).append(row)
    patterns = []
    for key, rows in groups.items():
        target = spelling.get(key, key)
        conditions = []
        seen = set()
        for row in rows:
            subject = str(row['match_pattern'].get('text') or '').strip()
            key = (row['log_domain'][0] if row.get('log_domain') else '', subject.casefold())
            if not subject or key in seen:
                continue
            seen.add(key)
            conditions.append({'rule': row['rule_id'], 'subject': subject,
                               'domain': (row.get('log_domain') or [''])[0],
                               'target': target,
                               'source': (row.get('source_ref') or {}).get('file', ''),
                               'label': (row.get('source_ref') or {}).get('label', '')})
        if not conditions:
            continue
        patterns.append({'target': target, 'conditions': conditions,
                         'rows': len(rows), 'domains': sorted({c['domain'] for c in conditions})})
    patterns.sort(key=lambda item: (-len(item['conditions']), item['target']))
    return patterns if not limit_targets else patterns[:limit_targets]


def match(patterns, signals):
    """Which conditions of each pattern the signals actually touch, and which are missing."""
    wanted = {str(item).casefold() for item in signals if str(item).strip()}
    out = []
    for pattern in patterns:
        read, missing = [], []
        for condition in pattern['conditions']:
            (read if condition['subject'].casefold() in wanted else missing).append(condition)
        if not read:
            continue
        out.append({'target': pattern['target'], 'read': read, 'missing': missing,
                    'total': len(pattern['conditions']), 'matched': len(read),
                    'domains': pattern['domains']})
    out.sort(key=lambda item: (-item['matched'], len(item['missing']), item['target']))
    return out


def with_cases(matched, store=None):
    """Attach what the workshop actually recorded for each pattern's codes."""
    from . import workshop
    cases = []
    if store is not None:
        cases = [record for record in (store.get('cases') or {}).values()]
    for entry in matched:
        codes = {condition['subject'].casefold() for condition in entry['read']}
        codes |= {condition['subject'].casefold() for condition in entry['missing']}
        mine = [record for record in cases
                if str(record.get('code') or '').casefold() in codes]
        closed = [record for record in mine if record.get('status') == 'closed']
        entry['cases'] = len(mine)
        entry['cases_closed'] = len(closed)
        entry['outcomes'] = [(record.get('outcome') or {}).get('text', '') for record in closed]
    return matched


def claims(matched, store=None):
    """The counts as readings, and a hypothesis only for a pattern whose every condition read."""
    made = [C.count(WHAT_PATTERNS, len(matched), 'logintel_links.json: patterns touched'),
            C.count(WHAT_FULL, sum(1 for entry in matched if not entry['missing']),
                    'logintel_links.json: patterns with no missing condition')]
    confirmed = sum(1 for entry in matched if entry.get('cases_closed'))
    if matched:
        made.append(C.count(WHAT_CONFIRMED, confirmed,
                            'workshop_cases.json: patterns with a closed case'))
    readings = list(made)
    # One hypothesis, on the path that matched most and is missing nothing: twelve versions of
    # "this path seems to hold" is noise, and the ranking is what says which one is worth saying.
    best = next((entry for entry in matched if not entry['missing']), None)
    if best is not None:
        try:
            made.append(C.hypothesis(STATEMENT, {'target': best['target']}, readings,
                                     CONFIRMS, KILLS))
        except C.ClaimError:
            pass
    return made
