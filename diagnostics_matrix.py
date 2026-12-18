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

# The mode names this program observes, mapped to the matrix's own classes. A phone that is
# booted is the matrix's U mode: paired and unlocked is what the read itself proves, and the
# rows that need the screen unlocked fail on their own read rather than being assumed either way.
APP_MODES = {'booted': 'U'}
NOT_READ = ('', 'absent', 'noengine')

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
    if mode not in MODES:
        # Recovery, DFU and the rest are real modes, but not modes any row here is measured in.
        return 'cannot'
    if mode != declared:
        return 'cannot'
    if not measured:
        # The mode allows this row and nothing has read it yet. Saying "cannot in this mode" here
        # would be a false claim about the mode; the truth is that this run has no reading.
        return 'unread'
    # A row whose evidence is community-only or source-only is shown, with its caveat, never as
    # a settled number.
    return 'caveat' if 'V' not in str(row.get('evidence') or '') else 'measured'


def mode_class(app_mode):
    """The matrix's name for the mode this program is looking at, or '' when nothing was read.

    No engine and no phone are not modes: nothing was read, so no row may claim its mode was
    checked. Recovery, DFU and the rest are real modes but not ones any row here is measured in.
    """
    name = str(app_mode or '')
    if name in NOT_READ:
        return ''
    return APP_MODES.get(name, name)


def view(mode='', measured=(), readings=None, mode_label=''):
    """The screen model: cards, rows, and a count of what each card can say right now.

    `readings` maps (card, row) to a value that a real read produced. A row with a reading shows
    it and takes its state from the evidence behind it; a row without one keeps saying it is
    unread, in the mode's own words.
    """
    book = dict(readings or {})
    done = set(measured or ()) | set(book)
    out = []
    for card in cards():
        rows = []
        for row in card['rows']:
            key = (row['card'], row['n'])
            entry = book.get(key) or {}
            if entry:
                # A reading decides for itself: the matrix's evidence class decides green or amber,
                # and a caveat this module could not resolve keeps it amber.
                settled = 'V' in str(row.get('evidence') or '') and not entry.get('caveat')
                state = 'measured' if settled else 'caveat'
            else:
                state = state_for(row, mode, key in done)
            rows.append({**row, 'state': state, 'state_label': LABELS[state],
                         'value': entry.get('value') or {}, 'value_note': entry.get('note') or {}})
        counts = {}
        for row in rows:
            counts[row['state']] = counts.get(row['state'], 0) + 1
        out.append({'card': card['card'], 'card_ar': card.get('card_ar', ''), 'rows': rows,
                    'counts': counts})
    return {'mode': mode, 'mode_label': mode_label or mode, 'cards': out,
            'unverified': data().get('unverified') or [],
            'open_disagreement': data().get('open_disagreement') or '',
            'total': sum(len(card['rows']) for card in out)}
