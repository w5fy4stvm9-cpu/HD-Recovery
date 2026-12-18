"""The phone model pick-list: the kit's supported-models list, read as data.

The list is the kit's own file. Nothing here invents a model, a board or a file name: the app reads
what the kit publishes and shows it. What the app adds is the rules that keep a wrong choice out:

  * a tier one row is selectable, because the kit has both boot images for it;
  * a tier two row is shown and cannot be selected, with the reason beside it, because the exploit
    firmware exists and nothing can be sent after it;
  * anything not in the list is absent. There is no nearest-match, no fuzzy search and no default:
    a wrong board here sends the wrong images to a phone.

Two sources, one shape. The kit publishes a JSON list; until that file exists the same rules apply
to the published document, whose tables carry the model, the boards, the model numbers and the
caveat but not the image file names. A row is selectable when its tier says full path and it names
a board; a source that does not carry file names says so instead of leaving a blank that reads like
"no file needed".
"""
import json
import re
from pathlib import Path

FILENAME = 'supported-models.json'
DOCUMENT = 'supported-models.md'

TIER_FULL = 1
TIER_PWN_ONLY = 2

BOARD = re.compile(r'`([A-Z0-9]+AP)`')
MODEL_NUMBER = re.compile(r'\b((?:iPhone|iPad|iPod)\d+,\d+)\b')
CAVEAT_NOTE = re.compile(r'^\*\*([A-Z]),\s*(.+?)\.\*\*\s*(.*)$')


def path(root):
    """Where the kit's data file lives inside the app's own data folder."""
    return Path(root) / FILENAME


def document_path(root):
    return Path(root) / DOCUMENT


def _text(value):
    return str(value or '').strip()


def _list(value):
    if isinstance(value, (list, tuple)):
        return [_text(item) for item in value if _text(item)]
    text = _text(value)
    return [text] if text else []


def _row(raw, index, carries_files=False):
    """One entry as the app needs it, with the pieces it is missing named rather than filled in."""
    if not isinstance(raw, dict):
        return None
    model = _text(raw.get('model'))
    if not model:
        return None
    boards = _list(raw.get('boards')) or _list(raw.get('board'))
    bootchain = []
    for entry in raw.get('bootchain') or []:
        if not isinstance(entry, dict):
            continue
        bootchain.append({'board': _text(entry.get('board')),
                          'soc': _text(entry.get('soc')),
                          'ibss': _text(entry.get('ibss')),
                          'diag': _text(entry.get('diag'))})
    if not bootchain and (_text(raw.get('ibss')) or _text(raw.get('diag'))):
        # The document-era shape: one file pair on the row itself.
        bootchain = [{'board': boards[0] if boards else '', 'soc': _text(raw.get('soc')),
                      'ibss': _text(raw.get('ibss')), 'diag': _text(raw.get('diag'))}]
    warnings = []
    for item in raw.get('warnings') or []:
        if isinstance(item, dict):
            warnings.append({'code': _text(item.get('code')),
                             'label': _text(item.get('label')),
                             'label_ar': _text(item.get('label_ar')),
                             'text': _text(item.get('text')),
                             'text_ar': _text(item.get('text_ar')),
                             'boards': _list(item.get('boards'))})
        elif _text(item):
            warnings.append({'code': '', 'label': '', 'label_ar': '', 'text': _text(item),
                             'text_ar': '', 'boards': []})
    if not warnings and _text(raw.get('warning')):
        # The document-era shape: one sentence, with its letter in warning_codes when it has one.
        codes = _list(raw.get('warning_codes'))
        warnings = [{'code': codes[0] if codes else '', 'label': '', 'label_ar': '',
                     'text': _text(raw.get('warning')), 'text_ar': '', 'boards': []}]
    cpid = raw.get('cpid')
    cpid_text = '' if cpid in (None, '') else str(cpid)
    try:
        cpid_hex = '0x%X' % int(cpid)
    except (TypeError, ValueError):
        cpid_hex = ''
    row = {
        'model': model,
        'boards': boards,
        'board': boards[0] if boards else '',
        'model_numbers': _list(raw.get('model_numbers')) or _list(raw.get('model_number')),
        'model_numbers_text': _text(raw.get('model_numbers_text')) or ', '.join(
            _list(raw.get('model_numbers')) or _list(raw.get('model_number'))),
        'chip': _text(raw.get('chip')),
        'cpid': cpid_text,
        'cpid_hex': cpid_hex,
        'bootchain': bootchain,
        'warnings': warnings,
        'warning_codes': _list(raw.get('warning_codes')) or [w['code'] for w in warnings if w['code']],
        'carries_files': bool(carries_files or bootchain),
        'bench_verified': bool(raw.get('bench_verified')),
        'id': _text(raw.get('id')),
    }
    try:
        row['tier'] = int(raw.get('tier') or 0)
    except (TypeError, ValueError):
        row['tier'] = 0
    row['key'] = '%s|%s' % (model, '/'.join(boards) if boards else '#%d' % index)
    # A row is only selectable when a board is named and every board it names has both images:
    # half a pair would send the exploit and then have nothing to send after it.
    gaps = [entry['board'] or '?' for entry in bootchain if not (entry['ibss'] and entry['diag'])]
    row['files_missing'] = gaps if row['carries_files'] else []
    if row['tier'] == TIER_FULL and not boards:
        row['selectable'] = False
        row['reason'] = 'no-board'
    elif row['tier'] == TIER_FULL and row['carries_files'] and gaps:
        row['selectable'] = False
        row['reason'] = 'files-missing'
    elif row['tier'] == TIER_FULL:
        row['selectable'] = True
        row['reason'] = 'files-not-in-list' if not row['carries_files'] else ''
    elif row['tier'] == TIER_PWN_ONLY:
        row['selectable'] = False
        row['reason'] = 'pwn-only'
    else:
        row['selectable'] = False
        row['reason'] = 'unknown-tier'
    return row


