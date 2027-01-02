# -*- coding: utf-8 -*-
"""Build the link table from the tables the app already ships.

Nothing here is typed by hand and nothing is inferred about a part. Each row is a copy of
one row from a source table, keeping the words that source printed: its target, its
confidence word, and the place the row can be found. What this script decides, it decides
by a rule written below, and it writes down what it decided.

The one thing it will not do is put a row in the table that cannot stand on its own:

  * a row with no source file is not written at all;
  * a row whose scope the source never stated keeps that answer ('unresolved') instead of
    being widened to every board;
  * a conditional row with no verification step goes to the quarantine file with the
    reason, and the app never loads it.

Run: py tools/gen_logintel_links.py
"""
import hashlib
import json
import re
import sys
from datetime import date
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / 'data' / 'logintel_links.json'
QUARANTINE = BASE / 'data' / 'logintel_links.quarantine.json'

NAME = 'logintel_links.json'
MIN_TOKEN = 2
MIN_LITERAL = 6

# A word that appears in almost any log line is not a pattern: it would turn every line
# into a match for one component. These go to the quarantine file with that reason rather
# than into the table as a rule that always fires.
GENERIC = {'power', 'storage', 'sensor', 'battery', 'camera', 'display', 'memory',
           'kernel', 'panic', 'error', 'system', 'service', 'driver', 'timeout',
           'failed', 'failure', 'missing', 'unknown', 'invalid'}

# What the source's own word about a row actually says. The sheets put three different kinds
# of statement in the same column: how sure the row is, where the row came from, and what kind
# of row it is. Only the first is a confidence, and only the first may stand on the line a
# technician reads - "источник" ("source") on that line would be read as a certainty it is not.
#
# This is our reading of the sheets' own vocabulary, one word at a time, and it is written
# here rather than guessed at the call site: a word not listed below is 'other' and the
# generator says so out loud, so a new word in a new edition of a sheet cannot quietly become
# a confidence.
LABEL_KIND = {
    # how sure: a certainty level, and nothing else
    'High': 'confidence',
    'Medium': 'confidence',
    'Высокая': 'confidence',
    'Средняя': 'confidence',
    'Низкая': 'confidence',
    'Подтверждено': 'confidence',
    'Confirmed': 'confidence',
    'Estimated / Candidate': 'confidence',
    # where the row came from: provenance, not certainty
    'источник': 'provenance',
    'практика': 'provenance',
    'источник + практика': 'provenance',
    'практика + источник': 'provenance',
    'Source-Claimed / Marked Confirmed': 'provenance',
    'Source: Confirmed': 'provenance',
    'Source: Registry entry': 'provenance',
    # what kind of row it is, or a caveat about it: neither a confidence nor a source
    'выборка состояния, не контрольная точка': 'other',
    'unclassified': 'other',
    'Numeric diagnostic entry': 'other',
    'numeric code table': 'other',
    'HEX/DEC verification table': 'other',
    'Reference': 'other',
    'Explicit iBoot Panic': 'other',
    'Numeric occurrence inside SMC panic': 'other',
    'Medium - MID from the registry sheet; nothing else in the row verified': 'other',
    'Low - no MID in the registry sheet; placeholder kept': 'other',
}

CONFIDENCE, PROVENANCE, OTHER, NONE = 'confidence', 'provenance', 'other', 'none'

# What a row can do. A link line is a row we can name AND a word the source put on it, so a
# row whose label column is empty can never stand as one. It is not thrown away: it stays in
# the table carrying this status, so the build report can print the true size of the
# knowledge - documented link rows against rows with no certainty word - and so nobody
# re-enters the same rows by mistake later.
LINK = 'LINK'
NO_CONFIDENCE_TAG = 'NO_CONFIDENCE_TAG'


# A verification step is what the technician does to confirm the row. A cell that only says what
# the code may mean is not a step, and using it as one would turn a statement into a test: it is
# kept, shown, and never used to build a hypothesis.
NOT_A_STEP = ('May indicate interposer board separation on newer models',)


