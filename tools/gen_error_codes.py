#!/usr/bin/env python3
"""Build error_codes.json from the technician workbook.

The workbook is the author's working file and is not in the repository, so it
is passed on the command line:

    python3 tools/gen_error_codes.py "/path/Update .xlsx"
    python3 tools/gen_error_codes.py "/path/Update .xlsx" --catalog

Sheets read
  01_Error_Codes_Master  one row per code: stage, candidate domain, source
                         confidence, technician action, context warning
  06_Conflict_Matrix     codes with competing candidates, one row each, with
                         the context that separates them
  02_Quick_Lookup        the shortlist; used only for codes the master lacks
  12_Cross_Project       iBoot panic numbers, kept out of restore advice
  error_codes_review.json  panic readings from the review of the iBoot files.
                         They are not in the workbook, so they are kept apart
                         and labelled with their own confidence line.

What is dropped, and why
  * destructive steps (DFU / erase / Fix Flash) are not carried over as
    instructions. The safe part of the same instruction is kept and the code
    is listed in meta.sanitized.
  * two rows for one code keep the row that names the code on its own; the
    other is listed in meta.duplicates.
  * cells that are not an error code (a progress percentage, a mode label,
    a note) are listed in meta.not_codes.
  * iBoot panic numbers become boundary entries: they are recognised and
    named, but they never get restore advice, because the workbook keeps
    restore errors, iBoot panics and sensor panics apart.

Text is written in the source language of the catalogue (Russian). Every
string comes from error_codes_i18n.json, so error_codes.json never carries a
string the interface cannot translate; test_localization.py checks that.
"""
import argparse
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
I18N = BASE / 'error_codes_i18n.json'
REVIEW = BASE / 'error_codes_review.json'
OUT = BASE / 'error_codes.json'
CATALOG = BASE / 'translations.json'

MASTER = '01_Error_Codes_Master'
CONFLICT = '06_Conflict_Matrix'
QUICK = '02_Quick_Lookup'
CROSS = '12_Cross_Project'

# Candidate domains, by what a technician does with them. A code whose
# candidates include hardware is blocking: retrying it blindly burns time and
# can cost a board. Everything else (environment, software, server, signing)
# is informational.
DOMAIN_CLASSES = {
    'hardware': [
        'nand', 'cpu', 'ram', 'baseband', 'eeprom', 'logic eeprom', 'power',
        'spi', 'battery', 'charging port', 'ear speaker flex', 'i2c',
        'i2c short', 'nfc', 'camera', 'touch id', 'touch id hardware',
        'wi-fi', 'wifi', 'usb controller (tristar/hydra)', 'tristar', 'hydra',
        'usb-ic encryption', 'ace', 'pop', 'cpu package', 'ram / cpu package',
        'display', 'sensor', 'sensor candidate', 'write path', 'storage path',
        'u2', 'bb', 'baseband cpu', 'nand write failure', 'smc',
    ],
    'environment': [
        'connection', 'connection-layer', 'usb', 'pc', 'computer', 'host',
        'port', 'driver', 'environment', 'tool', 'procedure',
        'dfu procedure', 'itunes', 'network', 'internet', 'cable',
        'anti-recovery', 'tool (anti-recovery)',
    ],
    'software': [
        'firmware', 'ipsw', 'software', 'passcode', 'storage full',
        'storage full (software)', 'filesystem', 'storage', 'security',
    ],
    'server': ['server', 'auth', 'authentication', 'certificate', 'apple id'],
    'signing': ['signing', 'shsh'],
}
CLASS_OF = {name: cls for cls, names in DOMAIN_CLASSES.items() for name in names}
# "Hardware" on its own names a layer, not a candidate: it is not counted as
# a hardware candidate when the workbook lists it beside environment/tool.
NEUTRAL = {'hardware', 'multi-domain (see conflict)', 'board', 'component'}

