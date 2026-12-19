"""Whether the phone on the bench is registered with the Egyptian regulator.

NTRA's «تليفوني» service answers a person: it has no API, and the sites that answer a
program are reselling somebody else's lookup. So this program does not ask. It does the
half of the job a technician can do himself, and the half nobody does today:

  * the two IMEIs the phone reports, read over the cable like every other row of the page;
  * the answer he got when he asked, with the date he got it, kept on this computer by
    serial number;
  * and the fault that costs a customer his signal. A board replacement brings a new
    modem, so it brings a new IMEI. When the number the phone reports is no longer the one
    in the record, the number the customer registered is not the number the phone carries,
    and the network cuts the phone off when the 90 days run out.

Two rules decide every row, the same two the details page keeps.

  * A row is never hidden. A field the phone does not publish keeps its row and says why.
  * A row never carries a status nobody typed. The status is the technician's answer, the
    card says he gave it and when, and no row here can say the program checked anything.
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

# Where the answer a technician typed is kept. One file, on this machine, keyed by the
# serial number: nothing is sent anywhere, and the card prints the path.
FILENAME = 'imei-registration.json'

# The service the button opens. It is opened in the browser, never queried: the program
# has no way to ask it and will not pretend it did.
URL = 'https://telephony.gov.eg/'

# Apple's own page on the 90 days, published 14 December 2026. The card cites it beside
# the warning instead of asking anyone to take this program's word for the rule.
APPLE_PAGE = 'https://support.apple.com/en-us/124645'

# The three answers a technician can give. «unchecked» is an answer too: it says he looked
# and has not decided, which is different from a record that carries no answer at all.
STATUSES = ('registered', 'unregistered', 'unchecked')

# The answers as catalogue keys. A status word is translated; a serial number is not.
STATUS_LABELS = {
    'registered': 'Зарегистрирован',
    'unregistered': 'Не зарегистрирован',
    'unchecked': 'Не проверялся',
}

# The reasons a row has no value, as catalogue keys. A closed set, because each one is
# about where a value lives, not about this phone.
REASONS = {
    'no_serial': 'Серийный номер не прочитан: запись вести не по чему.',
    'no_imei1': 'Телефон не сообщает IMEI 1 по кабелю.',
    'no_imei2': 'Телефон не сообщает IMEI 2 по кабелю.',
    'no_status': 'Статус не записан: ты его ещё не ставил, а программа его не запрашивает.',
    'old_status': 'Статус в записи относится к прежнему номеру, а не к тому, что сейчас в телефоне.',
}


def _row(key, label, value='', state='read', reason='', note='', fields=None,
         copy=True, translate=False):
    return {'key': key, 'label': label, 'value': str(value or '').strip(),
            'state': state, 'reason': reason, 'note': note, 'fields': dict(fields or {}),
            'copy': bool(copy), 'translate': bool(translate)}


def _refused(key, label, reason, note='', fields=None):
    return _row(key, label, '', 'refused', reason, note, fields, copy=False)


def _stamp(now=None):
    """The moment, in the machine's own time, as the file keeps it."""
    return (now or datetime.now(timezone.utc)).astimezone().isoformat(timespec='seconds')


def _shown(value):
    """A stored stamp as the page prints it: 2026-12-19 22:40, in the machine's own time."""
    text = str(value or '').strip()
    if not text:
        return ''
    try:
        return datetime.fromisoformat(text).astimezone().strftime('%Y-%m-%d %H:%M')
    except ValueError:
        return text