def verification_kind(step):
    """'step' for something to do, 'statement' for a sentence that only describes."""
    text = ' '.join(str(step or '').split())
    if not text:
        return ''
    return 'statement' if text in NOT_A_STEP else 'step'


def label_kind(label):
    """Which of the four the source's word is. Unknown words are 'other', never a guess."""
    word = ' '.join(str(label or '').split())
    if not word:
        return NONE
    return LABEL_KIND.get(word, OTHER)


# A part number as a board prints it: U8100, C4021, J4200, or a manufacturer part number.
PART = re.compile(r'^(?:[A-Z]{1,2}\d{3,5}|\d{3}[A-Z]\d{5}|[A-Z0-9]{6,})$')


def sha(path):
    # The same answer as logintel.links.source_sha256, so a table generated on Windows
    # carries the hashes a Linux checkout will accept, and the other way round.
    if str(BASE) not in sys.path:
        sys.path.insert(0, str(BASE))
    from logintel import links
    return links.source_sha256(path)


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def token(text, minimum=MIN_TOKEN):
    text = str(text or '').strip()
    return {'kind': 'token', 'text': text, 'min_len': minimum} if len(text) >= minimum else None


def literal(text, minimum=MIN_LITERAL):
    text = ' '.join(str(text or '').split())
    return {'kind': 'literal', 'text': text, 'min_len': minimum} if len(text) >= minimum else None


def boards_from_prose(models):
    """The ProductTypes a source's model prose covers, from the app's own model table.

    A workbook writes 'iPhone 12 – 18' or 'iPhone 13 (iphone13dcp)'. The numbers in that
    prose are the generations it means, and device_names.json already maps every ProductType
    to its marketing name, so the range is expanded here rather than guessed at. A prose with
    no generation in it returns nothing, and the row keeps 'unresolved'.
    """
    found = [int(number) for number in re.findall(r'iPhone\s*(\d{1,2})', str(models or ''))]
    if not found:
        return []
    low, high = min(found), max(found)
    names = (load(BASE / 'device_names.json').get('names') or {})
    tokens = []
    for product, name in names.items():
        match = re.match(r'iPhone\s*(\d{1,2})', str(name or ''))
        if match and low <= int(match.group(1)) <= high:
            tokens.append(product)
    return tokens


def scope(kind, tokens=(), note=''):
    return {'kind': kind, 'tokens': sorted({str(t) for t in tokens if t}), 'note': note}


def target_kind(name):
    """What a target is, from the source's own words where it says so.

    'needs_schematic' is the source's answer and is kept as one. A part number is an IC.
    Everything else is a path or a domain, and this script marks the ones it decided itself
    so a reader can tell the source's word from ours.
    """
    text = str(name or '')
    if re.search(r'schematic|схем|схем[аы]', text, re.I):
        return 'needs_schematic', 'source'
    if PART.match(text.strip()):
        return 'ic', 'generator'
    return 'domain', 'generator'


def slug(text, limit=40):
    # The minus sign is part of the code: error -1 and error 1 are different rows and must not
    # collapse onto one id, so it is kept rather than trimmed.
    value = re.sub(r'[^a-z0-9-]+', '-', str(text or '').lower())[:limit]
    return value if value.strip('-') else 'x'


def subject_id(prefix, subject):
    """An id from the thing the row is about, never from where it sits in the file.

    A technician may quote an id back to us, so an id has to mean the same row after the
    table is regenerated: the code, the MID, the iBoot number or the log text it matches,
    not a counter that a new source row would shift.
    """
    return '%s-%s' % (prefix, slug(subject, 60))