# The warning column sometimes states how strong the source is rather than what
# not to assume. Those lines are not a "do not assume" sentence: a code with
# competing candidates shows the first candidate's own line instead.
META_WARNINGS = {
    'source classification', 'broad source classification', 'broad classification',
    'source wording preserved', 'context required', 'multiple possible domains',
    'multiple domains', 'multiple possible causes', 'multiple causes possible',
    'multi-domain (see conflict)', 'not a hardware diagnosis', 'many possible causes',
}

# Destructive advice from the 3uTools workflow. Each entry maps the workbook
# sentence to the safe sentence that replaces it (English source phrase in
# error_codes_i18n.json -> Russian catalogue key).
SANITIZE = {
    'Enter passcode or use DFU erase path (data loss warning)': 'Enter the passcode',
    'Enter/restore via DFU as stated': 'Use stated restore path',
    'Fix Flash or free space first; DFU if needed (erases)': 'Free up space first',
    'ISO-002: change cable/port/PC; re-enter DFU': 'ISO-002 change cable/port/PC',
    'Reinstall drivers; ISO-002 cable/port/PC; DFU re-entry':
        'Reinstall the drivers, then ISO-002: cable, port, PC',
}
# One insight line in the workbook is a procedure step of the same kind.
SANITIZE_DETAIL = {'Restore the device in DFU mode': 'Use stated restore path'}

# What the workbook's own confidence label means, in words a technician can use.
MEANING = {
    'SOURCE': 'written in the reference, not confirmed by a measurement',
    'FIELD': 'observed on a device',
    'HIGH': 'high confidence in the source',
    'MEDIUM': 'medium confidence in the source',
    'MODERN': 'data from recent models',
    'COMMUNITY': 'reports from the repair community',
    'SOURCE + FIELD': 'both in the reference and on a device',
    'FIELD + SOURCE': 'observed on a device and written in the reference',
    'MODERN + SOURCE': 'recent model data plus the reference',
    'SOURCE + POWER': 'the reference plus power measurements',
    'FIELD CASE': 'one case seen in the files',
    'unverified': 'recognised but not verified',
}
NOT_APPLE = "A technician's workbook, not Apple documentation."
FROM_REVIEW = 'From the panic review, not the workbook.'
APP_READING = ("Blocking or informational is the app's own reading of this row, "
               'not a label from the workbook.')
PANIC_NUMBER = ('The workbook lists this number as an iBoot panic, not a restore code.')

# What a panic number says instead of restore advice. The English sentence is
# also the catalogue value, so it is written out rather than kept as a token.
BOUNDARY = ('This number is an iBoot panic code in the reference, not a restore '
            'error; use the Panic Analyzer')
DESTRUCTIVE = re.compile(r'\bDFU\b|\berase|\bFix Flash\b', re.I)

CODE_RE = re.compile(r'^-?\d{1,5}$')
# A slash inside brackets is part of the name ("USB Controller (Tristar/Hydra)").
SPLIT = re.compile(r'\s*/\s*(?![^()]*\))')


def load_i18n():
    raw = json.loads(I18N.read_text(encoding='utf-8'))
    table = {}
    for entry in raw['workbook']:
        table[entry['en']] = entry
    return raw, table


class Builder:
    def __init__(self, table):
        self.table = table
        self.missing = []
        self.duplicates = []
        self.not_codes = []
        self.sanitized = []

    def key(self, english, where):
        """Russian catalogue key for a workbook sentence."""
        entry = self.table.get(english)
        if entry is None:
            self.missing.append(f'{where}: {english}')
            return english
        return entry['ru']

    def note(self, english, code, where):
        """The workbook's own insight line, with destructive steps removed."""
        replacement = SANITIZE_DETAIL.get(english)
        if replacement:
            self.sanitized.append({'code': code, 'field': 'note',
                                   'dropped': 'DFU step', 'kept': replacement})
            english = replacement
        elif DESTRUCTIVE.search(english or ''):
            self.missing.append(f'{where}: unsanitized destructive note: {english}')
        return self.key(english, where) if english else None

    def action(self, english, code, where):
        """Technician action, with destructive steps removed."""
        replacement = SANITIZE.get(english)
        if replacement:
            self.sanitized.append({'code': code, 'field': 'action',
                                   'dropped': 'DFU / erase / Fix Flash step',
                                   'kept': replacement})
            english = replacement
        elif DESTRUCTIVE.search(english or ''):
            self.missing.append(f'{where}: unsanitized destructive action: {english}')
        return self.key(english, where)


