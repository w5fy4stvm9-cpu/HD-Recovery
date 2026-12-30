"""The account addresses and the contacts saved on the device, read from a local backup.

Read only. Nothing here touches a plan, the signing check, a preflight or a
restore: this module opens files, reads them and returns rows.

What it reads
  HomeDomain/Library/Accounts/Accounts3.sqlite    the account list: the username,
                                                  which is the Gmail, iCloud or
                                                  Hotmail address, and its type
  HomeDomain/Library/AddressBook/AddressBook.sqlitedb
                                                  contacts: names, phone numbers
                                                  (ABMultiValue property 3) and
                                                  emails (property 4)

Both files sit inside an iTunes/Finder or idevicebackup2 backup. HD Recovery
makes its own backup encrypted, and Apple encrypts the whole backup when the
device has a backup password, so the two databases cannot be read until the
backup is unlocked with that password. This module does that unlocking itself,
with the primitives in backupcrypto.py: the backup keybag, the two-stage PBKDF2
the backup password goes through, RFC 3394 unwrapping of the class keys and the
per-file keys, and AES-CBC over Manifest.db and each file. No third-party
cryptography package is involved.

When a file is not there, the answer says which file is missing and why, instead
of showing an empty list that would read as "this phone has no contacts".
"""
import json
import plistlib
import shutil
import sqlite3
import struct
import tempfile
from pathlib import Path

import backupcrypto as crypto

ACCOUNTS = ('HomeDomain', 'Library/Accounts/Accounts3.sqlite')
CONTACTS = ('HomeDomain', 'Library/AddressBook/AddressBook.sqlitedb')
IMAGES = ('HomeDomain', 'Library/AddressBook/AddressBookImages.sqlitedb')

PHONE_PROPERTY = 3
EMAIL_PROPERTY = 4
MAX_ACCOUNTS = 500
MAX_CONTACTS = 3000
MAX_VALUES = 20

# Iteration limits: a backup file that asks for more than this is not something
# a real device produced, and refusing keeps a hostile file from pinning the CPU.
MAX_DPIC = 20_000_000
MAX_ITER = 1_000_000

# Whether this runtime can hold a decrypted SQLite index in memory instead of writing it to a
# temporary folder. `Connection.deserialize` arrived in Python 3.11; on 3.10 the decrypted
# Manifest.db still goes to a temp folder that is removed when the backup is closed, and
# `Backup.index_in_memory` says which of the two happened so a report can say it too.
MEMORY_INDEX = hasattr(sqlite3.Connection, 'deserialize')


class Keybag:
    """The backup keybag: the class keys, wrapped by the password-derived key."""

    WRAP_PASSPHRASE = 2

    def __init__(self, blob):
        self.attrs = {}
        self.classes = {}
        self.keys = {}
        self.unlocked = False
        self._parse(blob)

    @staticmethod
    def _tlv(blob):
        start = 0
        while start + 8 <= len(blob):
            tag = blob[start:start + 4]
            length = struct.unpack('>L', blob[start + 4:start + 8])[0]
            yield tag, blob[start + 8:start + 8 + length]
            start += 8 + length

    def _parse(self, blob):
        current = None
        seen_global_uuid = False
        for tag, data in self._tlv(blob):
            if len(data) == 4:
                data = struct.unpack('>L', data)[0]
            if tag == b'UUID':
                # The first UUID belongs to the keybag; every later one opens a
                # protection class block.
                if not seen_global_uuid:
                    seen_global_uuid = True
                    self.uuid = data
                else:
                    if current and b'CLAS' in current:
                        self.classes[current[b'CLAS']] = current
                    current = {}
                continue
            if tag in (b'CLAS', b'WRAP', b'WPKY', b'KTYP', b'PBKY'):
                if current is not None:
                    current[tag] = data
                    continue
            self.attrs[tag] = data
        if current and b'CLAS' in current:
            self.classes[current[b'CLAS']] = current

    def _iterations(self, tag, maximum):
        value = self.attrs.get(tag)
        if not isinstance(value, int) or value < 1 or value > maximum:
            raise ValueError('Файл копии содержит недопустимое число итераций.')
        return value

    def unlock(self, password):
        """Derive the key from the backup password and unwrap the class keys."""
        import hashlib
        dpic = self._iterations(b'DPIC', MAX_DPIC)
        iterations = self._iterations(b'ITER', MAX_ITER)
        salt = self.attrs.get(b'SALT')
        dpsl = self.attrs.get(b'DPSL')
        if not isinstance(salt, bytes) or not isinstance(dpsl, bytes):
            raise ValueError('Файл копии не содержит параметров пароля.')
        round1 = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), dpsl, dpic, 32)
        kek = hashlib.pbkdf2_hmac('sha1', round1, salt, iterations, 32)
        for protection_class, data in self.classes.items():
            wrapped = data.get(b'WPKY')
            wrap = data.get(b'WRAP') or 0
            if not wrapped or not (wrap & self.WRAP_PASSPHRASE):
                continue
            try:
                self.keys[protection_class] = crypto.key_unwrap(kek, wrapped)
            except ValueError:
                return False
        self.unlocked = True
        return True

    def unwrap(self, protection_class, wrapped):
        if not self.unlocked:
            raise ValueError('Сначала нужен пароль копии.')
        key = self.keys.get(protection_class)
        if key is None:
            raise ValueError('В копии нет ключа для этого файла.')
        if len(wrapped) != 0x28:
            raise ValueError('Ключ файла в копии повреждён.')
        return crypto.key_unwrap(key, wrapped)