def load(path):
    """The stored records, or an empty store.

    A file that cannot be read is not a store with a status in it: an unreadable record
    would otherwise read as «registered» or as a first visit, and both would be a lie. The
    caller gets the empty store and the card says the number has no record here yet.
    """
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save(path, data):
    """Write the store whole, through a temporary file, so a failure cannot truncate it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True), encoding='utf-8')
    os.replace(tmp, path)


def observe(data, serial, imei1, imei2, model='', product='', now=None):
    """The record for this serial, brought up to date with what the phone reports now.

    The first sighting writes the baseline: these two IMEIs, this date. Later sightings
    compare against it. When the number moved, the change is recorded once and the
    baseline stays where it was until the technician acknowledges it, so a warning that
    has been read is not erased by the next read.
    """
    stamp = _stamp(now)
    serial = str(serial or '').strip()
    record = dict(data.get(serial) or {})
    if not record:
        record = {'imei1': str(imei1 or ''), 'imei2': str(imei2 or ''),
                  'first_seen': stamp, 'last_seen': stamp,
                  'status': '', 'status_at': '', 'change': None, 'history': []}
    else:
        before1, before2 = str(record.get('imei1') or ''), str(record.get('imei2') or '')
        moved = ((imei1 and before1 and imei1 != before1)
                 or (imei2 and before2 and imei2 != before2))
        if moved and not record.get('change'):
            record['change'] = {'at': stamp,
                                'from': {'imei1': before1, 'imei2': before2},
                                'to': {'imei1': str(imei1 or ''), 'imei2': str(imei2 or '')}}
        if not moved and not record.get('change'):
            record['imei1'] = str(imei1 or before1)
            record['imei2'] = str(imei2 or before2)
    record['last_seen'] = stamp
    if model:
        record['model'] = str(model)
    if product:
        record['product'] = str(product)
    data[serial] = record
    return record


def acknowledge(data, serial, imei1, imei2, now=None):
    """The technician says the new number is the phone's number now.

    The change moves into the history, the baseline becomes what the phone reports, and
    the status goes back to «not checked»: the answer in the record was about the old
    number, and keeping it beside the new one would be the same lie as inventing one.
    """
    stamp = _stamp(now)
    serial = str(serial or '').strip()
    record = dict(data.get(serial) or {})
    if not record or not record.get('change'):
        return record
    change = dict(record['change'])
    change['acknowledged'] = stamp
    record['history'] = list(record.get('history') or []) + [change]
    record['imei1'] = str(imei1 or record.get('imei1') or '')
    record['imei2'] = str(imei2 or record.get('imei2') or '')
    record['change'] = None
    record['last_seen'] = stamp
    record['status'] = ''
    record['status_at'] = ''
    data[serial] = record
    return record


def set_status(data, serial, status, now=None):
    """Store the answer the technician gave, with the moment he gave it.

    Refused while a change is waiting to be acknowledged: the number in the phone is not
    the number the record is about, so an answer typed now would be filed against the
    wrong one.
    """
    if status not in STATUSES:
        raise ValueError('unknown status: %r' % (status,))
    serial = str(serial or '').strip()
    record = dict(data.get(serial) or {})
    if not record or record.get('change'):
        return record
    record['status'] = status
    record['status_at'] = _stamp(now)
    data[serial] = record
    return record


def card(fields=None, model='', path=None, now=None, action=None):
    """The card: what the phone reports, what the record says, and what changed.

    `action` is what the technician pressed — one of `STATUSES` or «acknowledge» — and it
    is applied to the stored record before the card is built, so one call both changes
    the answer and returns the card that shows the result.
    """
    fields = dict(fields or {})
    serial = str(fields.get('serial') or '').strip()
    imei1 = str(fields.get('imei') or '').strip()
    imei2 = str(fields.get('imei2') or '').strip()
    store = Path(path) if path else None
    data = load(store) if store else {}
    record = {}
    first = False
    saved = True
    error = ''
    if store and serial:
        record = dict(data.get(serial) or {})
        first = not record
        try:
            if action == 'acknowledge':
                acknowledge(data, serial, imei1, imei2, now)
            elif action:
                observe(data, serial, imei1, imei2, model, fields.get('product', ''), now)
                set_status(data, serial, action, now)
            else:
                observe(data, serial, imei1, imei2, model, fields.get('product', ''), now)
            record = dict(data.get(serial) or {})
            save(store, data)
        except OSError as failure:  # noqa: BLE001 - the card says the record is not saved
            saved = False
            error = str(failure)[:200]
    change = record.get('change') or None
    status = str(record.get('status') or '')
    status_at = _shown(record.get('status_at'))

    rows = []
    rows.append(_row('serial', 'Серийный номер', serial,
                     'read' if serial else 'refused', '' if serial else 'no_serial'))
    rows.append(_row('imei1', 'IMEI 1', imei1, 'read' if imei1 else 'refused',
                     '' if imei1 else 'no_imei1'))
    rows.append(_row('imei2', 'IMEI 2', imei2, 'read' if imei2 else 'refused',
                     '' if imei2 else 'no_imei2'))
    # The date is a value in its own row rather than a number inside a sentence: a date
    # written into Arabic prose is reordered by the page's own direction, and a row shows it
    # the way every other date on this page is shown.
    if change:
        rows.append(_refused('status', 'Статус регистрации', 'old_status',
                             note='Ты поставил его до замены номера.' if status_at else ''))
    elif status:
        rows.append(_row('status', 'Статус регистрации', STATUS_LABELS[status],
                         note='Ты поставил этот статус сам. Программа его не проверяла.',
                         copy=False, translate=True))
    else:
        rows.append(_refused('status', 'Статус регистрации', 'no_status'))
    if status_at:
        rows.append(_row('status_at', 'Статус поставлен', status_at, copy=False))
    if record:
        rows.append(_row('first_seen', 'Первый раз этот серийный номер записан',
                         _shown(record.get('first_seen')), copy=False))
        rows.append(_row('last_seen', 'Последняя запись',
                         _shown(record.get('last_seen')), copy=False))
    if store:
        rows.append(_row('store', 'Где хранится запись', str(store)))

    # The two numbers, each on its own row with its own copy button, labelled rather than
    # joined by an arrow: in an Arabic paragraph an arrow between two numbers is read from
    # whichever end the reader starts at, and the pair can be read backwards.
    change_rows = []
    if change:
        for slot in ('1', '2'):
            before = str((change.get('from') or {}).get('imei' + slot) or '')
            after = str((change.get('to') or {}).get('imei' + slot) or '')
            if not before or not after or before == after:
                continue
            change_rows.append({'slot': 'IMEI ' + slot, 'rows': [
                _row('old_imei' + slot, 'Прежний номер', before),
                _row('new_imei' + slot, 'Новый номер', after)]})

    return {'rows': rows, 'reasons': dict(REASONS), 'status': status,
            'change_rows': change_rows,
            'status_at': status_at, 'change': change, 'first': bool(first and record),
            'serial': serial, 'model': model, 'url': URL, 'apple': APPLE_PAGE,
            'store': str(store or ''), 'saved': saved, 'error': error,
            'first_seen': str(record.get('first_seen') or ''),
            'last_seen': str(record.get('last_seen') or ''),
            'can_write': bool(serial and not change)}
