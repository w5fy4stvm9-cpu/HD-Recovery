"""A local record of every phone this program has read, so a returning phone is compared with itself.

The record is one JSON file in the app's own data folder. Nothing is uploaded, nothing is sent
to a server and no telemetry is written: the file is the whole feature, and deleting the file is
the whole of forgetting.

What is stored, and what is not
  * Only fields this program reads today, taken from the same answer the details page is built
    from (`extensions.device_details`). No field is invented to fill a row, and a field the
    phone did not answer is never stored as an empty value that would later read as a change.
  * Per field: the value, when it was read, and which read produced it (`ideviceinfo` for a
    value the phone printed, `таблица приложения` for the one name derived from the model
    identifier by the app's own table). The derived one is marked because it is the app's
    reading of a reading, not the phone's word.
  * Per device: the serial it is keyed by, first seen, last seen, how many reads, the last time
    a read agreed with the record, and the last twenty change events.

What the comparison says, and what it refuses to say
  It names the fields that differ, the old value with the date it was read, the new value, and
  the causes a difference can have. It never prints a verdict and never a score: a phone whose
  model number changed is not called refurbished here, because a changed field has more than
  one cause and this program cannot tell them apart. Where a difference has several causes they
  are listed, not chosen.

Two states that are not faults
  A serial with no record is a first read, and the answer says so in one line. A field that a
  later read did not produce is reported as not read this time, with the value from before left
  where it was: a phone read with no SIM has no ICCID today and that is not a change.

Only a booted read is recorded. Recovery and DFU answer with a different, much smaller set of
fields, and mixing the two would make every mode change look like a phone that changed.
"""
import json
import os
import threading
import time
from pathlib import Path

import core as c
import devicenames
import devicetable
from i18n import t

FILENAME = 'devices.json'
FORMAT = 1
HISTORY = 20
VALUE_MAX = 200

LOCK = threading.RLock()

# (field, label, group). The labels are the details page's own words, so a technician comparing
# the two pages reads the same name for the same thing.
#   board     set when the phone was made: the board, the chip, the serial, the model number
#   capacity  the size of the storage the phone reports
#   radio     the cellular and wireless identifiers
#   software  the version of iOS, which changes on an update by design
#   user      what the owner set: the name, the region, the time zone
FIELDS = (
    ('product', 'Идентификатор модели', 'board'),
    ('model_name', 'Название модели', 'board'),
    ('model_number', 'Номер модели', 'board'),
    ('hardware', 'Модель платы', 'board'),
    ('serial', 'Серийный номер', 'board'),
    ('ecid', 'ECID', 'board'),
    ('chip_id', 'ChipID', 'board'),
    ('board_id', 'BoardId', 'board'),
    ('region', 'Регион продажи', 'board'),
    ('storage_total', 'Ёмкость', 'capacity'),
    ('wifi', 'Адрес Wi-Fi', 'radio'),
    ('bluetooth', 'Адрес Bluetooth', 'radio'),
    ('imei', 'IMEI 1', 'radio'),
    ('imei2', 'IMEI 2', 'radio'),
    ('meid', 'MEID', 'radio'),
    ('version', 'Версия iOS', 'software'),
    ('build', 'Сборка iOS', 'software'),
    ('activation', 'Состояние активации', 'software'),
    ('name', 'Имя устройства', 'user'),
    ('locale', 'Регион системы', 'user'),
    ('timezone', 'Часовой пояс', 'user'),
)

# The one field the app builds rather than reads. Kept in the table above, marked here, so the
# record can say where the value came from instead of passing it off as the phone's answer.
DERIVED = {'model_name': 'таблица приложения'}

