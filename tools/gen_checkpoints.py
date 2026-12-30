#!/usr/bin/env python3
"""Build checkpoints.json from the checkpoints workbook.

The workbook is the author's working file, so it is passed on the command line:

    python3 tools/gen_checkpoints.py "/path/Apple_Checkpoints_PRO_Edition_v69_UPDATED.xlsx"
    python3 tools/gen_checkpoints.py "/path/Apple_Checkpoints_PRO_Edition_v69_UPDATED.xlsx" --catalog

What is kept
  Only rows the workbook itself marks "From Restore Log": checkpoint codes that
  someone actually saw in an idevicerestore, iTunes or 3uTools log. The rows it
  marks Standard (the boot-stage narrative nobody logs), Deep-Inferred, New 2026
  and Predicted are counted in meta.excluded and left out, so the tab can never
  present an inference as something a log said.

Also carried
  08-Collisions-Rules  the codes that mean two different things, so a checkpoint
                       is never confused with a baseband or panic code
  09-Bridge            which checkpoint tends to end in which restore error, so a
                       stop point can point at the matching Errors card

Two kinds of text, kept apart on purpose
  A row is either an identifier, an identifier with a gloss, or plain prose, and
  every entry carries the answer in `kind`:
    identifier        a log function name such as seal_system_volume. It is what
                      the technician compares against the log line in front of
                      him, so it is kept byte for byte and never translated.
    identifier+gloss  the same function name plus a short reading of it. The
                      function stays verbatim; the gloss is prose and is
                      translated.
    prose             the row has no function name, only a reading of the step.
                      The whole text is prose and is translated.
  `identifier` keeps the verbatim name, `gloss` the reading, and `function` is
  what a row shows as its title.

Text is written in the source language of the catalogue (Russian). Every prose
string comes from checkpoints_i18n.json, so checkpoints.json never carries a
sentence the interface cannot translate; test_localization.py checks that. A
string with no entry there fails the run instead of reaching the interface in
English.
"""
import argparse
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
I18N = BASE / 'checkpoints_i18n.json'
CATALOG = BASE / 'translations.json'
OUT = BASE / 'checkpoints.json'

ALL = '01-All-Checkpoints'
COLLISIONS = '08-Collisions-Rules'
BRIDGE = '09-Bridge-Checkpoints↔Errors'

KEEP = 'From Restore Log'


def classify(description):
    """Split a row into the log identifier and the English gloss.

    A technician compares the identifier against the log line in front of him, so
    it is kept verbatim in every language. Only the gloss is translated.
    """
    match = re.search(r'\b([a-z][a-z0-9]*(?:_[a-z0-9]+)+)\b', description)
    identifier = match.group(1) if match else ''
    if identifier and re.fullmatch(r'[A-Za-z0-9_ ]+', description) and ' ' in description \
            and not re.search(r'[a-z]{3,} [a-z]{3,}', description):
        return description, '', 'identifier'
    if identifier:
        gloss = description.replace(identifier, '', 1).strip(' \u2014-[]()')
        return identifier, gloss, 'identifier+gloss' if gloss else 'identifier'
    return '', description, 'prose'


def normalise(code):
    """0x68B, 0X068B and 068b are the same checkpoint; 0X132A-S is not 0x132A.

    The workbook writes a variant of a checkpoint as the code plus a suffix after a
    separator: 0X132A-D is the BasebandData sub-step and 0X132A-S the line the tool prints
    when the phone rejects that data. Stripping every non-hex character turned the first
    into 132AD, a code no log prints, and the second into 132A, where it was dropped as a
    duplicate. The suffix is part of the row's identity, so it is kept.
    """
    text = str(code).strip().upper().replace('0X', '')
    match = re.fullmatch(r'\s*([0-9A-F]{1,4})\s*[-_/ ]\s*([A-Z][A-Z0-9]{0,3})\s*', text)
    if match:
        return match.group(1).zfill(4) + '-' + match.group(2)
    text = re.sub(r'[^0-9A-F]', '', text)
    return text.zfill(4) if text else ''


SAMPLE = 'Status sample, not a checkpoint'


def is_status_sample(notes):
    """A row whose Notes column is a status reading is a sample, not a checkpoint.

    The workbook marks 54 rows From Restore Log with High confidence while their notes say
    "Status: Pass", "Status: Loop" and so on: a fabricated modem sample that runs from
    "Baseband Init Start" to "End of sample" and carries measurements such as "Throughput
    860 Mbps" and "Temp 42 °C". Two of them sit on 0x1001 and 0x2001, the codes
    08-Collisions-Rules says mean something else. They are kept and labelled, never deleted,
    so the sheet and the app still agree on what was there; logcheck refuses to read one as
    a checkpoint.
    """
    return str(notes or '').strip().lower().startswith('status:')


def clean(value):
    return '' if value is None else str(value).strip()


def load_i18n():
    """Every English prose string the workbook can produce, with its readings."""
    raw = json.loads(I18N.read_text(encoding='utf-8'))
    return {entry['en']: entry for entry in raw['strings']}


