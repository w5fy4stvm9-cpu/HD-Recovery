"""The approved capability matrix, and what each row can honestly say in the mode the phone is in.

The rows are the approved set (53 rows across eight cards). Nothing here measures anything: it
decides, for the mode the phone is actually in, whether a row can be shown as a number, shown with
a caveat, or said to be untestable with the reason the matrix gives. A row that the matrix marks as
not measurable from a PC is never dressed up as a reading.

Mode classes, from the matrix: U paired and unlocked, U* paired but the query needs the screen
unlocked, D Developer Mode plus developer tunnel, M Apple's on-device diagnostics mode, F factory
diags image, and `-` not measurable from a PC in any mode.
"""
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent / 'diagnostics_matrix.json'
MODES = {'U': 'U', 'U*': 'U*', 'D': 'D', 'M': 'M', 'F': 'F', '-': '-'}
LABELS = {
    'measured': 'Измерено',
    'caveat': 'Измерено, с оговоркой',
    'unread': 'Пока не прочитано',
    'cannot': 'В этом режиме не проверить',
    'not-measurable': 'С ПК не измерить ни в одном режиме',
    'unknown-mode': 'Режим не прочитан, поэтому строка не проверена',
}

_cache = {}


def data():
    if 'value' not in _cache:
        try:
            _cache['value'] = json.loads(DATA.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            _cache['value'] = {'rows': [], 'unverified': [], 'open_disagreement': ''}
    return _cache['value']


def cards():
    """The eight cards, in the matrix's own order, with their rows."""
    order, grouped = [], {}
    for row in data().get('rows') or []:
        if row['card'] not in grouped:
            order.append(row['card'])
            grouped[row['card']] = []
        grouped[row['card']].append(row)
    arabic = (data().get('cards_ar') or {})
    return [{'card': card, 'card_ar': arabic.get(card, ''), 'rows': grouped[card]} for card in order]


def state_for(row, mode='', measured=False):
    """What this row can say, given the mode the phone is in and whether a value was read.

    `measured` is passed in by the caller that actually read the value; this module never assumes
    a reading happened.
    """
    declared = str((row or {}).get('mode') or '-').strip()
    if declared in ('—', ''):
        declared = '-'
    if declared == '-':
        return 'not-measurable'
    if not mode:
        return 'unknown-mode'
    if mode != declared:
        return 'cannot'
    if not measured:
        # The mode allows this row and nothing has read it yet. Saying "cannot in this mode" here
        # would be a false claim about the mode; the truth is that this run has no reading.
        return 'unread'
    # A row whose evidence is community-only or source-only is shown, with its caveat, never as
    # a settled number.
    return 'caveat' if 'V' not in str(row.get('evidence') or '') else 'measured'


def view(mode='', measured=()):
    """The screen model: cards, rows, and a count of what each card can say right now."""
    done = set(measured or ())
    out = []
    for card in cards():
        rows = []
        for row in card['rows']:
            state = state_for(row, mode, (row['card'], row['n']) in done)
            rows.append({**row, 'state': state, 'state_label': LABELS[state]})
        counts = {}
        for row in rows:
            counts[row['state']] = counts.get(row['state'], 0) + 1
        out.append({'card': card['card'], 'card_ar': card.get('card_ar', ''), 'rows': rows,
                    'counts': counts})
    return {'mode': mode, 'cards': out, 'unverified': data().get('unverified') or [],
            'open_disagreement': data().get('open_disagreement') or '',
            'total': sum(len(card['rows']) for card in out)}
