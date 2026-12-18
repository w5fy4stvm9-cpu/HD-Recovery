"""The backup reader: the crypto it stands on, and what it says about a real folder.

Every backup here is built by this file. It writes the same structures an iPhone
writes: a keybag whose class keys are wrapped by a password-derived key, a
Manifest.db encrypted under the manifest key, per-file keys wrapped under the
class key, and the two databases the app reads. Nothing is taken from a
customer's phone.
"""
import json
import os
import plistlib
import sqlite3
import struct
import tempfile
import unittest
from pathlib import Path

import backupcrypto as crypto
import backupdata
import core as c

PASSWORD = 'technician-pass'


def _accounts_db(path):
    connection = sqlite3.connect(path)
    connection.executescript('''
        CREATE TABLE ZACCOUNTTYPE (Z_PK INTEGER PRIMARY KEY, ZACCOUNTTYPEDESCRIPTION TEXT);
        CREATE TABLE ZACCOUNT (Z_PK INTEGER PRIMARY KEY, ZUSERNAME TEXT, ZACCOUNTTYPE INTEGER);
    ''')
    connection.executemany('INSERT INTO ZACCOUNTTYPE VALUES (?,?)',
                           [(1, 'iCloud'), (2, 'Gmail'), (3, 'Hotmail')])
    connection.executemany('INSERT INTO ZACCOUNT VALUES (?,?,?)',
                           [(1, 'owner@icloud.com', 1), (2, 'owner@gmail.com', 2),
                            (3, 'owner@hotmail.com', 3), (4, 'owner@gmail.com', 2)])
    connection.commit()
    connection.close()


def _contacts_db(path):
    connection = sqlite3.connect(path)
    connection.executescript('''
        CREATE TABLE ABPerson (Z_PK INTEGER PRIMARY KEY, ZFIRSTNAME TEXT, ZLASTNAME TEXT, ZORGANIZATION TEXT);
        CREATE TABLE ABMultiValue (Z_PK INTEGER PRIMARY KEY, ZRECORD_ID INTEGER, ZPROPERTY INTEGER, ZVALUE TEXT);
    ''')
    connection.executemany('INSERT INTO ABPerson VALUES (?,?,?,?)',
                           [(1, 'Ahmed', 'Hassan', None), (2, 'Mona', 'Said', None),
                            (3, None, None, 'Cairo Repair Shop')])
    connection.executemany('INSERT INTO ABMultiValue VALUES (?,?,?,?)',
                           [(1, 1, 3, '+20 100 000 0001'), (2, 1, 3, '+20 100 000 0002'),
                            (3, 1, 4, 'ahmed@example.com'), (4, 2, 3, '+20 111 222 3333'),
                            (5, 3, 4, 'shop@example.com')])
    connection.commit()
    connection.close()


def _file_record(size, protection_class, wrapped_key, relative_path):
    objects = ['$null',
               {'Size': size, 'ProtectionClass': protection_class,
                'RelativePath': relative_path, 'Flags': 1}]
    record = objects[1]
    if wrapped_key is not None:
        objects.append({'NS.data': struct.pack('<L', protection_class) + wrapped_key})
        record['EncryptionKey'] = plistlib.UID(2)
    return plistlib.dumps({'$version': 100000, '$archiver': 'NSKeyedArchiver',
                           '$top': {'root': plistlib.UID(1)}, '$objects': objects},
                          fmt=plistlib.FMT_BINARY)


