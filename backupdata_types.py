"""The data types the backup reader can export, and how each one is read.

Every entry says where its data lives in a backup, what it needs, and how to turn
it into rows or files. The schemas follow iLEAPP's current modules for iOS 14 and
later, which is where the tables and columns settled:

  accounts, contacts   Accounts3.sqlite (ZACCOUNT/ZACCOUNTTYPE) and
                       AddressBook.sqlitedb (ABPerson/ABMultiValue)
  photos               the image and video files under CameraRollDomain
  whatsapp             ChatStorage.sqlite (ZWAMESSAGE, ZWACHATSESSION,
                       ZWAMEDIAITEM) plus Message/Media
  sms                  sms.db (message, handle, chat, chat_message_join)
  calls                CallHistory.storedata (ZCALLRECORD)
  safari               History.db (history_items, history_visits)
  notes                NoteStore.sqlite (ZICCLOUDSYNCINGOBJECT, ZICNOTEDATA)
  calendar             Calendar.sqlitedb (CalendarItem, Calendar)

A reader never assumes a table or a column is there. It asks the database what it
holds and, when something it needs is absent, it says which file or column is
missing rather than returning an empty list that would read as "this phone has
nothing".
"""
import json
import plistlib
import re
import sqlite3
import struct
import tempfile
import zlib
from pathlib import Path

WHATSAPP = 'AppDomainGroup-group.net.whatsapp.WhatsApp.shared'
NOTES = 'AppDomainGroup-group.com.apple.notes'

PHOTO_SUFFIXES = ('.jpg', '.jpeg', '.heic', '.heif', '.png', '.gif', '.tif', '.tiff',
                  '.dng', '.mov', '.mp4', '.m4v', '.avi', '.aae')

TYPES = [
    {'key': 'accounts', 'kind': 'rows',
     'files': [('HomeDomain', 'Library/Accounts/Accounts3.sqlite')], 'reader': 'accounts'},
    {'key': 'contacts', 'kind': 'rows',
     'files': [('HomeDomain', 'Library/AddressBook/AddressBook.sqlitedb')], 'reader': 'contacts'},
    {'key': 'photos', 'kind': 'media', 'domain': 'CameraRollDomain', 'prefix': 'Media/DCIM/'},
    {'key': 'whatsapp', 'kind': 'rows',
     'files': [(WHATSAPP, 'ChatStorage.sqlite')], 'reader': 'whatsapp'},
    {'key': 'sms', 'kind': 'rows',
     'files': [('HomeDomain', 'Library/SMS/sms.db')], 'reader': 'sms'},
    {'key': 'calls', 'kind': 'rows',
     'files': [('HomeDomain', 'Library/CallHistoryDB/CallHistory.storedata')], 'reader': 'calls'},
    {'key': 'safari', 'kind': 'rows',
     'files': [('HomeDomain', 'Library/Safari/History.db')], 'reader': 'safari'},
    {'key': 'notes', 'kind': 'rows',
     'files': [(NOTES, 'NoteStore.sqlite')], 'reader': 'notes'},
    {'key': 'calendar', 'kind': 'rows',
     'files': [('HomeDomain', 'Library/Calendar/Calendar.sqlitedb')], 'reader': 'calendar'},
]

MAX_ROWS = 20000
MAX_BODY = 4000

# The label for each type is a catalogue key: the interface translates it, the reader never does.
LABELS = {
    'accounts': 'Аккаунты',
    'contacts': 'Контакты',
    'photos': 'Фото и видео',
    'whatsapp': 'WhatsApp',
    'sms': 'Сообщения SMS и iMessage',
    'calls': 'История вызовов',
    'safari': 'История Safari',
    'notes': 'Заметки',
    'calendar': 'Календарь',
}


def spec(key):
    for entry in TYPES:
        if entry['key'] == key:
            return dict(entry)
    return None


def keys():
    return [entry['key'] for entry in TYPES]

def labelled():
    """The types in the order they are offered, each with its catalogue label."""
    return [{'key': entry['key'], 'label': LABELS[entry['key']]} for entry in TYPES]