def find_backup(folder):
    """The folder that holds Manifest.plist, given a folder or its parent."""
    root = Path(folder)
    if not root.is_dir():
        raise ValueError('Папка копии не найдена.')
    if (root / 'Manifest.plist').is_file():
        return root
    candidates = [p for p in root.iterdir() if p.is_dir() and (p / 'Manifest.plist').is_file()]
    if len(candidates) == 1:
        return candidates[0]
    if not candidates:
        raise ValueError('В этой папке нет локальной копии iPhone.')
    raise ValueError('В папке несколько копий: выберите нужную.')


def _record(blob):
    """One row of Manifest.db's Files table: size, protection class, wrapped key."""
    parsed = plistlib.loads(blob)
    objects = parsed['$objects']
    root = objects[parsed['$top']['root'].data]

    def deref(value):
        return objects[value.data] if isinstance(value, plistlib.UID) else value

    entry = {'size': int(root.get('Size') or 0), 'protection_class': root.get('ProtectionClass'),
             'wrapped_key': None}
    key_object = root.get('EncryptionKey')
    if key_object is not None:
        data = deref(key_object).get('NS.data')
        if isinstance(data, bytes) and len(data) > 4:
            entry['protection_class'] = struct.unpack('<L', data[:4])[0]
            entry['wrapped_key'] = data[4:]
    return entry


