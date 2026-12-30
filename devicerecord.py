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
import re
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
    # The serials of the parts that move between phones. A serial that changed under the same
    # serial number is the one comparison this file can make that a technician cannot make by
    # looking: the board, the wireless module and the modem each carry their own number, and a
    # board that was swapped while the NAND stayed put keeps this phone's serial and changes
    # every row below.
    ('mlb_serial', 'Серийный номер платы', 'board'),
    ('wifi_serial', 'Серийный номер Wi-Fi', 'board'),
    ('battery_serial', 'Серийный номер аккумулятора', 'board'),
    ('ecid', 'ECID', 'board'),
    ('die_id', 'DieID', 'board'),
    ('udid', 'UDID', 'board'),
    ('chip_id', 'ChipID', 'board'),
    ('board_id', 'BoardId', 'board'),
    ('region', 'Регион продажи', 'board'),
    ('storage_total', 'Ёмкость', 'capacity'),
    ('wifi', 'Адрес Wi-Fi', 'radio'),
    ('bluetooth', 'Адрес Bluetooth', 'radio'),
    ('imei', 'IMEI 1', 'radio'),
    ('imei2', 'IMEI 2', 'radio'),
    ('meid', 'MEID', 'radio'),
    ('baseband_serial', 'Серийный номер модема', 'radio'),
    ('version', 'Версия iOS', 'software'),
    ('build', 'Сборка iOS', 'software'),
    # The bootloader's version moves with an iOS update like the two above it, and stays put
    # when they do not; it is a software fact, not a part.
    ('iboot', 'Версия iBoot', 'software'),
    ('activation', 'Состояние активации', 'software'),
    ('name', 'Имя устройства', 'user'),
    ('locale', 'Регион системы', 'user'),
    ('timezone', 'Часовой пояс', 'user'),
    # What the gauge chip and the charger reported about the battery. The counters are compared,
    # because that is the point of keeping them: a cycle count that moved and a capacity that fell
    # are the two facts a technician reads across visits. The three live numbers are stored with
    # the moment they were taken and are never counted as a change - a voltage read twice is two
    # readings, not a defect.
    ('cycle_count', 'Число циклов', 'power'),
    ('design_capacity', 'Ёмкость по проекту', 'power'),
    ('full_charge_capacity', 'Ёмкость полного заряда', 'power'),
    ('adapter_watts', 'Мощность зарядного устройства', 'power'),
    ('adapter_family', 'Семейство зарядного устройства', 'power'),
    ('voltage_mv', 'Напряжение при последнем чтении', 'power'),
    ('current_ma', 'Ток при последнем чтении', 'power'),
    ('temperature_c', 'Температура при последнем чтении', 'power'),
)

# The one field the app builds rather than reads. Kept in the table above, marked here, so the
# record can say where the value came from instead of passing it off as the phone's answer.
DERIVED = {'model_name': 'таблица приложения'}

# Numbers that are a moment rather than a state: the record keeps the last one it read, with the
# moment it was taken, and never counts a difference between two of them as a change. A voltage
# that moved by 40 mV is the phone doing its job, not a fact about the device.
LIVE = ('voltage_mv', 'current_ma', 'temperature_c')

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
    'power': 'Это батарея или зарядное устройство: число циклов растёт и ёмкость падает от '
             'износа, заменённая батарея даёт другие числа сразу, а другое зарядное устройство '
             'называет другую мощность и другое семейство. Что из этого произошло, здесь не '
             'сказать.',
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


# The ECID's bit 49. On a bench phone here, iOS's own UDID and UniqueChipID carry the same
# identifier as the bootrom with this one bit cleared: 0x000C51441A40001E in Normal mode against
# 0x000E51441A40001E in Recovery, with all 48 bits below it identical. Two chips cannot share
# those 48 bits, so it is one chip and one bit, not a board swap. See docs/device-keys.md.
ECID_BIT = 1 << 49