def load_ui():
    """The strings the log check view itself shows, keyed by their source text."""
    raw = json.loads(I18N.read_text(encoding='utf-8'))
    return {entry['ru']: entry for entry in raw.get('ui', [])}


def reading(table, text, where, missing):
    """The source-language text for one English string, or a recorded gap."""
    if not text:
        return ''
    entry = table.get(text)
    if entry is None:
        missing.append((where, text))
        return ''
    return entry['ru']


def build(path, table=None):
    import openpyxl

    table = load_i18n() if table is None else table
    missing = []
    book = openpyxl.load_workbook(path, data_only=True)
    sheet = book[ALL]
    kept, excluded, duplicates = {}, {}, []
    for row in sheet.iter_rows(min_row=2, values_only=True):
        if not row[0]:
            continue
        code, description, category, kind, namespace, _platform, models, notes, confidence = row[:9]
        kind = clean(kind)
        if kind != KEEP:
            excluded[kind] = excluded.get(kind, 0) + 1
            continue
        key = normalise(code)
        if key in kept:
            duplicates.append('0x' + key)
            continue
        description = clean(description)
        description = re.sub(r'^\[FROM_RESTORE_LOG\]\s*', '', description, flags=re.I)
        # the workbook writes these as function names; take the first token that
        # looks like one and leave prose rows without a function
        identifier, gloss, kind = classify(description)
        if kind == 'identifier':
            function, gloss_out, description_out = identifier, '', identifier
        elif kind == 'identifier+gloss':
            gloss_out = reading(table, gloss, '0x' + key, missing)
            function = identifier
            description_out = f'{identifier} \u2014 {gloss_out}'.strip() if gloss_out else identifier
        else:
            gloss_out = reading(table, description, '0x' + key, missing)
            function = gloss_out or description
            description_out = gloss_out or description
        entry = {
            'code': '0x' + key,
            'function': function,
            'identifier': identifier,
            'gloss': gloss_out,
            'kind': kind,
            'description': description_out,
            'category': reading(table, clean(category), '0x' + key, missing),
            'namespace': clean(namespace),
            'models': clean(models),
            'confidence': reading(table, clean(confidence), '0x' + key, missing),
        }
        if is_status_sample(notes):
            # Labelled for what it is: the workbook's own confidence moves to its own field
            # so the app can never show a status sample as a confirmed checkpoint.
            entry['kind'] = 'sample'
            entry['workbook_confidence'] = entry['confidence']
            entry['confidence'] = reading(table, SAMPLE, '0x' + key, missing)
        kept[key] = entry

    collisions = []
    for row in book[COLLISIONS].iter_rows(min_row=4, values_only=True):
        if not row[0] or not clean(row[0]).lower().startswith('0x'):
            continue
        collisions.append({'code': '0x' + normalise(row[0]),
                           'kernel': reading(table, clean(row[1]), 'collision', missing),
                           'baseband': reading(table, clean(row[2]), 'collision', missing),
                           'rule': clean(row[4])})

    bridge = []
    for row in book[BRIDGE].iter_rows(min_row=5, values_only=True):
        if not row[0] or not clean(row[0]).lower().startswith('0x'):
            continue
        bridge.append({'code': '0x' + normalise(row[0]),
                       'stage': clean(row[1]),
                       'errors': clean(row[2]),
                       'progress': reading(table, clean(row[3]), 'bridge', missing),
                       'domain': reading(table, clean(row[4]), 'bridge', missing),
                       'how': reading(table, clean(row[5]), 'bridge', missing),
                       'confidence': reading(table, clean(row[6]), 'bridge', missing)})

    cleanup = sorted(key for key, entry in kept.items()
                     if entry['identifier'].lower().startswith('cleanup_')
                     or 'cleanup' in entry['namespace'].lower())

    # The workbook stays the source; corrections.json says where it is wrong and why.
    applied = []
    if CORRECTIONS.is_file():
        applied = apply_corrections(kept, json.loads(CORRECTIONS.read_text(encoding='utf-8')))

    payload = {
        'meta': {
            'workbook': Path(path).name,
            'sheet': ALL,
            'kept': len(kept),
            'duplicate_codes': sorted(set(duplicates)),
            'excluded': excluded,
            'categories': sorted({entry['category'] for entry in kept.values()}),
            'kinds': {kind: sum(1 for entry in kept.values() if entry['kind'] == kind)
                      for kind in ('identifier', 'identifier+gloss', 'prose', 'sample')},
            'prose_strings': len({entry['gloss'] for entry in kept.values() if entry['gloss']}),
            'namespaces': sorted({entry['namespace'] for entry in kept.values()}),
            'cleanup': cleanup,
            'collision_codes': [item['code'] for item in collisions],
            'bridge_rows': len(bridge),
            'notes': [
                'Generated by tools/gen_checkpoints.py; do not edit by hand.',
                'Only rows the workbook marks From Restore Log are kept.',
                'Identifiers are the workbook\'s log function names and stay verbatim in every language.',
                'Prose is translated; every prose string is a key in translations.json.',
                'Cleanup checkpoints replay an earlier failure and are never a stop point.',
                'A row whose notes are a status reading is kept as a sample and is never read as a checkpoint.',
                'Rows the workbook gets wrong are corrected by data/checkpoints_corrections.json, which records why.',
            ],
            'corrections': applied,
            'kept': len(kept),
        },
        'checkpoints': kept,
        'collisions': collisions,
        'bridge': bridge,
    }
    return payload, missing