def _result(rows, source, carries_files, meta=None):
    out = []
    seen = set()
    for index, raw in enumerate(rows):
        row = _row(raw, index, carries_files=carries_files)
        if row is None:
            continue
        # Two rows that would answer to the same key cannot both be offered: the second is kept and
        # marked, so a duplicate in the source shows up instead of quietly winning.
        if row['key'] in seen:
            row['selectable'] = False
            row['reason'] = 'duplicate'
        seen.add(row['key'])
        out.append(row)
    result = {'ok': True, 'error': '', 'models': out, 'source': str(source),
              'tier_counts': {str(t): len([r for r in out if r['tier'] == t]) for t in (TIER_FULL, TIER_PWN_ONLY)},
              'boards': len({b for r in out for b in r['boards']}),
              'bench_verified': all(r['bench_verified'] for r in out) if out else False}
    for name, value in (meta or {}).items():
        result[name] = value
    return result


def load(file_path):
    """The JSON list the kit publishes."""
    file_path = Path(file_path)
    if not file_path.is_file():
        return {'ok': False, 'error': 'missing', 'models': [], 'source': str(file_path)}
    try:
        data = json.loads(file_path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {'ok': False, 'error': 'unreadable', 'models': [], 'source': str(file_path)}
    rows = data.get('models') if isinstance(data, dict) else data
    if not isinstance(rows, list):
        return {'ok': False, 'error': 'no-models', 'models': [], 'source': str(file_path)}
    meta = {}
    if isinstance(data, dict):
        for name in ('tiers_meta', 'tiers_detail', 'not_covered', 'not_covered_ar',
                     'counts', 'bench_verified', 'generated', 'document', 'schema_version'):
            if name in data:
                meta[name] = data[name]
        # The kit calls its tier descriptions `tiers`; the counts the app shows are its own.
        if isinstance(data.get('tiers'), list):
            meta['tiers_meta'] = data['tiers']
    return _result(rows, file_path, carries_files=True, meta=meta)


def _cells(line):
    return [cell.strip() for cell in line.strip().strip('|').split('|')]


def parse_document(text, source=''):
    """The published document's two tables, read as rows.

    Header names decide the columns, so a table whose columns move is still read correctly, and a
    table that is not there produces no rows rather than a guess.
    """
    lines = str(text or '').splitlines()
    # The caveat notes sit under the tables that point at them, so they are collected first and
    # resolved afterwards; a letter with no note stays a letter rather than becoming a blank.
    caveats = {}
    for line in lines:
        note = CAVEAT_NOTE.match(line.strip())
        if note:
            letter, title, body = note.group(1), note.group(2), note.group(3)
            caveats[letter] = (title + '. ' + body).strip()
    rows = []
    tier = 0
    header = None
    for line in lines:
        stripped = line.strip()
        if CAVEAT_NOTE.match(stripped):
            continue
        heading = re.match(r'^##\s+Tier\s+(\d)', stripped)
        if heading:
            tier = int(heading.group(1))
            header = None
            continue
        if stripped.startswith('## '):
            tier = 0
            header = None
            continue
        if tier not in (TIER_FULL, TIER_PWN_ONLY):
            continue
        if not stripped.startswith('|'):
            header = None if not stripped else header
            continue
        cells = _cells(stripped)
        if header is None:
            header = [cell.lower() for cell in cells]
            continue
        if all(set(cell) <= set('-: ') for cell in cells):
            continue
        row = {}
        for name, cell in zip(header, cells):
            if 'model numbers' in name:
                row['model_numbers_text'] = cell
            elif 'model' in name and 'number' not in name:
                row['model'] = cell
            elif 'board' in name:
                row['boards'] = BOARD.findall(cell)
                row['model_numbers'] = MODEL_NUMBER.findall(cell)
            elif 'chip' in name:
                row['chip'] = cell
                cpid = re.search(r'CPID\s*`([^`]+)`', cell)
                if cpid:
                    row['cpid'] = cpid.group(1)
            elif 'caveat' in name:
                row['warning'] = cell
        if not row.get('model'):
            continue
        row['tier'] = tier
        letter = (row.get('warning') or '').strip()
        if letter in caveats:
            row['warning'] = caveats[letter]
            row['warning_codes'] = [letter]
        rows.append(row)
    result = _result(rows, source or DOCUMENT, carries_files=False)
    result['caveats'] = caveats
    return result


def load_document(file_path):
    file_path = Path(file_path)
    if not file_path.is_file():
        return {'ok': False, 'error': 'missing', 'models': [], 'source': str(file_path)}
    try:
        text = file_path.read_text(encoding='utf-8')
    except OSError:
        return {'ok': False, 'error': 'unreadable', 'models': [], 'source': str(file_path)}
    result = parse_document(text, source=str(file_path))
    if not result['models']:
        result['ok'] = False
        result['error'] = 'no-models'
    return result


def load_any(root):
    """The JSON list when the kit has published it, else the document, else nothing at all."""
    data = load(path(root))
    if data.get('ok'):
        data['kind'] = 'data'
        return data
    document = load_document(document_path(root))
    if document.get('ok'):
        document['kind'] = 'document'
        return document
    return {'ok': False, 'error': 'missing', 'models': [], 'kind': 'none',
            'source': str(Path(root))}


def resolve(result, key):
    """The row a chosen key names, or None. Exact match only."""
    for row in (result or {}).get('models') or []:
        if row.get('key') == key:
            return row
    return None


def choose(result, key):
    """What the app may do with a choice: the row, or why it cannot be chosen."""
    row = resolve(result, key)
    if row is None:
        return {'ok': False, 'error': 'unknown-model'}
    if not row['selectable']:
        return {'ok': False, 'error': row['reason'] or 'not-selectable', 'model': row}
    return {'ok': True, 'model': row}