# What a difference in each group can mean. Never one answer: the point of listing them is that
# this program cannot tell which of them happened.
CAUSES = {
    'board': 'Могло измениться по трём причинам: заменена деталь или плата, которая несёт это '
             'поле; это другой телефон с тем же серийным номером; прошлое чтение было неполным.',
    'capacity': 'Могла измениться по трём причинам: заменена память; это другой телефон с тем же '
                'серийным номером; после восстановления была другая разметка разделов.',
    'radio': 'Могло измениться по трём причинам: заменён модем или плата; установлена другая SIM '
             'или eSIM; это другой телефон с тем же серийным номером.',
    'software': 'Это версия системы: она меняется при обновлении iOS или восстановлении и к записи '
                'устройства не относится.',
    'user': 'Это настройка владельца: имя, регион или часовой пояс. Меняется вручную и к записи '
            'устройства не относится.',
}

# The groups whose change is a normal event, not something to look at. The page draws the
# sentence, and the sentence says which of the two it is; there is no colour and no score.
NORMAL = ('software', 'user')


class RecordError(ValueError):
    """The record file cannot be read or written, in a sentence the page can print."""


def path(file_path=None):
    """Where the record lives: one file in the app's own data folder, and nowhere else."""
    return Path(file_path) if file_path else c.DATA / FILENAME


def _value(raw):
    """One field's value as it is stored: trimmed, single-spaced, never longer than a value."""
    text = str(raw if raw is not None else '')
    text = ' '.join(text.split())
    return text[:VALUE_MAX]


def _stamp(when=None):
    """The moment a read was taken, in local time, to the minute: the format the page prints."""
    return when or time.strftime('%Y-%m-%d %H:%M')


def _capacity(raw):
    """The storage size as the details page writes it: decimal gigabytes, one decimal place.

    The raw byte count is kept in the record; the comparison uses this form because the same
    phone reports a byte count that moves by a few kilobytes between iOS builds, and calling
    that a change would bury the changes that matter.
    """
    try:
        number = int(str(raw).strip())
    except (TypeError, ValueError):
        return ''
    if number <= 0:
        return ''
    if number >= 1_000_000_000:
        return '%.1f GB' % (number / 1e9)
    return '%d MB' % round(number / 1e6)


def _shown(field, value):
    """One value as the page prints it: the storage in gigabytes, everything else as read."""
    if field == 'storage_total':
        return _capacity(value) or value
    return value


def _same(field, first, second):
    """Whether two readings of one field say the same thing."""
    if field == 'storage_total':
        return _capacity(first) == _capacity(second)
    return str(first).strip().casefold() == str(second).strip().casefold()


def _current(values, stamp, source):
    """The fields this read carries, cleaned, with the read that produced each one."""
    out = {}
    for field, _label, _group in FIELDS:
        if field in DERIVED:
            product = _value((values or {}).get('product', ''))
            value = devicenames.marketing_name(product) if product else ''
            out[field] = {'value': _value(value), 'at': stamp, 'read': DERIVED[field]}
            continue
        value = _value((values or {}).get(field, ''))
        if value:
            out[field] = {'value': value, 'at': stamp, 'read': source}
    return out


def _label(field):
    for name, label, _group in FIELDS:
        if name == field:
            return label
    return field


def _group(field):
    for name, _label, group in FIELDS:
        if name == field:
            return group
    return 'board'


def _entry(record, field):
    """One field's stored entry, or an empty one: a hand-edited file must not stop a read."""
    fields = record.get('fields') if isinstance(record, dict) else None
    entry = (fields or {}).get(field) if isinstance(fields, dict) else None
    return entry if isinstance(entry, dict) else {}


