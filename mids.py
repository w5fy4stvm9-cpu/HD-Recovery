"""Look up a MIPI RFFE MID, or a part name, in the master table the app carries.

What the screen shows comes from data/mids.json, which tools/gen_mids.py writes from the master
workbook: the company, the category, whether the part is RF, the register the MID is read from,
the notes, the source line and the confidence, and for a MID that has them the products with
their own register, PID and default USID.

Two rules, the same ones the rest of the app keeps:

- A field the master leaves empty is empty here. Nothing is filled in from the neighbouring row
  or from the model the part sits in.
- A MID that is not in the table says so, with the number echoed back. It is not an error and it
  is not a near match: the table has 165 rows and the MID he typed is not one of them.
"""
import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parent / 'data' / 'mids.json'

LABELS = {
    'head': 'Поиск MID',
    'mid': 'MID',
    'company': 'Компания',
    'category': 'Категория',
    'rf': 'RF',
    'width': 'Ширина MID',
    'register': 'Где читается MID',
    'notes': 'Заметки',
    'source': 'Источник',
    'confidence': 'Достоверность',
    'products': 'Изделия с этим MID',
    'product': 'Изделие',
    'usid': 'USID по умолчанию',
    'unknown-mid': 'Этого MID нет в нашей таблице: {mid}. В таблице {count} строк, и такой среди них нет.',
    'no-match': 'По запросу «{query}» ничего не нашлось ни по компании, ни по изделию, ни в заметках.',
    'too-short': 'Введите MID вида 0x010B или хотя бы три буквы названия.',
    'source-line': 'Источник таблицы: {workbook} · {generated} · sha256 {sha}',
}

_cache = {}


def canonical(value):
    """A MID written one way: 0x010B. The master itself is not consistent (0x010B and 0X030E
    both appear), and a row stored as 0X030E would not answer a query for 0x030E, so the table
    is normalised as it is read rather than at the one place that prints it."""
    parsed = parse_mid(value)
    return parsed or str(value or '').strip()


def data():
    """The table, read once. An unreadable file is an empty table, not a crash on a screen."""
    if 'value' not in _cache:
        try:
            table = json.loads(DATA.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            table = {'source': {}, 'mids': [], 'products': []}
        for row in table.get('mids') or []:
            # Some rows of the master do not carry a MID in that column at all: 26 of them hold
            # the literal text "0X030E(SAMSUNGELECTRONICS)-PRODUCTIDVARIESPERPMIC" and name a
            # phone model where the company goes. The code at the front is kept for matching and
            # the row is marked, so the screen can say what it is instead of printing a model as
            # a company.
            raw = str(row.get('mid') or '').strip()
            plain = parse_mid(raw)
            row['mid_raw'] = raw
            row['mid_plain'] = bool(plain)
            if plain:
                row['mid'] = plain
            else:
                head = re.match(r'^0[xX]([0-9a-fA-F]{1,4})', raw)
                row['mid'] = ('0x%04X' % int(head.group(1), 16)) if head else ''
        for product in table.get('products') or []:
            product['mid'] = canonical(product.get('mid'))
        _cache['value'] = table
    return _cache['value']


def parse_mid(query):
    """The MID a query names, as 0x010B, or '' when it is not a MID at all.

    The spellings the master itself uses all count: 0x010B, 0X010B, 010B, 01h 0Bh, and a bare
    decimal is not accepted because a decimal 267 and a hex 0x010B are different parts.
    """
    raw = str(query or '').strip()
    if not raw:
        return ''
    compact = re.sub(r'\s+', '', raw).lower()
    compact = compact.replace('h', '')
    if re.fullmatch(r'0x[0-9a-f]{1,4}', compact):
        return '0x%04X' % int(compact[2:], 16)
    if re.fullmatch(r'[0-9a-f]{4}', compact) and not re.fullmatch(r'\d{1,4}', compact):
        return '0x%04X' % int(compact, 16)
    return ''


def lookup(query, limit=20):
    """Rows for a MID or a name. Never a near match dressed up as the answer."""
    raw = str(query or '').strip()
    table = data()
    out = {'query': raw, 'typed': raw, 'kind': 'none', 'mid': None, 'products': [], 'matches': [],
           'source': table.get('source') or {}, 'count': len(table.get('mids') or [])}
    if not raw:
        return out
    mid = parse_mid(raw)
    if mid:
        rows = [r for r in table.get('mids') or [] if r.get('mid') == mid]
        plain = [r for r in rows if r.get('mid_plain')]
        notes = [r for r in rows if not r.get('mid_plain')]
        if not plain and notes:
            # The code is in the table, but only as board readings: each row names a device in
            # the company column. Shown as what it is, not as a registered MID.
            out['kind'] = 'board-reading'
            out['mid'] = {'mid': mid, 'typed': raw, 'raw': notes[0].get('mid_raw') or '', 'count': len(notes),
                          'devices': [r.get('company') or '' for r in notes if r.get('company')]}
            return out
        if not plain:
            # The answer repeats the code as he typed it (0x0FFF, 0FFF, 010B), because the echo
            # is about his input, and the canonical form is what the table would hold.
            out['kind'] = 'unknown-mid'
            out['mid'] = {'mid': mid, 'typed': raw}
            return out
        out['kind'] = 'mid'
        out['mid'] = plain[0]
        out['board_readings'] = len(notes)
        out['products'] = [p for p in table.get('products') or [] if p.get('mid') == mid]
        return out
    if len(raw) < 3:
        out['kind'] = 'too-short'
        return out
    if re.fullmatch(r'\d{3,5}', raw):
        # Digits only: a bare decimal is not read as hex (267 and 0x010B are different parts), and
        # a padded 0300 is ambiguous between the two. The card says so instead of picking one.
        out['kind'] = 'digits'
        return out
    needle = raw.lower()
    hits = []
    for row in table.get('mids') or []:
        # A row whose MID column holds board readings is not a part and its company column holds
        # a phone model, so a name search does not offer it: the code still finds it, and that
        # card says what the row is.
        if not row.get('mid_plain'):
            continue
        haystack = ' '.join(str(row.get(k) or '') for k in ('company', 'notes', 'category')).lower()
        if needle in haystack:
            hits.append(row)
    for product in table.get('products') or []:
        if needle in str(product.get('product') or '').lower():
            hits.append(product)
    out['kind'] = 'name' if hits else 'no-match'
    out['matches'] = hits[:limit]
    return out


def source_line():
    """The provenance sentence the screen prints under the table, as catalogue fields."""
    src = data().get('source') or {}
    return {'workbook': src.get('workbook') or '', 'generated': src.get('generated') or '',
            'sha': (src.get('sha256') or '')[:16]}