def _ecid_int(text, form='dec'):
    """An ECID as an integer, in the form it was printed in: 'dec' from ideviceinfo, 'hex' from
    irecovery. A form that does not parse returns None, which is "cannot compare", never a match.
    """
    raw = str(text or '').strip()
    if raw[:2].lower() == '0x':
        raw, form = raw[2:], 'hex'
    if not raw:
        return None
    try:
        return int(raw, 16 if form == 'hex' else 10)
    except ValueError:
        if re.fullmatch(r'[0-9A-Fa-f]+', raw):
            return int(raw, 16)
        return None


def _same_ecid(first, first_form, second, second_form):
    """Whether two ECIDs name the same chip: equal, or differing only in bit 49."""
    one, two = _ecid_int(first, first_form), _ecid_int(second, second_form)
    if one is None or two is None:
        return str(first).strip().casefold() == str(second).strip().casefold()
    return one == two or (one ^ two) == ECID_BIT


def _ecid_form(entry):
    """The form an ECID was printed in, from the read that produced it."""
    return 'hex' if str((entry or {}).get('read') or '') == 'irecovery' else 'dec'


def _ecid_seen(seen, entry, stamp):
    """Every ECID form this phone has printed, with the read it came from and its date.

    The record keeps the values, not just the one it compares: a Normal-mode read and a Recovery
    read print the same chip two ways on the phone this was found on, and a technician who sees
    both, each named for where it came from, can tell a masked bit from a swapped board.
    """
    out = [item for item in (seen or []) if isinstance(item, dict)]
    value = str((entry or {}).get('value') or '').strip()
    if value and not any(str(item.get('value') or '') == value for item in out):
        out.append({'value': value, 'source': str((entry or {}).get('read') or ''), 'at': stamp})
    return out[-4:]


def _find(devices, serial='', ecid='', form='dec'):
    """The record this read belongs to, and how it was found: 'ecid', 'serial' or 'new'.

    The ECID first. It is etched in the silicon and never repeats, so a phone whose serial was
    rewritten - the SysCfg case, or an unlink - is still the same phone and the comparison is
    still against its own history.

    The serial second. A board swap carries the NAND, and with it the serial, onto a different
    chip, so the ECID is new and the serial is the only thread back to the record the technician
    has been keeping.

    Neither alone is enough: the ECID match loses the board swap, the serial match loses the
    rewritten serial. So both are tried, and when the serial is what matched and the ECID it
    lands on is a different one, that is returned as the serial match it is - the caller names
    the difference rather than hiding it.
    """
    if ecid:
        for key, record in devices.items():
            if not isinstance(record, dict):
                continue
            entry = _entry(record, 'ecid')
            if _same_ecid(_value(entry.get('value', '')), _ecid_form(entry), ecid, form):
                return key, record, 'ecid'
    if serial:
        for key, record in devices.items():
            if not isinstance(record, dict):
                continue
            if _value(_entry(record, 'serial').get('value', '')) == serial \
                    or _value(record.get('serial', '')) == serial:
                return key, record, 'serial'
    return '', {}, 'new'


def _key_for(devices, serial, ecid):
    """The id a new record is stored under: the serial, unless that id is already taken.

    Two phones can arrive with the same serial - a duplicated serial is one of the cases this
    matcher exists for - and a dict keyed by the serial would keep only the second, so the
    second goes under its ECID instead. Every lookup goes through the fields rather than the
    key, so a file written by 1.27.0 needs no migration: its keys are the serials they always
    were, and a record found by its ECID is never moved to a new key when its serial changes.
    """
    if serial and not isinstance(devices.get(serial), dict):
        return serial
    return ('ecid:%s' % ecid) if ecid else serial