def cells(sheet, first_row):
    for row in sheet.iter_rows(min_row=first_row, values_only=True):
        if row[0] in (None, ''):
            continue
        yield ['' if value is None else str(value).strip() for value in row]


def expand_codes(cell, where, builder):
    """Codes named by one cell: '2006 / 2008' is two codes, '40%/54%' none."""
    out = []
    for part in SPLIT.split(cell):
        part = part.strip()
        part = re.sub(r'\s*\([^)]*\)\s*$', '', part)
        if not part:
            continue
        if CODE_RE.match(part):
            out.append(part)
        else:
            builder.not_codes.append({'sheet': where, 'cell': cell, 'part': part})
    return out


def domain_tokens(cell):
    return [tok.strip() for tok in SPLIT.split(cell) if tok.strip()]


def domain_class(cell):
    found = [CLASS_OF.get(tok.lower()) for tok in domain_tokens(cell)]
    for wanted in ('hardware', 'server', 'signing', 'software', 'environment'):
        if wanted in found:
            return wanted
    return 'other'


def build(workbook_path):
    import openpyxl

    raw, table = load_i18n()
    builder = Builder(table)
    workbook = openpyxl.load_workbook(workbook_path, data_only=True)
    codes = {}
    order = []

    def new_code(code):
        codes[code] = {'code': code, 'stage': None, 'confidence': None,
                       'blocking': False, 'blocking_reason': None,
                       'domains': [], 'readings': [], 'broad': [], 'action': None, 'note': None,
                       'do_not_assume': None, 'boundary': None,
                       'sanitized': [], 'standalone': False, 'source_sheet': None,
                       'source': None, 'readings_source': None,
                       '_meta_warning': False}
        order.append(code)
        return codes[code]

    # --- master: the code rows -------------------------------------------
    for row in cells(workbook[MASTER], 5):
        cell, stage, domain, details, _layer, confidence, action, warning, _iso = row[:9]
        for code in expand_codes(cell, MASTER, builder):
            entry = codes.get(code)
            standalone = cell == code
            if entry is not None:
                if standalone and not entry['standalone']:
                    builder.duplicates.append({'code': code, 'kept': 'standalone row',
                                               'dropped': 'combined row'})
                else:
                    builder.duplicates.append({'code': code, 'kept': 'first row',
                                               'dropped': f'row {cell!r}'})
                    continue
            else:
                entry = new_code(code)
            entry['standalone'] = standalone
            entry['source_sheet'] = MASTER
            entry['stage'] = builder.key(stage, f'{MASTER} {code} stage') if stage else None
            entry['confidence'] = (builder.key(confidence, f'{MASTER} {code} confidence')
                                   if confidence else None)
            entry['source'] = {
                'file': Path(workbook_path).name,
                'sheet': MASTER,
                'label': entry['confidence'],
                'meaning': (builder.key(MEANING[confidence], f'{MASTER} {code} meaning')
                            if confidence in MEANING else None),
            }
            entry['broad'] = [(tok, builder.key(tok, f'{MASTER} {code} domain'))
                              for tok in domain_tokens(domain)
                              if tok.lower() not in NEUTRAL]
            entry['action'] = builder.action(action, code, f'{MASTER} {code} action') if action else None
            entry['note'] = builder.note(details, code, f'{MASTER} {code} details') if details else None
            entry['do_not_assume'] = (builder.key(warning, f'{MASTER} {code} warning')
                                      if warning else None)
            entry['_meta_warning'] = bool(warning) and warning.lower() in META_WARNINGS

    # --- conflict matrix: competing candidates ---------------------------
    for row in cells(workbook[CONFLICT], 5):
        cell, domain, context, _evidence, _iso, do_not, confidence, _source = row[:8]
        for code in expand_codes(cell, CONFLICT, builder):
            if code not in codes:
                builder.not_codes.append({'sheet': CONFLICT, 'cell': cell,
                                          'part': 'conflict row for a code the master does not list'})
                continue
            codes[code]['domains'].append({
                'name': builder.key(domain, f'{CONFLICT} {code} domain'),
                'context': builder.key(context, f'{CONFLICT} {code} context') if context else None,
                'evidence': None,
                'do_not': builder.key(do_not, f'{CONFLICT} {code} do-not') if do_not else None,
                'confidence': builder.key(confidence, f'{CONFLICT} {code} confidence') if confidence else None,
                'class': domain_class(domain),
                'source': CONFLICT,
            })

    # --- quick lookup: codes the master does not carry -------------------
    for row in cells(workbook[QUICK], 5):
        cell, first, _if_fails, priority, do_not = row[:5]
        for code in expand_codes(cell, QUICK, builder):
            if code in codes:
                continue
            entry = new_code(code)
            entry['source_sheet'] = QUICK
            entry['domains'] = [{
                'name': builder.key(tok, f'{QUICK} {code} priority'),
                'context': None, 'evidence': None, 'do_not': None,
                'confidence': None, 'class': domain_class(tok), 'source': QUICK,
            } for tok in domain_tokens(priority) if tok.lower() not in NEUTRAL]
            entry['source'] = {'file': Path(workbook_path).name, 'sheet': QUICK,
                               'label': None, 'meaning': None}
            entry['action'] = builder.action(first, code, f'{QUICK} {code} action') if first else None
            entry['do_not_assume'] = builder.key(do_not, f'{QUICK} {code} do-not') if do_not else None

    # --- codes with conflict rows use the conflict decomposition ---------
    def from_broad(entry, skip=()):
        found = []
        for raw, name in entry['broad']:
            if any(raw.lower() in covered for covered in skip):
                continue
            found.append({
                'name': name, 'context': None, 'evidence': None, 'do_not': None,
                'confidence': entry['confidence'], 'class': domain_class(raw),
                'source': entry['source_sheet'],
            })
        return found

    for code in order:
        entry = codes[code]
        if not entry['domains']:
            entry['domains'] = from_broad(entry)
        elif len(entry['domains']) < 2:
            # the workbook documents this code in two places; a single hint
            # would hide the other reading, so the master's parts come back
            covered = [domain['name'].lower() for domain in entry['domains']]
            entry['domains'] += from_broad(entry, covered)
        if entry['_meta_warning']:
            # the master only said how strong the source is; the candidates
            # carry the real "do not assume" lines, and a code with none of
            # them shows no line at all
            entry['do_not_assume'] = next(
                (d['do_not'] for d in entry['domains'] if d['do_not']), None)

    # --- iBoot panic numbers stay out of restore advice ------------------
    for row in cells(workbook[CROSS], 16):
        if len(row) < 2 or not CODE_RE.match(row[0]) or not row[1].lower().startswith('0x'):
            continue
        code = row[0]
        if code in codes:
            continue
        entry = new_code(code)
        entry['boundary'] = builder.key(BOUNDARY, f'{CROSS} {code}')
        entry['source'] = {'file': Path(workbook_path).name, 'sheet': CROSS,
                           'label': None,
                           'meaning': builder.key(PANIC_NUMBER, f'{CROSS} {code} meaning')}
        entry['source_sheet'] = CROSS

    # --- panic readings from the review of the iBoot files ---------------
    review = json.loads(REVIEW.read_text(encoding='utf-8')) if REVIEW.exists() else {'readings': {}, 'rejected': []}
    for code, readings in review.get('readings', {}).items():
        entry = codes.get(code)
        if entry is None or not entry['boundary']:
            builder.missing.append(f'review {code}: not a boundary entry')
            continue
        entry['readings'] = [{
            'name': builder.key(item['name'], f'review {code} name'),
            'context': builder.key(item['context'], f'review {code} context') if item.get('context') else None,
            'confidence': builder.key(item['confidence'], f'review {code} confidence') if item.get('confidence') else None,
        } for item in readings]
        entry['readings_source'] = {
            'file': REVIEW.name,
            'label': builder.key('FIELD CASE', f'review {code} label'),
            'meaning': builder.key(FROM_REVIEW, f'review {code} source'),
        }

    # --- blocking flag and sanitize bookkeeping --------------------------
    for code in order:
        entry = codes[code]
        entry.pop('_meta_warning', None)
        entry['sanitized'] = [s for s in builder.sanitized if s['code'] == code]
        hardware = [d['name'] for d in entry['domains'] if d['class'] == 'hardware']
        entry['blocking'] = bool(hardware)
        entry['not_apple'] = builder.key(NOT_APPLE, f'{code} not-apple')
        entry['app_reading'] = builder.key(APP_READING, f'{code} app-reading')
        entry['blocking_reason'] = hardware[0] if hardware else None
        entry['domains'] = entry['domains'][:8]

    if builder.missing:
        print('missing translations:', file=sys.stderr)
        for line in builder.missing:
            print('  ' + line, file=sys.stderr)
        raise SystemExit(1)

    payload = {
        'meta': {
            'workbook': Path(workbook_path).name,
            'sheets': [MASTER, CONFLICT, QUICK, CROSS],
            'codes': len(order),
            'blocking': sum(1 for c in order if codes[c]['blocking']),
            'with_conflict_candidates': sum(1 for c in order if len(codes[c]['domains']) > 1),
            'duplicates': builder.duplicates,
            'sanitized': builder.sanitized,
            'not_codes': builder.not_codes,
            'panic_review': {'source': review.get('source'),
                             'note': review.get('note'),
                             'rejected': review.get('rejected', []),
                             'readings': sum(len(v) for v in review.get('readings', {}).values())},
            'notes': [
                'Generated by tools/gen_error_codes.py; do not edit by hand.',
                'Text values are catalogue keys in the source language (ru).',
                'A code is blocking when a hardware candidate is listed; retrying '
                'it blindly burns time and can cost a board.',
                'Restore codes, iBoot panics and sensor panics are separate layers; '
                'boundary entries are named, never given restore advice.',
            ],
        },
        'codes': [codes[code] for code in order],
    }
    return payload