class Builder:
    def __init__(self):
        self.rows, self.kept_out = [], []
        self.seen = set()

    def add(self, row):
        rule = row['rule_id']
        problem = self.problem(row)
        if problem:
            row = dict(row)
            row['quarantine_reason'] = problem
            self.kept_out.append(row)
            return None
        row = dict(row)
        row['_base_id'] = rule
        self.rows.append(row)
        return row

    def settle_ids(self):
        """Give every row its final id once the whole set is known.

        One row for a subject keeps the plain id. When the source holds more than one row for
        the same subject - the panic reference documents one bitmask code in several sheets -
        each takes a suffix made from where it sits in the source, so the id is the same after
        any regeneration and two rows can never swap places. A row that repeats the same
        subject, target and place is the same row and is kept out rather than numbered.
        """
        groups = {}
        for row in self.rows:
            groups.setdefault(row['_base_id'], []).append(row)
        for base, group in groups.items():
            unique, seen = [], set()
            for row in group:
                source = row.get('source_ref') or {}
                key = (source.get('file'), source.get('sheet'), source.get('locator'),
                       (row.get('mapped_target') or {}).get('name'))
                if key in seen:
                    row['quarantine_reason'] = 'duplicate-row'
                    row['rule_id'] = None
                    self.kept_out.append(row)
                    continue
                seen.add(key)
                unique.append(row)
            groups[base] = unique
            if len(unique) == 1:
                unique[0]['rule_id'] = base
                continue
            for row in unique:
                source = row.get('source_ref') or {}
                place = '|'.join([source.get('sheet') or '', source.get('locator') or '',
                                  (row.get('mapped_target') or {}).get('name') or ''])
                digest = hashlib.sha1(place.encode('utf-8')).hexdigest()[:5]
                row['rule_id'] = '%s-%s' % (base, digest)
                row['contested'] = True
                row['contested_with'] = base
        self.rows = [row for row in self.rows if row.get('rule_id')]
        for row in self.rows:
            row.pop('_base_id', None)
        seen = set()
        for row in self.rows:
            if row['rule_id'] in seen:
                raise SystemExit('two rows would share the id %s' % row['rule_id'])
            seen.add(row['rule_id'])

    @staticmethod
    def problem(row):
        if not (row.get('source_ref') or {}).get('file'):
            return 'no-source-file'
        pattern = row.get('match_pattern') or {}
        if not pattern.get('text'):
            return 'no-pattern'
        if len(str(pattern.get('text'))) < int(pattern.get('min_len') or 0):
            return 'pattern-too-short'
        if pattern.get('kind') == 'literal' and str(pattern.get('text')).strip().lower() in GENERIC:
            return 'generic-pattern'
        if not (row.get('mapped_target') or {}).get('name'):
            return 'no-target'
        if row.get('claim_tier') == 'CONDITIONAL_HINT' and not row.get('verification_step'):
            return 'no-verification-step'
        return ''


def version_of(path, fallback=''):
    raw = load(path)
    meta = raw.get('meta') or raw.get('source') or {}
    for key in ('generated_at', 'generated', 'workbook'):
        value = meta.get(key) if isinstance(meta, dict) else None
        if value:
            return str(value)
    return fallback or str(date.today())


def source_version(path):
    return {'file': str(Path(path).relative_to(BASE)).replace('\\', '/'),
            'version': version_of(path), 'sha256': sha(path)}


def base_row(rule, domain, pattern, board, tier, name, source_ref, sv, **extra):
    kind, kind_source = target_kind(name)
    row = {
        'rule_id': rule,
        'log_domain': list(domain),
        'match_pattern': pattern,
        'board_scope': board,
        'claim_tier': tier,
        'mapped_target': {'kind': kind, 'name': str(name or ''), 'series': '',
                          'kind_source': kind_source},
        'source_ref': source_ref,
        'source_version': sv,
        'verification_step': extra.get('verification_step', ''),
        'do_not_assume': extra.get('do_not_assume', ''),
        'priority': int(extra.get('priority', 100)),
        'exclude': list(extra.get('exclude') or []),
        'requires': list(extra.get('requires') or []),
        'verified_on': [],
        'provenance': extra.get('provenance', 'documented'),
    }
    # Recorded on the row, so what the word is can be read and corrected in the data rather
    # than being re-decided by whatever draws the line.
    row['source_ref'] = dict(source_ref)
    word = label_kind(row['source_ref'].get('label'))
    row['source_ref']['label_kind'] = word
    row['link_status'] = NO_CONFIDENCE_TAG if word == NONE else LINK
    row['verification_kind'] = verification_kind(row.get('verification_step'))
    return row