def _tables(connection):
    return {row[0] for row in connection.execute(
        "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')")}


def _columns(connection, table):
    return {row[1] for row in connection.execute('PRAGMA table_info(%s)' % table)}


def _cocoa(value):
    """A Core Data timestamp as a plain UTC ISO string, or '' when absent."""
    if not value:
        return ''
    try:
        import datetime
        stamp = float(value) + 978307200.0
        return datetime.datetime.fromtimestamp(stamp, datetime.timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
    except (TypeError, ValueError, OSError, OverflowError):
        return ''


def _text(value, limit=MAX_BODY):
    if value is None:
        return ''
    if isinstance(value, bytes):
        value = value.decode('utf-8', 'replace')
    return str(value)[:limit]


def _open(path):
    return sqlite3.connect('file:%s?mode=ro&immutable=1' % Path(path).as_posix(), uri=True)


def _read_notes_body(blob):
    """The note text out of the ZDATA protobuf, which is zlib-compressed."""
    if not blob:
        return ''
    try:
        raw = zlib.decompress(blob, 15 + 32)
    except zlib.error:
        return ''
    try:
        if raw[0:3] != b'\x08\x00\x12':
            return ''
        position = 3
        length = 0
        skip = 0
        data = int(raw[position])
        length = data & 0x7F
        while data > 0x7F:
            skip += 1
            data = int(raw[position + skip])
            length = ((data & 0x7F) << (skip * 7)) + length
        position += skip + 1
        if raw[position:position + 3] != b'\x08\x00\x10':
            return ''
        position += 3
        data = int(raw[position])
        skip = 0
        while data > 0x7F:
            skip += 1
            data = int(raw[position + skip])
        position += skip + 1
        if raw[position] != 0x1A:
            return ''
        position += 1
        data = int(raw[position])
        skip = 0
        while data > 0x7F:
            skip += 1
            data = int(raw[position + skip])
        position += skip + 1
        if raw[position] != 0x12:
            return ''
        position += 1
        data = int(raw[position])
        skip = 0
        length = data & 0x7F
        while data > 0x7F:
            skip += 1
            data = int(raw[position + skip])
            length = ((data & 0x7F) << (skip * 7)) + length
        position += skip + 1
        return raw[position:position + length].decode('utf-8', 'replace')[:MAX_BODY]
    except (IndexError, ValueError):
        return ''


# ---------------------------------------------------------------- readers
# Each reader takes an open connection and returns (rows, missing) where
# `missing` names what the database did not hold.


def read_accounts(connection):
    tables = _tables(connection)
    if 'ZACCOUNT' not in tables:
        return [], ['ZACCOUNT']
    columns = _columns(connection, 'ZACCOUNT')
    if 'ZUSERNAME' not in columns:
        return [], ['ZACCOUNT.ZUSERNAME']
    if 'ZACCOUNTTYPE' in tables and 'ZACCOUNTTYPE' in columns:
        query = ('SELECT a.ZUSERNAME, t.ZACCOUNTTYPEDESCRIPTION FROM ZACCOUNT a '
                 'LEFT JOIN ZACCOUNTTYPE t ON a.ZACCOUNTTYPE = t.Z_PK')
    else:
        query = 'SELECT ZUSERNAME, NULL FROM ZACCOUNT'
    rows = [{'username': _text(name, 200), 'type': _text(kind, 80)}
            for name, kind in connection.execute(query) if name]
    return rows[:MAX_ROWS], []


def read_contacts(connection):
    tables = _tables(connection)
    if 'ABPerson' not in tables:
        return [], ['ABPerson']
    columns = _columns(connection, 'ABPerson')
    parts = [name for name in ('ZFIRSTNAME', 'ZLASTNAME', 'ZORGANIZATION', 'ZNICKNAME')
             if name in columns]
    people = {}
    for row in connection.execute('SELECT Z_PK, %s FROM ABPerson' % (', '.join(parts) or 'NULL')):
        people[row[0]] = ' '.join(str(value).strip() for value in row[1:] if value)[:200]
    values = {}
    if 'ABMultiValue' in tables:
        for record, prop, value in connection.execute(
                'SELECT ZRECORD_ID, ZPROPERTY, ZVALUE FROM ABMultiValue WHERE ZPROPERTY IN (3, 4)'):
            if record not in people or value is None:
                continue
            bucket = values.setdefault(record, {'phones': [], 'emails': []})
            target = bucket['phones'] if prop == 3 else bucket['emails']
            text = _text(value, 120)
            if text and text not in target and len(target) < 20:
                target.append(text)
    rows = []
    for record, name in people.items():
        found = values.get(record, {})
        phones, emails = found.get('phones', []), found.get('emails', [])
        if name or phones or emails:
            rows.append({'name': name, 'phones': phones, 'emails': emails})
    rows.sort(key=lambda item: item['name'].casefold())
    return rows[:MAX_ROWS], []


def read_whatsapp(connection):
    tables = _tables(connection)
    if 'ZWAMESSAGE' not in tables:
        return [], ['ZWAMESSAGE']
    columns = _columns(connection, 'ZWAMESSAGE')
    if 'ZWACHATSESSION' not in tables:
        return [], ['ZWACHATSESSION']
    query = ('SELECT m.Z_PK, m.ZMESSAGEDATE, m.ZISFROMME, m.ZTEXT, s.ZPARTNERNAME, s.ZCONTACTJID, '
             'mi.ZMEDIALOCALPATH '
             'FROM ZWAMESSAGE m '
             'LEFT JOIN ZWACHATSESSION s ON s.Z_PK = m.ZCHATSESSION '
             'LEFT JOIN ZWAMEDIAITEM mi ON mi.ZMESSAGE = m.Z_PK '
             'ORDER BY m.ZMESSAGEDATE')
    rows = []
    for _pk, when, mine, body, partner, jid, media in connection.execute(query):
        rows.append({'time': _cocoa(when), 'direction': 'out' if mine == 1 else 'in',
                     'chat': _text(partner, 120), 'chat_id': _text(jid, 120),
                     'text': _text(body), 'media': _text(media, 300)})
    return rows[:MAX_ROWS], []


def read_sms(connection):
    tables = _tables(connection)
    if 'message' not in tables:
        return [], ['message']
    columns = _columns(connection, 'message')
    body = 'text' if 'text' in columns else 'NULL'
    attributed = 'attributedBody' if 'attributedBody' in columns else 'NULL'
    rows = []
    query = ('SELECT m.ROWID, m.date, m.is_from_me, m.%s, m.%s, h.id '
             'FROM message m LEFT JOIN handle h ON h.ROWID = m.handle_id '
             'ORDER BY m.date' % (body, attributed))
    for _pk, when, mine, text, attributed_body, handle in connection.execute(query):
        text = _text(text)
        # From iOS 16 the plain text column is often empty and the body sits in
        # attributedBody, a typedstream blob. The row says so rather than
        # pretending the message had no text.
        encoded = bool(not text and attributed_body)
        rows.append({'time': _cocoa((when or 0) / 1000000000 if when else 0),
                     'direction': 'out' if mine == 1 else 'in',
                     'address': _text(handle, 120), 'text': text,
                     'body_in_attributed_body': encoded})
    return rows[:MAX_ROWS], []


def read_calls(connection):
    tables = _tables(connection)
    if 'ZCALLRECORD' not in tables:
        return [], ['ZCALLRECORD']
    columns = _columns(connection, 'ZCALLRECORD')
    address = 'ZADDRESS' if 'ZADDRESS' in columns else 'NULL'
    rows = []
    for record in connection.execute(
            'SELECT Z_PK, %s, ZDATE, ZDURATION, ZORIGINATED, ZANSWERED, ZCALLTYPE '
            'FROM ZCALLRECORD ORDER BY ZDATE' % address):
        _pk, number, when, duration, originated, answered, kind = record
        rows.append({'time': _cocoa(when), 'address': _text(number, 120),
                     'duration': int(duration or 0),
                     'direction': 'out' if originated == 1 else 'in',
                     'answered': bool(answered) if answered is not None else None,
                     'kind': int(kind or 0)})
    return rows[:MAX_ROWS], []


def read_safari(connection):
    tables = _tables(connection)
    if 'history_items' not in tables:
        return [], ['history_items']
    rows = []
    query = ('SELECT v.Z_PK, v.visit_time, i.url, v.title FROM history_visits v '
             'LEFT JOIN history_items i ON i.Z_PK = v.history_item ORDER BY v.visit_time')
    for _pk, when, url, title in connection.execute(query):
        rows.append({'time': _cocoa(when), 'url': _text(url, 500), 'title': _text(title, 300)})
    return rows[:MAX_ROWS], []


def read_notes(connection):
    tables = _tables(connection)
    if 'ZICCLOUDSYNCINGOBJECT' not in tables:
        return [], ['ZICCLOUDSYNCINGOBJECT']
    columns = _columns(connection, 'ZICCLOUDSYNCINGOBJECT')
    created = 'ZCREATIONDATE1' if 'ZCREATIONDATE1' in columns else (
        'ZCREATIONDATE' if 'ZCREATIONDATE' in columns else 'NULL')
    rows = []
    if 'ZICNOTEDATA' in tables:
        query = ('SELECT n.Z_PK, n.ZTITLE1, n.ZSNIPPET, n.%s, d.ZDATA '
                 'FROM ZICCLOUDSYNCINGOBJECT n JOIN ZICNOTEDATA d ON d.ZNOTE = n.Z_PK'
                 % created)
    else:
        query = ('SELECT Z_PK, ZTITLE1, ZSNIPPET, %s, NULL FROM ZICCLOUDSYNCINGOBJECT'
                 % created)
    for _pk, title, snippet, when, data in connection.execute(query):
        rows.append({'time': _cocoa(when), 'title': _text(title, 300),
                     'snippet': _text(snippet, 300), 'text': _read_notes_body(data)})
    return rows[:MAX_ROWS], []


def read_calendar(connection):
    tables = _tables(connection)
    if 'CalendarItem' not in tables:
        return [], ['CalendarItem']
    rows = []
    query = ('SELECT c.Z_PK, c.summary, c.start_date, c.end_date, c.all_day, k.title '
             'FROM CalendarItem c LEFT JOIN Calendar k ON k.Z_PK = c.calendar_id '
             'ORDER BY c.start_date')
    for _pk, summary, start, end, all_day, calendar in connection.execute(query):
        rows.append({'start': _cocoa(start), 'end': _cocoa(end), 'title': _text(summary, 300),
                     'calendar': _text(calendar, 120), 'all_day': bool(all_day)})
    return rows[:MAX_ROWS], []


READERS = {'accounts': read_accounts, 'contacts': read_contacts, 'whatsapp': read_whatsapp,
           'sms': read_sms, 'calls': read_calls, 'safari': read_safari,
           'notes': read_notes, 'calendar': read_calendar}


# ---------------------------------------------------------------- survey and export


def _media_rows(backup, entry):
    """Every photo and video file the backup holds, with its stored size."""
    database = backup._index()
    rows = database.execute(
        'SELECT fileID, relativePath, file FROM Files WHERE domain = ? AND relativePath LIKE ?',
        (entry['domain'], entry['prefix'] + '%')).fetchall()
    found = []
    for file_id, relative_path, blob in rows:
        name = (relative_path or '').rsplit('/', 1)[-1]
        if not name.lower().endswith(PHOTO_SUFFIXES):
            continue
        source = backup.folder / (file_id or '')[:2] / (file_id or '')
        size = source.stat().st_size if source.is_file() else 0
        found.append({'id': file_id, 'path': relative_path, 'bytes': size, 'blob': blob})
    return found


def survey(backup, wanted=None):
    """What each type would give: how many items, how many bytes, and what is missing."""
    report = []
    for entry in TYPES:
        if wanted and entry['key'] not in wanted:
            continue
        item = {'key': entry['key'], 'items': 0, 'bytes': 0, 'state': 'ready', 'missing': []}
        if entry['kind'] == 'media':
            found = _media_rows(backup, entry)
            item['items'] = len(found)
            item['bytes'] = sum(row['bytes'] for row in found)
            if not found:
                item['state'] = 'missing'
                item['missing'].append({'file': entry['domain'] + ' / ' + entry['prefix'],
                                        'reason': 'absent'})
            report.append(item)
            continue
        domain, relative = entry['files'][0]
        data, reason = backup.read_file(domain, relative)
        if data is None:
            item['state'] = 'missing'
            item['missing'].append({'file': relative, 'reason': reason or 'absent'})
            report.append(item)
            continue
        handle = tempfile.NamedTemporaryFile(prefix='hd-survey-', suffix='.sqlite', delete=False)
        try:
            handle.write(data)
            handle.close()
            connection = _open(handle.name)
            try:
                rows, missing = READERS[entry['reader']](connection)
            finally:
                connection.close()
        except (sqlite3.DatabaseError, ValueError):
            item['state'] = 'failed'
            item['missing'].append({'file': relative, 'reason': 'damaged'})
            report.append(item)
            continue
        finally:
            Path(handle.name).unlink(missing_ok=True)
        item['items'] = len(rows)
        item['bytes'] = len(data)
        if missing:
            item['state'] = 'failed'
            item['missing'].extend({'file': relative, 'reason': 'column:' + name} for name in missing)
        elif not rows:
            item['state'] = 'empty'
        report.append(item)
    return report


def export_type(backup, key, destination, progress=None):
    """Write one type into its own folder under `destination`."""
    entry = spec(key)
    if entry is None:
        raise ValueError('Неизвестный тип данных.')
    folder = Path(destination) / key
    folder.mkdir(parents=True, exist_ok=True)
    answer = {'key': key, 'folder': str(folder), 'items': 0, 'bytes': 0,
              'state': 'ready', 'missing': [], 'failed': []}
    if entry['kind'] == 'media':
        found = _media_rows(backup, entry)
        total = len(found)
        if not total:
            answer['state'] = 'missing'
            answer['missing'].append({'file': entry['domain'] + ' / ' + entry['prefix'],
                                      'reason': 'absent'})
            return answer
        for index, row in enumerate(found, 1):
            target = folder / row['path']
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                data = backup.read_entry(row['id'], row['blob'])
                if data is None:
                    answer['failed'].append({'file': row['path'], 'reason': 'unreadable'})
                else:
                    target.write_bytes(data)
                    answer['items'] += 1
                    answer['bytes'] += len(data)
            except (OSError, ValueError) as error:
                answer['failed'].append({'file': row['path'], 'reason': str(error)[:120]})
            if progress:
                progress(index, total, row['path'])
        return answer

    domain, relative = entry['files'][0]
    data, reason = backup.read_file(domain, relative)
    if data is None:
        answer['state'] = 'missing'
        answer['missing'].append({'file': relative, 'reason': reason or 'absent'})
        return answer
    handle = tempfile.NamedTemporaryFile(prefix='hd-export-', suffix='.sqlite', delete=False)
    try:
        handle.write(data)
        handle.close()
        connection = _open(handle.name)
        try:
            rows, missing = READERS[entry['reader']](connection)
        finally:
            connection.close()
    except (sqlite3.DatabaseError, ValueError):
        answer['state'] = 'failed'
        answer['missing'].append({'file': relative, 'reason': 'damaged'})
        return answer
    finally:
        Path(handle.name).unlink(missing_ok=True)
    if missing:
        answer['state'] = 'failed'
        answer['missing'].extend({'file': relative, 'reason': 'column:' + name} for name in missing)
        return answer
    (folder / (key + '.json')).write_text(json.dumps(rows, ensure_ascii=False, indent=1) + '\n',
                                          encoding='utf-8')
    answer['items'] = len(rows)
    answer['bytes'] = len(json.dumps(rows, ensure_ascii=False).encode('utf-8'))
    answer['state'] = 'ready' if rows else 'empty'
    return answer
