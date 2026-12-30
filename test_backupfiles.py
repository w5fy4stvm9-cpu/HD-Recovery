"""The backup file browser: the whole file table, and taking files out of it.

Every backup here is built by this file: a Manifest.plist, a Manifest.db with the Files table
Apple writes, and the hashed file blobs beside it. Nothing comes from a customer's phone, and
nothing here is encrypted, because the encrypted path is already covered by test_backupdata
against a real keybag; what is new here is the listing and the extraction.
"""
import plistlib
import sqlite3
import tempfile
import unittest
from pathlib import Path

import backupdata
import backupfiles


def _blob(size):
    """The NSKeyedArchiver row Apple stores in Files.file, carrying only what we read."""
    return plistlib.dumps({'$archiver': 'NSKeyedArchiver', '$version': 100000,
                           '$top': {'root': plistlib.UID(1)},
                           '$objects': ['$null', {'Size': size}]},
                          fmt=plistlib.FMT_BINARY)


def build_backup(folder, files):
    """A backup folder with the given (domain, relativePath, bytes) rows."""
    root = Path(folder)
    root.mkdir(parents=True, exist_ok=True)
    root.joinpath('Manifest.plist').write_bytes(plistlib.dumps({
        'IsEncrypted': False, 'Version': '10.0',
        'Lockdown': {'DeviceName': 'iPhone', 'ProductVersion': '16.7.10',
                     'BuildVersion': '20H350', 'ProductType': 'iPhone10,3'}}))
    connection = sqlite3.connect(root / 'Manifest.db')
    connection.execute('CREATE TABLE Files (fileID TEXT, domain TEXT, relativePath TEXT, '
                       'flags INTEGER, file BLOB)')
    for domain, relative, data in files:
        file_id = (domain + '-' + relative).encode('utf-8').hex()[:40]
        (root / file_id[:2]).mkdir(exist_ok=True)
        (root / file_id[:2] / file_id).write_bytes(data)
        connection.execute('INSERT INTO Files VALUES (?,?,?,?,?)',
                           (file_id, domain, relative, 1, _blob(len(data))))
    connection.execute('INSERT INTO Files VALUES (?,?,?,?,?)',
                       ('0' * 40, 'HomeDomain', 'Library', 2, _blob(0)))
    connection.commit()
    connection.close()
    return root


class Listing(unittest.TestCase):
    def setUp(self):
        self.folder = build_backup(tempfile.mkdtemp(), [
            ('CameraRollDomain', 'Media/DCIM/100APPLE/IMG_0001.JPG', b'jpeg-bytes'),
            ('HomeDomain', 'Library/SMS/sms.db', b'database'),
        ])
        self.backup = backupfiles.open_backup(self.folder)

    def test_rows_carry_domain_path_and_size(self):
        rows = backupfiles.rows(self.backup)
        self.assertEqual(len(rows), 3)
        photo = [r for r in rows if r['path'].endswith('IMG_0001.JPG')][0]
        self.assertEqual(photo['size'], len(b'jpeg-bytes'))
        self.assertFalse(photo['dir'])
        self.assertTrue([r for r in rows if r['path'] == 'Library'][0]['dir'])

    def test_a_query_narrows_the_table(self):
        rows = backupfiles.rows(self.backup, query='IMG_')
        self.assertEqual([r['path'] for r in rows], ['Media/DCIM/100APPLE/IMG_0001.JPG'])

    def test_domains_are_counted(self):
        found = {row['domain']: row['files'] for row in backupfiles.domains(self.backup)}
        self.assertEqual(found['HomeDomain'], 2)
        self.assertEqual(found['CameraRollDomain'], 1)

    def test_extract_writes_the_tree_and_the_bytes(self):
        dest = Path(tempfile.mkdtemp())
        result = backupfiles.extract(self.backup, dest)
        self.assertEqual(result['count'], 2)
        self.assertEqual(result['bytes'], len(b'jpeg-bytes') + len(b'database'))
        written = dest / 'CameraRollDomain/Media/DCIM/100APPLE/IMG_0001.JPG'
        self.assertEqual(written.read_bytes(), b'jpeg-bytes')

    def test_a_row_cannot_write_outside_the_destination(self):
        folder = build_backup(tempfile.mkdtemp(), [('HomeDomain', '../../escape.txt', b'no')])
        dest = Path(tempfile.mkdtemp())
        backupfiles.extract(backupfiles.open_backup(folder), dest)
        self.assertFalse((dest.parent.parent / 'escape.txt').exists())
        self.assertTrue(list(dest.rglob('escape.txt')))

    def test_an_encrypted_backup_without_a_password_is_refused(self):
        folder = build_backup(tempfile.mkdtemp(), [('HomeDomain', 'a.txt', b'a')])
        manifest = plistlib.loads((folder / 'Manifest.plist').read_bytes())
        manifest['IsEncrypted'] = True
        (folder / 'Manifest.plist').write_bytes(plistlib.dumps(manifest))
        with self.assertRaises(ValueError) as caught:
            backupfiles.open_backup(folder)
        told = str(caught.exception).lower()
        self.assertTrue('пароль' in told or 'password' in told,
                        'the refusal must name the password it needs: %r' % told)

    def test_nothing_selected_is_not_a_silent_success(self):
        dest = Path(tempfile.mkdtemp())
        with self.assertRaises(ValueError):
            backupfiles.extract(self.backup, dest, query='nothing-matches-this')


if __name__ == '__main__':
    unittest.main()