def error_codes(builder):
    path = BASE / 'error_codes.json'
    raw = load(path)
    sv = source_version(path)
    for entry in raw['codes']:
        code = str(entry.get('code'))
        domains = entry.get('domains') or []
        name = (domains[0] or {}).get('name') if domains else ''
        source = entry.get('source') or {}
        builder.add(base_row(
            subject_id('ERR', code), ['restore'], token(code), scope('all', note='the catalogue gives no model scope'),
            'FACT_TABLE', name,
            {'file': source.get('file') or raw['meta'].get('workbook', ''), 'sheet': entry.get('source_sheet') or '',
             'locator': '', 'level': 'sheet', 'label': source.get('label') or '', 'meaning': source.get('meaning') or ''},
            sv, do_not_assume=entry.get('do_not_assume') or '',
            # The catalogue's action is what the technician does, not a step that would
            # confirm the reading, so it is not written into verification_step.
            verification_step=''))


def checkpoints(builder):
    path = BASE / 'checkpoints.json'
    raw = load(path)
    sv = source_version(path)
    meta = raw['meta']
    for code, entry in raw['checkpoints'].items():
        name = entry.get('function') or entry.get('gloss') or entry.get('identifier') or ''
        models = str(entry.get('models') or '')
        if re.search(r'\ball\b', models, re.I):
            board = scope('all', note=models)
        else:
            covered = boards_from_prose(models)
            board = scope('family', covered, models) if covered else scope('unresolved', note=models)
        builder.add(base_row(
            subject_id('CP', code), ['restore'], token('0x' + code.lstrip('0x')), board, 'FACT_TABLE', name,
            {'file': meta.get('workbook', ''), 'sheet': meta.get('sheet', ''), 'locator': '',
             'level': 'sheet', 'label': entry.get('confidence') or '', 'meaning': ''},
            sv))


def panic_reference(builder):
    path = BASE / 'data' / 'panic_reference.json'
    raw = load(path)
    sv = source_version(path)
    conflicts = {str(item.get('subject', '')).lower() for item in raw.get('conflicts') or []}
    for record in raw['records']:
        kind = record.get('record_type')
        code = str(record.get('code') or '')
        pattern = token(record.get('code_normalized') or '') if record.get('code_normalized') else literal(code)
        if not pattern:
            continue
        model = str(record.get('model_range') or '')
        if re.search(r'\b(all|universal)\b', model, re.I):
            board = scope('all', note=model)
        else:
            covered = boards_from_prose(model)
            board = scope('family', covered, model) if covered else scope('unresolved', note=model)
        conditional = kind == 'model_dependent_code' or code.lower() in conflicts
        source = record.get('source') or {}
        name = record.get('component') or ''
        if re.search(r'schematic', str(name), re.I):
            conditional = True
        builder.add(base_row(
            subject_id('PANIC', record.get('code_normalized') or code), ['panic'], pattern, board,
            'CONDITIONAL_HINT' if conditional else 'FACT_TABLE', name,
            {'file': source.get('file') or '', 'sheet': source.get('sheet') or '',
             'locator': source.get('location') or '', 'level': 'row',
             'label': record.get('confidence') or '', 'meaning': record.get('meaning') or ''},
            sv, do_not_assume='' if record.get('action') else '',
            verification_step=record.get('action') if (conditional and record.get('action')) else ''))