def merge_catalog():
    """Put every generated string into translations.json."""
    raw, table = load_i18n()
    catalog = json.loads(CATALOG.read_text(encoding='utf-8'))
    strings = catalog['strings']
    added = 0
    for entry in raw['workbook'] + raw['ui']:
        key = entry['ru']
        values = {code: entry[code] for code in ('en', 'zh', 'ar')}
        if strings.get(key) != values:
            strings[key] = values
            added += 1
    catalog['strings'] = strings
    CATALOG.write_text(json.dumps(catalog, ensure_ascii=False, indent=1) + '\n',
                       encoding='utf-8')
    return added


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workbook', help='path to the technician workbook (.xlsx)')
    parser.add_argument('--catalog', action='store_true',
                        help='also merge every string into translations.json')
    args = parser.parse_args()
    payload = build(args.workbook)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    meta = payload['meta']
    print(f"{meta['codes']} codes ({meta['blocking']} blocking), "
          f"{meta['with_conflict_candidates']} with competing candidates -> {OUT.name}")
    print(f"duplicates {len(meta['duplicates'])}, sanitized {len(meta['sanitized'])}, "
          f"not codes {len(meta['not_codes'])}")
    if args.catalog:
        print(f'catalogue entries written: {merge_catalog()}')


if __name__ == '__main__':
    main()