CORRECTIONS = Path(__file__).resolve().parent.parent / 'data' / 'checkpoints_corrections.json'


def _key(code):
    """The workbook key for a code: hex digits without 0x, upper case."""
    text = str(code or '').strip()
    return (text[2:] if text.lower().startswith('0x') else text).upper()


def apply_corrections(kept, corrections):
    """Patch or remove rows the workbook gets wrong, and keep the reason beside each one.

    The workbook stays the source: this only says where it is wrong and why, so the next
    regeneration cannot quietly bring the wrong label back.
    """
    applied = []
    for entry in corrections.get('corrections') or []:
        key = _key(entry.get('code'))
        action = entry.get('action')
        row = kept.get(key)
        if row is None:
            applied.append({'code': entry.get('code'), 'action': action, 'result': 'absent',
                            'why': entry.get('why', '')})
            continue
        if action == 'remove':
            del kept[key]
            applied.append({'code': entry.get('code'), 'action': action, 'result': 'removed',
                            'why': entry.get('why', '')})
            continue
        if action == 'patch':
            changed = {}
            for field, value in (entry.get('set') or {}).items():
                if row.get(field) != value:
                    changed[field] = {'from': row.get(field), 'to': value}
                    row[field] = value
            if changed:
                # The description is derived, so it is rebuilt from the corrected fields.
                if row.get('kind') == 'identifier+gloss':
                    row['description'] = f"{row['identifier']} — {row['gloss']}"
                else:
                    row['description'] = row.get('gloss') or row.get('identifier') or row.get('description', '')
            applied.append({'code': entry.get('code'), 'action': action,
                            'result': 'patched' if changed else 'unchanged',
                            'changed': changed, 'why': entry.get('why', '')})
            continue
        applied.append({'code': entry.get('code'), 'action': action, 'result': 'unknown action'})
    return applied


def merge_catalog(table, ui=None):
    """Put every checkpoint string into translations.json, the way the app reads text."""
    catalog = json.loads(CATALOG.read_text(encoding='utf-8'))
    strings = catalog['strings']
    added, kept_existing = 0, []
    pairs = [(en, entry['ru'], entry) for en, entry in table.items()]
    pairs += [(entry['en'], key, entry) for key, entry in (ui or {}).items()]
    for en, key, entry in pairs:
        values = {'en': en, 'zh': entry['zh'], 'ar': entry['ar']}
        current = strings.get(key)
        if current is None:
            strings[key] = values
            added += 1
        elif current != values:
            kept_existing.append(key)
    CATALOG.write_text(json.dumps(catalog, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    return added, kept_existing


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workbook', nargs='?')
    parser.add_argument('--catalog', action='store_true',
                        help='also merge every string into translations.json')
    parser.add_argument('--apply-corrections', action='store_true',
                        help='re-apply data/checkpoints_corrections.json to the existing output, '
                             'for a machine that does not have the workbook')
    args = parser.parse_args()
    if args.apply_corrections:
        payload = json.loads(OUT.read_text(encoding='utf-8'))
        corrections = json.loads(CORRECTIONS.read_text(encoding='utf-8'))
        applied = apply_corrections(payload['checkpoints'], corrections)
        payload['meta']['corrections'] = applied
        payload['meta']['kept'] = len(payload['checkpoints'])
        OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        for row in applied:
            print(f"{row['code']}: {row['action']} -> {row['result']}")
        print(f'{len(payload["checkpoints"])} checkpoints -> {OUT.name}')
        return 0
    if not args.workbook:
        parser.error('a workbook path is required unless --apply-corrections is used')
    table = load_i18n()
    payload, missing = build(args.workbook, table)
    if missing:
        print('missing translations in checkpoints_i18n.json:', file=sys.stderr)
        for where, text in missing[:20]:
            print(f'  {where}: {text}', file=sys.stderr)
        print(f'{len(missing)} strings have no reading; nothing was written', file=sys.stderr)
        return 2
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    meta = payload['meta']
    print(f"{meta['kept']} log-grounded checkpoints, {len(meta['cleanup'])} cleanup codes, "
          f"{len(meta['collision_codes'])} collisions, {meta['bridge_rows']} bridge rows -> {OUT.name}")
    print('kinds:', ', '.join(f'{k} {v}' for k, v in meta['kinds'].items()))
    print('excluded:', ', '.join(f'{k} {v}' for k, v in sorted(meta['excluded'].items())))
    if args.catalog:
        added, kept_existing = merge_catalog(table, load_ui())
        print(f'translations.json: {added} strings added, {len(kept_existing)} kept as they were')
        if kept_existing:
            print('kept existing readings for:', ', '.join(kept_existing[:5]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