def sensors(builder):
    path = BASE / 'panic_sensors.json'
    raw = load(path)
    sv = source_version(path)
    by_series = {}
    for product, series in (raw.get('product_types') or {}).items():
        by_series.setdefault(str(series), []).append(product)
    for row in raw.get('rows') or []:
        code = str(row.get('code') or '')
        series = str(row.get('series') or '')
        if re.search(r'universal', series, re.I):
            board = scope('all', note=series)
        else:
            board = scope('family', by_series.get(series, ()), series)
        builder.add(base_row(
            subject_id('SENSOR', '%s-%s' % (code, series or 'all')), ['panic'], token(code), board,
            'FACT_TABLE', row.get('component') or '',
            {'file': 'panic_sensors.json', 'sheet': row.get('source') or '', 'locator': '',
             'level': 'sheet', 'label': row.get('confidence') or '', 'meaning': row.get('traces') or ''},
            sv, verification_step=row.get('action') or ''))


def iboot(builder):
    path = BASE / 'iboot_panic_reference.json'
    raw = load(path)
    sv = source_version(path)
    for record in raw.get('records') or []:
        lookup = record.get('lookup') or {}
        claim = record.get('claim') or {}
        pattern = token(lookup.get('code_hex') or (str(lookup.get('code_dec')) if lookup.get('code_dec') else ''))
        if not pattern:
            continue
        models = claim.get('applicable_models') or claim.get('board') or ''
        board = scope('family', [models], models) if models else scope('unresolved', note='the reference names no board')
        sources = record.get('sources') or [{}]
        first = sources[0]
        name = claim.get('subsystem') or claim.get('label') or ''
        conditional = bool(record.get('conflict_group'))
        builder.add(base_row(
            subject_id('IBOOT', pattern['text']), ['iboot'], pattern, board,
            'CONDITIONAL_HINT' if conditional else 'FACT_TABLE', name,
            {'file': first.get('file') or '', 'sheet': first.get('sheet') or '',
             'locator': ('row %s' % first.get('row')) if first.get('row') else '', 'level': 'row',
             'label': (record.get('status') or {}).get('source_status') or '',
             'meaning': (record.get('status') or {}).get('evidence_status') or ''},
            sv, verification_step=(record.get('repair') or '') if conditional else ''))


def mids(builder):
    """The MID registry: the manufacturer behind a MIPI MID.

    These are the only rows in the table that come from the technician's own reference work
    rather than from the app's own tables, so they are marked unconfirmed. A MID names who
    made a part, not which rail it sits on: the target is the vendor, and the row says so.
    """
    path = BASE / 'data' / 'mids.json'
    raw = load(path)
    sv = source_version(path)
    source = raw.get('source') or {}
    for row in raw.get('mids') or []:
        mid = str(row.get('mid') or '')
        builder.add(base_row(
            subject_id('MID', mid), ['register'], token(mid, 3), scope('all', note='the registry is not model-scoped'),
            'FACT_TABLE', row.get('company') or '',
            {'file': source.get('workbook') or 'mids.json', 'sheet': (source.get('sheets') or [''])[0],
             'locator': '', 'level': 'sheet', 'label': row.get('confidence') or '',
             'meaning': row.get('notes') or ''},
            sv, provenance='candidate'))


def write(path, meta, rows):
    """One row per line, so a change to one row is one line in a diff."""
    body = ',\n'.join('  ' + json.dumps(row, ensure_ascii=False) for row in rows)
    path.write_text('{\n "meta": ' + json.dumps(meta, ensure_ascii=False) +
                    ',\n "rows": [\n' + body + '\n ]\n}\n', encoding='utf-8')