class Backup:
    """A local backup folder, opened read-only."""

    def __init__(self, folder):
        self.folder = find_backup(folder)
        with (self.folder / 'Manifest.plist').open('rb') as handle:
            self.manifest = plistlib.load(handle)
        self.encrypted = self.manifest.get('IsEncrypted') is True
        self.keybag = None
        self.manifest_key = None
        self._temp = None
        self._db = None
        # True when the decrypted index never touched the disk. False when it was written to a
        # temporary folder, which is the 3.10 path and is removed in close().
        self.index_in_memory = False
        self.device = {}
        lockdown = self.manifest.get('Lockdown') or {}
        for key, name in (('DeviceName', 'name'), ('ProductVersion', 'ios'),
                          ('BuildVersion', 'build'), ('ProductType', 'product')):
            value = lockdown.get(key)
            if isinstance(value, str) and value.strip():
                self.device[name] = value.strip()[:80]

    def unlock(self, password):
        """Unlock an encrypted backup. Returns False for a wrong password."""
        if not self.encrypted:
            return True
        bag = self.manifest.get('BackupKeyBag')
        manifest_key = self.manifest.get('ManifestKey')
        if not isinstance(bag, bytes) or not isinstance(manifest_key, bytes) or len(manifest_key) <= 4:
            raise ValueError('Файл копии не содержит ключей.')
        self.keybag = Keybag(bag)
        if not self.keybag.unlock(password):
            self.keybag = None
            return False
        protection_class = struct.unpack('<L', manifest_key[:4])[0]
        self.manifest_key = self.keybag.unwrap(protection_class, manifest_key[4:])
        return True

    def _memory_index(self, plain):
        """The decrypted index as an in-memory database, or None when this runtime cannot.

        The plaintext of a backup index is the whole file list of somebody's phone. Keeping it
        off the disk is worth the branch: it is the difference between a read that leaves
        nothing behind and one that leaves a file in the temp folder until it is closed.
        """
        if not MEMORY_INDEX:
            return None
        database = None
        try:
            database = sqlite3.connect(':memory:')
            database.deserialize(plain)
        except (sqlite3.Error, AttributeError):
            if database is not None:
                database.close()
            return None
        self.index_in_memory = True
        return database

    def close(self):
        if self._db is not None:
            self._db.close()
            self._db = None
        if self._temp is not None:
            shutil.rmtree(self._temp, ignore_errors=True)
            self._temp = None

    def index(self):
        """The manifest's Files table, read-only. Public so the file browser can query it."""
        return self._index()

    def _index(self):
        """Manifest.db as a read-only SQLite database, decrypted in a temp folder."""
        if self._db is not None:
            return self._db
        source = self.folder / 'Manifest.db'
        if not source.is_file():
            raise ValueError('В копии нет файла Manifest.db.')
        if self.encrypted:
            if self.manifest_key is None:
                raise ValueError('Сначала нужен пароль копии.')
            data = source.read_bytes()
            if len(data) % 16:
                raise ValueError('Файл Manifest.db повреждён.')
            plain = crypto.pkcs7_unpad(crypto.cbc_decrypt(self.manifest_key, data))
            memory = self._memory_index(plain)
            if memory is not None:
                self._db = memory
                return self._db
            self._temp = tempfile.mkdtemp(prefix='hd-recovery-backup-')
            target = Path(self._temp) / 'Manifest.db'
            target.write_bytes(plain)
            source = target
        self._db = sqlite3.connect('file:%s?mode=ro&immutable=1' % source.as_posix(), uri=True)
        return self._db

    def row(self, domain, relative_path):
        cursor = self._index().execute(
            'SELECT fileID, file FROM Files WHERE domain = ? AND relativePath = ? LIMIT 1',
            (domain, relative_path))
        return cursor.fetchone()

    def read_entry(self, file_id, blob):
        """One file in the backup by its manifest row, decrypted when the backup is."""
        if not isinstance(file_id, str) or len(file_id) != 40:
            return None
        source = self.folder / file_id[:2] / file_id
        if not source.is_file():
            return None
        data = source.read_bytes()
        if not self.encrypted:
            return data
        if self.manifest_key is None:
            raise ValueError('Сначала нужен пароль копии.')
        entry = _record(blob)
        if entry['wrapped_key'] is None:
            return None
        key = self.keybag.unwrap(entry['protection_class'], entry['wrapped_key'])
        if len(data) % 16:
            return None
        try:
            plain = crypto.pkcs7_unpad(crypto.cbc_decrypt(key, data))
        except ValueError:
            return None
        size = entry['size']
        return plain[:size] if 0 < size <= len(plain) else plain

    def read_file(self, domain, relative_path):
        """The bytes of one file in the backup, or (None, reason)."""
        found = self.row(domain, relative_path)
        if not found:
            return None, 'absent'
        file_id, blob = found
        if not isinstance(file_id, str) or len(file_id) != 40:
            return None, 'absent'
        source = self.folder / file_id[:2] / file_id
        if not source.is_file():
            return None, 'absent'
        data = source.read_bytes()
        if not self.encrypted:
            return data, None
        if self.manifest_key is None:
            raise ValueError('Сначала нужен пароль копии.')
        entry = _record(blob)
        if entry['wrapped_key'] is None:
            return None, 'no_key'
        key = self.keybag.unwrap(entry['protection_class'], entry['wrapped_key'])
        if len(data) % 16:
            return None, 'damaged'
        try:
            plain = crypto.pkcs7_unpad(crypto.cbc_decrypt(key, data))
        except ValueError:
            return None, 'damaged'
        size = entry['size']
        return (plain[:size] if 0 < size <= len(plain) else plain), None


def _columns(connection, table):
    return {row[1] for row in connection.execute('PRAGMA table_info(%s)' % table)}