def build_backup(root, encrypted=True, password=PASSWORD, omit=None, dpic=64, iterations=64):
    """Write a backup folder the way a phone would, and return its path."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    source = Path(tempfile.mkdtemp())
    _accounts_db(source / 'Accounts3.sqlite')
    _contacts_db(source / 'AddressBook.sqlitedb')
    payload = [(backupdata.ACCOUNTS, (source / 'Accounts3.sqlite').read_bytes()),
               (backupdata.CONTACTS, (source / 'AddressBook.sqlitedb').read_bytes())]
    payload = [item for item in payload if item[0] != omit]

    index = sqlite3.connect(root / 'Manifest.db')
    index.execute('CREATE TABLE Files (fileID TEXT PRIMARY KEY, domain TEXT, relativePath TEXT, '
                  'flags INTEGER, file BLOB)')
    manifest = {'Version': '10.0', 'IsEncrypted': encrypted,
                'Lockdown': {'DeviceName': 'Test iPhone', 'ProductVersion': '17.2',
                             'BuildVersion': '21C62', 'ProductType': 'iPhone12,1'}}

    class_key = manifest_key = None
    keybag = None
    if encrypted:
        class_key = os.urandom(32)
        manifest_key = os.urandom(32)
        dpsl, salt = os.urandom(20), os.urandom(20)
        import hashlib
        round1 = hashlib.pbkdf2_hmac('sha256', password.encode(), dpsl, dpic, 32)
        kek = hashlib.pbkdf2_hmac('sha1', round1, salt, iterations, 32)
        keybag = (b'VERS' + struct.pack('>L', 4) + struct.pack('>L', 4)
                  + b'TYPE' + struct.pack('>L', 4) + struct.pack('>L', 1)
                  + b'UUID' + struct.pack('>L', 16) + os.urandom(16)
                  + b'WRAP' + struct.pack('>L', 4) + struct.pack('>L', 0)
                  + b'SALT' + struct.pack('>L', len(salt)) + salt
                  + b'ITER' + struct.pack('>L', 4) + struct.pack('>L', iterations)
                  + b'DPWT' + struct.pack('>L', 4) + struct.pack('>L', 1)
                  + b'DPIC' + struct.pack('>L', 4) + struct.pack('>L', dpic)
                  + b'DPSL' + struct.pack('>L', len(dpsl)) + dpsl
                  + b'UUID' + struct.pack('>L', 16) + os.urandom(16)
                  + b'CLAS' + struct.pack('>L', 4) + struct.pack('>L', 4)
                  + b'WRAP' + struct.pack('>L', 4) + struct.pack('>L', 2)
                  + b'KTYP' + struct.pack('>L', 4) + struct.pack('>L', 0)
                  + b'WPKY' + struct.pack('>L', 40) + crypto.key_wrap(kek, class_key))
        manifest['BackupKeyBag'] = keybag
        manifest['ManifestKey'] = struct.pack('<L', 4) + crypto.key_wrap(class_key, manifest_key)

    for (domain, relative_path), data in payload:
        file_id = os.urandom(20).hex()
        target = root / file_id[:2]
        target.mkdir(exist_ok=True)
        if encrypted:
            file_key = os.urandom(32)
            (target / file_id).write_bytes(
                crypto.cbc_encrypt(file_key, crypto.pkcs7_pad(data)))
            blob = _file_record(len(data), 4, crypto.key_wrap(class_key, file_key), relative_path)
        else:
            (target / file_id).write_bytes(data)
            blob = _file_record(len(data), 4, None, relative_path)
        index.execute('INSERT INTO Files VALUES (?,?,?,?,?)',
                      (file_id, domain, relative_path, 1, blob))
    index.commit()
    index.close()

    if encrypted:
        plain = (root / 'Manifest.db').read_bytes()
        (root / 'Manifest.db').write_bytes(
            crypto.cbc_encrypt(manifest_key, crypto.pkcs7_pad(plain)))
    with (root / 'Manifest.plist').open('wb') as handle:
        plistlib.dump(manifest, handle, fmt=plistlib.FMT_BINARY)
    return root


class TestCrypto(unittest.TestCase):
    def test_aes_matches_the_published_vectors(self):
        block = bytes.fromhex('00112233445566778899aabbccddeeff')
        cases = ((bytes(range(16)), '69c4e0d86a7b0430d8cdb78070b4c55a'),
                 (bytes(range(24)), 'dda97ca4864cdfe06eaf70a0ec0d7191'),
                 (bytes(range(32)), '8ea2b7ca516745bfeafc49904b496089'))
        for key, expected in cases:
            keys = crypto._expand_key(key)
            self.assertEqual(crypto.encrypt_block(keys, block).hex(), expected)
            self.assertEqual(crypto.decrypt_block(crypto._decrypt_schedule(keys),
                                                  bytes.fromhex(expected)), block)

    def test_cbc_matches_the_published_vector(self):
        key = bytes.fromhex('603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4')
        iv = bytes.fromhex('000102030405060708090a0b0c0d0e0f')
        cipher_text = bytes.fromhex('f58c4c04d6e5f1ba779eabfb5f7bfbd6'
                                    '9cfc4e967edb808d679f777bc6702c7d')
        plain = crypto.cbc_decrypt(key, cipher_text, iv)
        self.assertEqual(plain.hex(), '6bc1bee22e409f96e93d7e117393172a'
                                      'ae2d8a571e03ac9c9eb76fac45af8e51')

    def test_key_wrap_round_trip_and_integrity(self):
        kek = os.urandom(32)
        key = os.urandom(32)
        wrapped = crypto.key_wrap(kek, key)
        self.assertEqual(crypto.key_unwrap(kek, wrapped), key)
        with self.assertRaises(ValueError):
            crypto.key_unwrap(os.urandom(32), wrapped)

    def test_padding_is_checked(self):
        with self.assertRaises(ValueError):
            crypto.pkcs7_unpad(b'\x00' * 16)
        self.assertEqual(crypto.pkcs7_unpad(crypto.pkcs7_pad(b'abc')), b'abc')


class TestBackupReading(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_an_unencrypted_backup_gives_the_accounts_and_the_contacts(self):
        build_backup(self.root / 'plain', encrypted=False)
        result = backupdata.collect(self.root / 'plain')
        self.assertFalse(result['encrypted'])
        self.assertFalse(result['locked'])
        self.assertEqual([row['username'] for row in result['accounts']],
                         ['owner@gmail.com', 'owner@hotmail.com', 'owner@icloud.com'])
        self.assertEqual({row['type'] for row in result['accounts']},
                         {'Gmail', 'iCloud', 'Hotmail'})
        names = {row['name']: row for row in result['contacts']}
        self.assertEqual(sorted(names), ['Ahmed Hassan', 'Cairo Repair Shop', 'Mona Said'])
        self.assertEqual(names['Ahmed Hassan']['phones'], ['+20 100 000 0001', '+20 100 000 0002'])
        self.assertEqual(names['Ahmed Hassan']['emails'], ['ahmed@example.com'])
        self.assertEqual(names['Cairo Repair Shop']['emails'], ['shop@example.com'])
        self.assertEqual(result['missing'], [])
        self.assertEqual(result['counts']['accounts'], 3)

    def test_an_encrypted_backup_needs_the_password_and_says_so(self):
        build_backup(self.root / 'locked')
        result = backupdata.collect(self.root / 'locked')
        self.assertTrue(result['encrypted'])
        self.assertTrue(result['locked'])
        self.assertEqual(result['accounts'], [])
        self.assertEqual(result['contacts'], [])
        self.assertTrue(any('пароль' in note.lower() for note in result['notes']))

    def test_a_wrong_password_is_an_answer_not_a_crash(self):
        build_backup(self.root / 'locked')
        result = backupdata.collect(self.root / 'locked', password='wrong-password')
        self.assertTrue(result['locked'])
        self.assertTrue(any('не подошёл' in note for note in result['notes']))

    def test_the_password_opens_the_same_data_as_an_unencrypted_backup(self):
        build_backup(self.root / 'plain', encrypted=False)
        build_backup(self.root / 'locked')
        plain = backupdata.collect(self.root / 'plain')
        opened = backupdata.collect(self.root / 'locked', password=PASSWORD)
        self.assertFalse(opened['locked'])
        self.assertEqual(opened['accounts'], plain['accounts'])
        self.assertEqual(opened['contacts'], plain['contacts'])
        self.assertEqual(opened['device']['name'], 'Test iPhone')

    def test_a_missing_database_is_named_not_shown_as_an_empty_list(self):
        build_backup(self.root / 'noaddressbook', encrypted=False, omit=backupdata.CONTACTS)
        result = backupdata.collect(self.root / 'noaddressbook')
        self.assertEqual(len(result['accounts']), 3)
        self.assertEqual(result['contacts'], [])
        self.assertEqual([item['file'] for item in result['missing']],
                         ['Library/AddressBook/AddressBook.sqlitedb'])
        self.assertEqual(result['missing'][0]['reason'], 'absent')
        self.assertTrue(any('не пустой телефон' in note for note in result['notes']))

    def test_a_folder_that_is_not_a_backup_is_refused(self):
        empty = self.root / 'not-a-backup'
        empty.mkdir()
        with self.assertRaises(ValueError):
            backupdata.collect(empty)

    def test_the_parent_of_a_backup_is_accepted(self):
        build_backup(self.root / 'parent' / 'UDID', encrypted=False)
        result = backupdata.collect(self.root / 'parent')
        self.assertEqual(len(result['accounts']), 3)

    def test_the_answer_is_json_for_the_window(self):
        build_backup(self.root / 'plain', encrypted=False)
        json.loads(backupdata.to_json(backupdata.collect(self.root / 'plain')))


class TestReadOnly(unittest.TestCase):
    def test_the_module_cannot_reach_the_restore_path(self):
        source = (c.BASE / 'backupdata.py').read_text(encoding='utf-8')
        for name in ('launch_restore', 'standard_plan', 'make_plan', 'revalidate', 'subprocess'):
            self.assertNotIn(name, source, 'backupdata.py reaches %s' % name)

    def test_it_writes_only_inside_its_own_temporary_folder(self):
        source = (c.BASE / 'backupdata.py').read_text(encoding='utf-8')
        for line in source.splitlines():
            if 'write_bytes' in line or 'write_text' in line:
                self.assertIn('target', line, line.strip())
                self.assertIn('Manifest.db', source)


if __name__ == '__main__':
    unittest.main(verbosity=2)