def load(file_path=None):
    """The whole record, or an empty one when nothing has been recorded yet.

    A file that exists but cannot be parsed is an error rather than an empty record: starting
    again would overwrite what is there, and a technician who kept months of phones deserves
    to be told the file is unreadable before anything is written over it.
    """
    target = path(file_path)
    if not target.is_file():
        return {'version': FORMAT, 'devices': {}}
    try:
        raw = json.loads(target.read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise RecordError(t('Файл записей не читается: {error}. Путь: {path}. Записи не изменены; '
                            'чтобы начать заново, очистите их на странице записей.',
                            error=str(error)[:160], path=str(target)))
    if not isinstance(raw, dict) or not isinstance(raw.get('devices'), dict):
        raise RecordError(t('Файл записей не читается: {error}. Путь: {path}. Записи не изменены; '
                            'чтобы начать заново, очистите их на странице записей.',
                            error='devices', path=str(target)))
    raw['version'] = FORMAT
    return raw


def save(store, file_path=None):
    """Write the record so that a crash mid-write cannot leave half a file behind."""
    target = path(file_path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_name(target.name + '.tmp')
        temp.write_text(json.dumps(store, ensure_ascii=False, indent=1), encoding='utf-8')
        os.replace(temp, target)
    except OSError as error:
        raise RecordError(t('Не удалось сохранить записи: {error}. Путь: {path}.',
                            error=str(error)[:160], path=str(target)))
    return target


def checks(values):
    """What the app's own tables can say about this reading, field against field.

    One check exists, and it is the one the tables can actually answer: whether the board the
    phone prints is among the boards Apple's file for this model identifier carries. The table
    is generated from Apple's own files and covers the models it covers, so a model with no row
    says so rather than being compared with a neighbour.
    """
    product = _value((values or {}).get('product', ''))
    hardware = _value((values or {}).get('hardware', ''))
    if not product or not hardware:
        return []
    row = devicetable.by_product(product)
    if not row:
        return [{'state': 'no_row',
                 'text': t('В таблице приложения нет строки для {product}, поэтому плату сверить '
                           'не с чем.', product=product)}]
    boards = [str(name) for name in (row.get('device_class') or []) if str(name).strip()]
    if not boards:
        return [{'state': 'no_row',
                 'text': t('В таблице приложения нет платы для {product}, поэтому сверить не с '
                           'чем.', product=product)}]
    listed = ', '.join(name.upper() for name in boards)
    if hardware.casefold() in {name.casefold() for name in boards}:
        return [{'state': 'same',
                 'text': t('Плата {hardware} совпадает с тем, что таблица приложения даёт для '
                           '{product}.', hardware=hardware, product=product)}]
    return [{'state': 'differs',
             'text': t('Плата телефона {hardware} не входит в список плат, который таблица '
                       'приложения даёт для {product}: {boards}. Таблица собрана из списков Apple '
                       'и знает не все модели.', hardware=hardware, product=product, boards=listed)}]


def remember(values, source='ideviceinfo', when=None, file_path=None):
    """Record one read and answer with what changed since the record.

    `values` is the same dictionary the details page is built from, so the record can never
    hold a value the page would not show.
    """
    with LOCK:
        stamp = _stamp(when)
        current = _current(values, stamp, source)
        store = load(file_path)
        devices = store.setdefault('devices', {})
        serial = current.get('serial', {}).get('value', '')
        where = str(path(file_path))
        if not serial:
            return {'state': 'no_serial', 'serial': '', 'sentence': t(
                'Телефон не отдал серийный номер, поэтому записывать нечего: без него сравнивать '
                'не с чем.'), 'notes': [], 'changes': [], 'missing': [], 'added': [], 'checks': [],
                'first_seen': '', 'last_seen': '', 'last_agreed': '', 'reads': 0,
                'fields': 0, 'path': where}
        existing = devices.get(serial) if isinstance(devices.get(serial), dict) else {}
        record = dict(existing)
        record.setdefault('serial', serial)
        record.setdefault('fields', {})
        record.setdefault('history', [])
        if not isinstance(record['fields'], dict):
            record['fields'] = {}
        if not isinstance(record['history'], list):
            record['history'] = []
        # A record with no field in it is nothing to compare against, whatever else the entry
        # carries: a hand-edited or half-written entry reads as a first read, not as a phone
        # that changed every field at once.
        first = not record['fields']
        # The read this one is compared with, taken before the record is touched.
        previous = record.get('last_seen', '')
        changes, missing, added = [], [], []
        if not first:
            for field, label, group in FIELDS:
                now = current.get(field, {}).get('value', '')
                had = _value(_entry(record, field).get('value', ''))
                if now and had and not _same(field, now, had):
                    changes.append({'field': field, 'label': label, 'group': group,
                                    'old': had, 'old_at': _entry(record, field).get('at', ''),
                                    'old_read': _entry(record, field).get('read', ''),
                                    'new': now,
                                    # What the page prints. The record keeps the raw byte count
                                    # for the storage, and a technician reads it in gigabytes.
                                    'old_text': _shown(field, had),
                                    'new_text': _shown(field, now)})
                elif now and not had:
                    added.append({'field': field, 'label': label, 'group': group, 'new': now})
                elif had and not now:
                    missing.append({'field': field, 'label': label, 'group': group,
                                    'value': had, 'at': _entry(record, field).get('at', '')})
        for field, entry in current.items():
            if entry.get('value'):
                record['fields'][field] = {'value': entry['value'], 'at': entry['at'],
                                           'read': entry.get('read', source)}
        if first:
            record.setdefault('first_seen', stamp)
            record['last_agreed'] = stamp
        record['last_seen'] = stamp
        record['reads'] = int(record.get('reads') or 0) + 1
        if changes:
            record['history'] = (list(record.get('history') or []) +
                                 [{'at': stamp, 'changes': [
                                     {key: item[key] for key in ('field', 'old', 'new')}
                                     for item in changes]}])[-HISTORY:]
        elif not first:
            record['last_agreed'] = stamp
        devices[serial] = record
        save(store, file_path)

        compared = [field for field, _label, _group in FIELDS
                    if current.get(field, {}).get('value') and _entry(record, field).get('value')]
        notes = []
        if first:
            state = 'first'
            sentence = t('Записи для этого серийного номера ещё нет. Это первое чтение, оно '
                         'сохранено {when}.', when=stamp)
            notes.append(t('Сравнивать пока не с чем: следующее чтение этого телефона будет '
                           'сравниваться с этой записью.'))
        elif changes:
            state = 'changed'
            sentence = t('Отличается {k} из {n} полей: {list}.',
                         k=len(changes), n=len(compared),
                         list=', '.join(t(_label(item['field'])) for item in changes))
            agreed = record.get('last_agreed') or ''
            if agreed and agreed != stamp:
                notes.append(t('Запись совпала последний раз: {when}.', when=agreed))
            else:
                notes.append(t('Запись ещё ни разу не совпадала: это первое чтение.'))
        else:
            state = 'same'
            sentence = t('Ничего не изменилось: {n} полей совпадают с записью от {when}.',
                         n=len(compared), when=previous or stamp)
            notes.append(t('Запись совпала последний раз: {when}.', when=stamp))
        if missing:
            notes.append(t('Не прочитано в этот раз: {list}. Значения в записи остались прежними.',
                           list=', '.join(t(item['label']) for item in missing)))
        if added:
            notes.append(t('Появилось впервые: {list}.',
                           list=', '.join(t(item['label']) for item in added)))
        for item in changes:
            item['cause'] = t(CAUSES.get(item['group'], CAUSES['board']))
            item['normal'] = item['group'] in NORMAL
        return {'state': state, 'serial': serial, 'sentence': sentence, 'notes': notes,
                'changes': changes, 'missing': missing, 'added': added,
                'checks': checks(values), 'first_seen': record.get('first_seen', ''),
                'last_seen': record.get('last_seen', ''),
                'last_agreed': record.get('last_agreed', ''),
                'reads': record.get('reads', 0), 'fields': len(record['fields']),
                'meta': t('Записано полей: {n} · первое чтение {first} · последнее {last}',
                          n=len(record['fields']), first=record.get('first_seen', ''),
                          last=record.get('last_seen', '')),
                'path': where}


def _device(store, ecid='', serial=''):
    """The record for this phone: by its ECID first, by its serial second.

    The ECID is the identity a booted phone and a phone in Recovery both answer with, so it is
    the one that finds the record when the phone comes back on the bench in another mode.
    """
    devices = (store or {}).get('devices') or {}
    want = _value(ecid)
    if want:
        for record in devices.values():
            if not isinstance(record, dict):
                continue
            fields = record.get('fields') if isinstance(record.get('fields'), dict) else {}
            got = _value((fields.get('ecid') or {}).get('value')) if isinstance(fields.get('ecid'), dict) else ''
            if got and got == want:
                return record
    key = _value(serial)
    return devices.get(key) if key and isinstance(devices.get(key), dict) else None


def baseband(ecid='', serial='', file_path=None):
    """The last baseband reading stored for this phone, or None.

    Kept with the full date and time it was taken, because a phone can come back a week later
    and a bare "10:12" would read as this morning's.
    """
    saved = (_device(load(file_path), ecid, serial) or {}).get('baseband')
    return saved if isinstance(saved, dict) else None


def remember_baseband(ecid='', serial='', readings=(), when=None, file_path=None):
    """Store the last Normal-mode baseband reading under this phone, with its date and time.

    Written into the device record that already exists, not a file of its own: the record is
    what a technician already keeps, and a second file would be a second thing to find.
    """
    with LOCK:
        store = load(file_path)
        devices = store.setdefault('devices', {})
        record = _device(store, ecid, serial)
        if record is None:
            key = _value(serial) or _value(ecid)
            if not key:
                return None
            record = devices.setdefault(key, {'serial': _value(serial), 'fields': {},
                                              'history': []})
        record['baseband'] = {'taken_at': _stamp(when),
                              'readings': [dict(row) for row in readings]}
        save(store, file_path)
        return record['baseband']


def listing(file_path=None, query=''):
    """Every device in the record, newest read first, optionally narrowed by one search string.

    The search covers the serial, the model identifier, the model's name, the model number and
    the identifiers: a technician arrives with whichever of them he wrote on the repair sheet.
    """
    with LOCK:
        store = load(file_path)
        wanted = str(query or '').strip().casefold()
        rows = []
        for serial, record in (store.get('devices') or {}).items():
            if not isinstance(record, dict):
                continue
            row = {'serial': record.get('serial') or serial,
                   'product': _entry(record, 'product').get('value', ''),
                   'model_name': _entry(record, 'model_name').get('value', ''),
                   'model_number': _entry(record, 'model_number').get('value', ''),
                   'first_seen': record.get('first_seen', ''),
                   'last_seen': record.get('last_seen', ''),
                   'last_agreed': record.get('last_agreed', ''),
                   'reads': record.get('reads', 0)}
            if wanted:
                haystack = ' '.join(str(row[key]) for key in
                                    ('serial', 'product', 'model_name', 'model_number')).casefold()
                haystack += ' ' + ' '.join(str(_entry(record, field).get('value', ''))
                                           for field in ('imei', 'imei2', 'meid', 'ecid')).casefold()
                if wanted not in haystack:
                    continue
            rows.append(row)
        rows.sort(key=lambda item: str(item.get('last_seen') or ''), reverse=True)
        return {'rows': rows, 'count': len(rows), 'query': str(query or ''),
                'total': len(store.get('devices') or {}), 'path': str(path(file_path))}


def forget(serial, file_path=None):
    """Remove one device from the record. Answers with what is left, not with a promise."""
    with LOCK:
        wanted = str(serial or '').strip()
        if not wanted:
            raise RecordError(t('Не выбран серийный номер для удаления.'))
        store = load(file_path)
        devices = store.get('devices') or {}
        gone = devices.pop(wanted, None) is not None
        if gone:
            save(store, file_path)
        return {'removed': gone, 'serial': wanted, 'total': len(devices),
                'path': str(path(file_path))}


def clear(file_path=None):
    """Delete the record file itself, so a file that cannot be parsed can be cleared too."""
    with LOCK:
        target = path(file_path)
        count = None
        try:
            count = len((load(file_path).get('devices') or {}))
        except RecordError:
            count = None
        try:
            target.unlink()
        except FileNotFoundError:
            pass
        except OSError as error:
            raise RecordError(t('Не удалось удалить записи: {error}. Путь: {path}.',
                                error=str(error)[:160], path=str(target)))
        return {'count': count, 'path': str(target)}