def _accounts(database):
    connection = sqlite3.connect('file:%s?mode=ro&immutable=1' % Path(database).as_posix(), uri=True)
    try:
        tables = {row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'")}
        if 'ZACCOUNT' not in tables:
            raise ValueError('В файле аккаунтов нет таблицы ZACCOUNT.')
        columns = _columns(connection, 'ZACCOUNT')
        if 'ZUSERNAME' not in columns:
            raise ValueError('В файле аккаунтов нет имён пользователей.')
        rows = []
        if 'ZACCOUNTTYPE' in tables and 'ZACCOUNTTYPE' in columns:
            query = ('SELECT a.ZUSERNAME, t.ZACCOUNTTYPEDESCRIPTION FROM ZACCOUNT a '
                     'LEFT JOIN ZACCOUNTTYPE t ON a.ZACCOUNTTYPE = t.Z_PK')
        else:
            query = 'SELECT ZUSERNAME, NULL FROM ZACCOUNT'
        for username, kind in connection.execute(query):
            username = (username or '').strip()
            if not username:
                continue
            rows.append({'username': username[:200], 'type': (kind or '').strip()[:80]})
    finally:
        connection.close()
    seen, unique = set(), []
    for row in rows:
        key = (row['username'], row['type'])
        if key in seen:
            continue
        seen.add(key)
        unique.append(row)
    unique.sort(key=lambda item: (item['type'], item['username']))
    return unique[:MAX_ACCOUNTS], len(unique)


def _contacts(database):
    connection = sqlite3.connect('file:%s?mode=ro&immutable=1' % Path(database).as_posix(), uri=True)
    try:
        tables = {row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'")}
        if 'ABPerson' not in tables:
            raise ValueError('В файле контактов нет таблицы ABPerson.')
        columns = _columns(connection, 'ABPerson')
        name_parts = [c for c in ('ZFIRSTNAME', 'ZLASTNAME', 'ZORGANIZATION', 'ZNICKNAME') if c in columns]
        select = ', '.join(name_parts) if name_parts else 'NULL'
        people = {}
        for row in connection.execute('SELECT Z_PK, %s FROM ABPerson' % select):
            values = [str(value).strip() for value in row[1:] if value]
            people[row[0]] = ' '.join(values)[:200]
        values = {}
        if 'ABMultiValue' in tables:
            for record, prop, value in connection.execute(
                    'SELECT ZRECORD_ID, ZPROPERTY, ZVALUE FROM ABMultiValue '
                    'WHERE ZPROPERTY IN (?, ?)', (PHONE_PROPERTY, EMAIL_PROPERTY)):
                if record not in people or value is None:
                    continue
                text = str(value).strip()[:120]
                if not text:
                    continue
                bucket = values.setdefault(record, {'phones': [], 'emails': []})
                target = bucket['phones'] if prop == PHONE_PROPERTY else bucket['emails']
                if text not in target and len(target) < MAX_VALUES:
                    target.append(text)
        rows = []
        for record, name in people.items():
            found = values.get(record, {})
            phones, emails = found.get('phones', []), found.get('emails', [])
            if not name and not phones and not emails:
                continue
            rows.append({'name': name, 'phones': phones, 'emails': emails})
    finally:
        connection.close()
    rows.sort(key=lambda item: (item['name'].casefold(), item['phones'][:1]))
    return rows[:MAX_CONTACTS], len(rows)


def _read_database(backup, target, reader):
    """Read one database out of the backup and hand its rows to `reader`."""
    data, reason = backup.read_file(*target)
    if data is None:
        return None, reason
    handle = tempfile.NamedTemporaryFile(prefix='hd-recovery-', suffix='.sqlite', delete=False)
    try:
        handle.write(data)
        handle.close()
        rows, total = reader(handle.name)
        return {'rows': rows, 'total': total, 'bytes': len(data)}, None
    finally:
        Path(handle.name).unlink(missing_ok=True)


def collect(folder, password=None):
    """Everything the two databases hold, with an honest note about what is missing.

    Returns a plain dict for the window and for the job folder. Raises ValueError
    with a catalogue key when the folder is not a backup at all; a wrong password
    comes back as `locked` with the reason, not as an exception, because it is an
    answer the technician can act on.
    """
    backup = Backup(folder)
    try:
        result = {'folder': str(backup.folder), 'encrypted': backup.encrypted,
                  'locked': False, 'device': dict(backup.device), 'accounts': [],
                  'contacts': [], 'missing': [], 'notes': [], 'counts': {}}
        if backup.encrypted:
            if not password:
                result['locked'] = True
                result['notes'].append('Копия зашифрована. Нужен пароль копии, чтобы прочитать аккаунты и контакты.')
                return result
            if not backup.unlock(password):
                result['locked'] = True
                result['notes'].append('Пароль копии не подошёл.')
                return result
        result['notes'].append('Прочитано из локальной копии на этом компьютере. Ничего не отправляется.')
        accounts, reason = _read_database(backup, ACCOUNTS, _accounts)
        if accounts:
            result['accounts'] = accounts['rows']
            result['counts']['accounts'] = accounts['total']
        else:
            result['missing'].append({'file': ACCOUNTS[1], 'reason': reason})
        contacts, reason = _read_database(backup, CONTACTS, _contacts)
        if contacts:
            result['contacts'] = contacts['rows']
            result['counts']['contacts'] = contacts['total']
        else:
            result['missing'].append({'file': CONTACTS[1], 'reason': reason})
        images = backup.row(*IMAGES)
        result['counts']['contact_images'] = 1 if images else 0
        if result['missing']:
            result['notes'].append('Часть файлов в копии отсутствует: это не пустой телефон, а данные, которые Apple не положила в копию.')
        return result
    finally:
        backup.close()


def to_json(result):
    return json.dumps(result, ensure_ascii=False, indent=2)