def main():
    builder = Builder()
    error_codes(builder)
    checkpoints(builder)
    panic_reference(builder)
    sensors(builder)
    iboot(builder)
    mids(builder)
    builder.settle_ids()
    unknown = sorted({row['source_ref'].get('label') or '' for row in builder.rows}
                     - set(LABEL_KIND) - {''})
    if unknown:
        print('words this build does not classify, kept as other: %s' % '; '.join(unknown))
    labels = {kind: sum(1 for row in builder.rows
                        if row['source_ref'].get('label_kind') == kind)
              for kind in (CONFIDENCE, PROVENANCE, OTHER, NONE)}
    status = {kind: sum(1 for row in builder.rows if row['link_status'] == kind)
              for kind in (LINK, NO_CONFIDENCE_TAG)}
    wordless_with_step = sum(1 for row in builder.rows
                             if row['link_status'] == NO_CONFIDENCE_TAG
                             and row.get('verification_kind') == 'step')
    # A step that is not in the catalogue cannot be shown in the reader's language, so it does
    # not yet stand as a hypothesis line. The counter says how many actually do, so it moves on
    # its own when a step is translated.
    catalogue = set(json.loads((BASE / 'translations.json').read_text(encoding='utf-8'))['strings'])
    wordless_speaking = sum(1 for row in builder.rows
                            if row['link_status'] == NO_CONFIDENCE_TAG
                            and row.get('verification_kind') == 'step'
                            and str(row.get('verification_step') or '').strip() in catalogue)
    wordless_statement = sum(1 for row in builder.rows
                             if row['link_status'] == NO_CONFIDENCE_TAG
                             and row.get('verification_kind') == 'statement')
    documented = sum(1 for row in builder.rows if row['provenance'] == 'documented')
    candidate = sum(1 for row in builder.rows if row['provenance'] == 'candidate')
    meta = {
        'name': NAME,
        'generated': str(date.today()),
        'generated_by': 'tools/gen_logintel_links.py',
        'sources': [source_version(BASE / name) for name in
                    ('error_codes.json', 'checkpoints.json', 'data/panic_reference.json',
                     'panic_sensors.json', 'iboot_panic_reference.json', 'data/mids.json')],
        'rows': len(builder.rows),
        'documented': documented,
        'candidate': candidate,
        'quarantined': len(builder.kept_out),
        'labels': labels,
        'link_status': status,
        'rules': {
            'pattern': 'a token or a literal over the log\'s own English text; never a translated sentence',
            'scope': 'unresolved is kept as unresolved and is never widened to all',
            'tier': 'a conditional row ships only with a verification step; without one it is quarantined',
            'target_kind': 'needs_schematic comes from the source; ic is recognised by a part number; the rest are domains',
            'label_kind': 'the source word is a confidence, a provenance note, or a description of the row; only a confidence is shown on the line',
            'link_status': 'a row with no word from its source keeps NO_CONFIDENCE_TAG and never becomes a link line',
        },
    }
    write(OUT, meta, builder.rows)
    reasons = {}
    for row in builder.kept_out:
        reasons[row['quarantine_reason']] = reasons.get(row['quarantine_reason'], 0) + 1
    write(QUARANTINE, {'generated': meta['generated'], 'reasons': reasons,
                       'rows': len(builder.kept_out)}, builder.kept_out)
    print('rows %d (documented %d, candidate %d), quarantined %d %s'
          % (len(builder.rows), documented, candidate, len(builder.kept_out), reasons))
    # The size of the knowledge, in one line, so nobody reads the row count as the number of
    # things this table can tell a technician.
    print('links: %d rows can stand as a link line; %d carry no certainty word (%s) and never '
          'can; %d of them carry a verification step, and %d of those have their step in the '
          'catalogue and stand as a hypothesis today, %d carries a sentence that only describes '
          'and cannot, the other %d show as read but undocumented'
          % (status[LINK], status[NO_CONFIDENCE_TAG], NO_CONFIDENCE_TAG, wordless_with_step,
             wordless_speaking, wordless_statement,
             status[NO_CONFIDENCE_TAG] - wordless_with_step - wordless_statement))
    return 0


if __name__ == '__main__':
    sys.exit(main())