def remember(values, source='ideviceinfo', when=None, file_path=None, confirmed_ecid=''):
    """Record one read and answer with what changed since the record.

    `values` is the same dictionary the details page is built from, so the record can never
    hold a value the page would not show.
    """
    with LOCK:
        stamp = _stamp(when)
        current = _current(values, stamp, source)
        # The ECID the bootrom printed for this phone, when the app has one from a read that
        # named the same serial. It is the chip's own word rather than iOS's, so the record keeps
        # it; the Normal-mode form stays beside it in `ecid_seen`.
        if confirmed_ecid:
            current['ecid'] = {'value': _value(confirmed_ecid), 'at': stamp, 'read': 'irecovery'}
        store = load(file_path)
        devices = store.setdefault('devices', {})
        serial = current.get('serial', {}).get('value', '')
        ecid = _value(current.get('ecid', {}).get('value', ''))
        ecid_form = _ecid_form(current.get('ecid'))
        where = str(path(file_path))
        if not serial:
            return {'state': 'no_serial', 'serial': '', 'sentence': t(
                'Телефон не отдал серийный номер, поэтому записывать нечего: без него сравнивать '
                'не с чем.'), 'notes': [], 'changes': [], 'missing': [], 'added': [], 'checks': [],
                'first_seen': '', 'last_seen': '', 'last_agreed': '', 'reads': 0,
                'fields': 0, 'path': where}
        key, found, how = _find(devices, serial, ecid, ecid_form)
        existing = found if isinstance(found, dict) else {}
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
        # The read this one is compared with, taken before the record is touched. The ECID the
        # record already held is read here too: `record` shares its fields dictionary with the
        # entry it was copied from, so reading it after the update below would compare the new
        # ECID with itself and the banner would never appear.
        previous = record.get('last_seen', '')
        stored_entry = _entry(record, 'ecid')
        stored_ecid = _value(stored_entry.get('value', ''))
        stored_form = _ecid_form(stored_entry)
        changes, missing, added = [], [], []
        if not first:
            for field, label, group in FIELDS:
                if field in LIVE:
                    continue
                now = current.get(field, {}).get('value', '')
                had = _value(_entry(record, field).get('value', ''))
                same = (_same_ecid(now, _ecid_form(current.get(field)), had, stored_form)
                        if field == 'ecid' else _same(field, now, had))
                if now and had and not same:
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
        # The record keeps the serial this read printed, and stays where it was found: a key is
        # an id, so a record matched by its ECID is not moved when the serial it prints changes.
        record['serial'] = serial
        record['ecid_seen'] = _ecid_seen(record.get('ecid_seen'), current.get('ecid'), stamp)
        devices[key or _key_for(devices, serial, ecid)] = record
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
        # The one case the match itself has to state: the serial found a record whose ECID is a
        # different one. That is what a serial moved onto a donor board, or a duplicated serial,
        # looks like from here, and this program cannot tell which of them happened - so the
        # line says what was matched and what differs, and nothing about why.
        banner = ''
        if how == 'serial' and ecid and stored_ecid and not _same_ecid(stored_ecid, stored_form,
                                                                      ecid, ecid_form):
            banner = t('Совпадение по серийному номеру: ECID отличается от записанного ранее.')
        return {'state': state, 'serial': serial, 'ecid': ecid, 'banner': banner,
                'match': {'how': how, 'ecid_recorded': stored_ecid, 'ecid_now': ecid,
                          'ecid_seen': list(record.get('ecid_seen') or [])},
                'sentence': sentence, 'notes': notes,
                'changes': changes, 'missing': missing, 'added': added,
                'checks': checks(values), 'first_seen': record.get('first_seen', ''),
                'last_seen': record.get('last_seen', ''),
                'last_agreed': record.get('last_agreed', ''),
                'reads': record.get('reads', 0), 'fields': len(record['fields']),
                'meta': t('Записано полей: {n} · первое чтение {first} · последнее {last}',
                          n=len(record['fields']), first=record.get('first_seen', ''),
                          last=record.get('last_seen', '')),
                'path': where}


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
        # The dict key is an id, not the serial: a record matched by its ECID keeps the key it
        # was stored under while printing the serial it prints now, so the row the technician
        # clicks carries the serial and the entry is found by it.
        key = wanted if isinstance(devices.get(wanted), dict) else ''
        if not key:
            key = _find(devices, serial=wanted)[0]
        gone = devices.pop(key, None) is not None if key else False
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
