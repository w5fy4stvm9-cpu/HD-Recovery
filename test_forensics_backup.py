"""Stage two: reading a backup that already exists, and the five things that can be wrong with it.

The backup in these tests is built the way a phone builds one - the same synthetic folder
`test_backupdata` uses, with a real keybag, real RFC 3394 wrapping and real AES-CBC - so the
encrypted path is exercised end to end rather than mocked. What is asserted is what the reader
says: which state each broken backup reads as, that the password never lands in the evidence,
and that the folder it read is exactly as it found it.
"""
import hashlib
import os
import plistlib
import tempfile
import unittest
from pathlib import Path

import forensics
import forensics.backup as backup
import forensics.model as model
import forensics.timeline as timeline

from test_backupdata import PASSWORD, build_backup
from test_forensics_collect import healthy, operator, runner

ACCOUNTS = ('HomeDomain', 'Library/Accounts/Accounts3.sqlite')
CONTACTS = ('HomeDomain', 'Library/AddressBook/AddressBook.sqlitedb')


def finished(root, ios='17.2', state='finished', write_status=True, write_info=True):
    """The two property lists a finished backup carries, which `build_backup` does not write."""
    root = Path(root)
    if write_status:
        with (root / 'Status.plist').open('wb') as handle:
            plistlib.dump({'SnapshotState': state, 'IsFullBackup': True,
                           'UUID': 'D8A0C1F2-0000-0000-0000-000000000000',
                           'Date': '2026-12-29T20:00:00Z'}, handle)
    if write_info:
        with (root / 'Info.plist').open('wb') as handle:
            plistlib.dump({'Device Name': 'Hamedo iPhone', 'Product Type': 'iPhone13,2',
                           'Product Version': ios, 'Build Version': '21C62',
                           'Serial Number': 'F17ABCD12345',
                           'Last Backup Date': '2026-12-29T20:00:00Z'}, handle)
    return root


class Base(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / 'backup'
        self.out = self.root / 'evidence'
        self.out.mkdir()

    def request(self, **kwargs):
        return forensics.BackupRequest(path=str(self.source), **kwargs)

    def read(self, **kwargs):
        return forensics.snapshot_backup(self.request(**kwargs), self.out, operator())


class TestReadBackup(Base):

    def test_an_unencrypted_backup_is_listed_and_a_file_is_pulled_out(self):
        build_backup(self.source, encrypted=False)
        finished(self.source)
        result = self.read(files=(ACCOUNTS,), reason='account list for the case')
        section = result['evidence'].section('backup')
        self.assertEqual(section.state, model.COLLECTED)
        self.assertEqual(result['status'], 'complete')
        self.assertEqual(section.table.rows[0][0], 'HomeDomain')
        self.assertEqual(section.table.rows[0][1], 'Library/Accounts/Accounts3.sqlite')
        artifact = [a for a in result['evidence'].artifacts if a.kind == 'backup-file'][0]
        data = (self.out / artifact.path).read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), artifact.sha256)
        self.assertGreater(len(data), 0)
        self.assertIn('account list for the case', ' '.join(section.notes))

    def test_an_encrypted_backup_is_decrypted_with_its_password(self):
        build_backup(self.source, encrypted=True, password=PASSWORD)
        finished(self.source)
        result = self.read(password=PASSWORD, files=(ACCOUNTS, CONTACTS))
        section = result['evidence'].section('backup')
        self.assertEqual(section.state, model.COLLECTED)
        self.assertEqual(len([r for r in section.table.rows if len(str(r[3])) == 64]), 2)

    def test_the_pulled_file_is_the_file_that_was_in_the_backup(self):
        build_backup(self.source, encrypted=False)
        finished(self.source)
        result = self.read(files=(CONTACTS,))
        artifact = [a for a in result['evidence'].artifacts if a.kind == 'backup-file'][0]
        pulled = (self.out / artifact.path).read_bytes()
        found = [p for p in self.source.rglob('*') if p.is_file() and p.read_bytes() == pulled]
        self.assertTrue(found, 'the pulled file is not one of the backup files')

    def test_the_password_is_never_written_into_the_evidence(self):
        build_backup(self.source, encrypted=True, password=PASSWORD)
        finished(self.source)
        self.read(password=PASSWORD, files=(ACCOUNTS,))
        needle = PASSWORD.encode()
        for path in self.out.rglob('*'):
            if path.is_file():
                self.assertNotIn(needle, path.read_bytes(), str(path))

    def test_the_backup_folder_is_not_touched(self):
        build_backup(self.source, encrypted=True, password=PASSWORD)
        finished(self.source)
        before = {str(p.relative_to(self.source)): (p.stat().st_size, p.stat().st_mtime_ns)
                  for p in self.source.rglob('*') if p.is_file()}
        self.read(password=PASSWORD, files=(ACCOUNTS,))
        after = {str(p.relative_to(self.source)): (p.stat().st_size, p.stat().st_mtime_ns)
                 for p in self.source.rglob('*') if p.is_file()}
        self.assertEqual(before, after)

    def test_a_file_the_index_lists_and_the_folder_does_not_is_its_own_row(self):
        build_backup(self.source, encrypted=False)
        finished(self.source)
        result = self.read(files=(('HomeDomain', 'Library/NoSuchFile.plist'),))
        section = result['evidence'].section('backup')
        self.assertEqual(section.table.rows[0][3], 'file-absent')
        self.assertEqual(len([a for a in result['evidence'].artifacts
                              if a.kind == 'backup-file']), 0)


class TestBrokenBackups(Base):

    def _state(self, **kwargs):
        result = self.read(**kwargs)
        section = result['evidence'].section('backup')
        return result, section

    def test_a_folder_that_is_not_a_backup(self):
        result, section = self._state()
        self.assertEqual(section.state, model.NOT_COLLECTED)
        self.assertEqual(section.reason, 'backup-not-found')
        self.assertEqual(result['status'], 'partial')

    def test_a_backup_that_was_never_finished(self):
        build_backup(self.source, encrypted=False)
        finished(self.source, write_status=False)
        result, section = self._state()
        self.assertEqual(section.reason, 'backup-incomplete')
        self.assertEqual(result['status'], 'partial')

    def test_a_backup_whose_state_is_not_finished(self):
        build_backup(self.source, encrypted=False)
        finished(self.source, state='new')
        result, section = self._state()
        self.assertEqual(section.reason, 'backup-incomplete')

    def test_a_backup_from_a_newer_ios_is_not_available_here(self):
        build_backup(self.source, encrypted=False)
        finished(self.source, ios='28.0')
        result, section = self._state()
        self.assertEqual(section.state, model.NOT_AVAILABLE)
        self.assertEqual(section.reason, 'backup-newer-version')
        self.assertIn('28.0', ' '.join(section.notes))

    def test_an_encrypted_backup_with_no_password(self):
        build_backup(self.source, encrypted=True, password=PASSWORD)
        finished(self.source)
        result, section = self._state()
        self.assertEqual(section.reason, 'backup-encrypted-no-password')
        self.assertEqual(result['status'], 'partial')

    def test_a_wrong_password_is_its_own_answer(self):
        build_backup(self.source, encrypted=True, password=PASSWORD)
        finished(self.source)
        result, section = self._state(password='not-the-password')
        self.assertEqual(section.reason, 'backup-wrong-password')

    def test_an_index_that_does_not_match_the_folder(self):
        build_backup(self.source, encrypted=False)
        finished(self.source)
        victim = [p for p in self.source.iterdir() if p.is_dir()][0]
        for item in victim.iterdir():
            item.unlink()
        result, section = self._state()
        self.assertEqual(section.reason, 'backup-manifest-mismatch')
        self.assertIn('not in the folder', ' '.join(section.notes))


class TestIndexOnDisk(Base):
    """Where the decrypted index lives: memory when the runtime can, a temp folder when it cannot."""

    def test_the_index_stays_in_memory_when_the_runtime_can_deserialize(self):
        import unittest.mock as mock
        import backupdata

        class Fake:
            deserialized = False

            def deserialize(self, blob):
                Fake.deserialized = True

            def close(self):
                pass

        build_backup(self.source, encrypted=True, password=PASSWORD)
        finished(self.source)
        bag = backupdata.Backup(self.source)
        with mock.patch.object(backupdata, 'MEMORY_INDEX', True), \
                mock.patch.object(backupdata.sqlite3, 'connect', return_value=Fake()):
            database = bag._memory_index(b'not really a database')
        self.assertIsNotNone(database)
        self.assertTrue(Fake.deserialized)
        self.assertTrue(bag.index_in_memory)

    def test_a_runtime_without_deserialize_falls_back_to_none(self):
        import unittest.mock as mock
        import backupdata
        build_backup(self.source, encrypted=True, password=PASSWORD)
        finished(self.source)
        bag = backupdata.Backup(self.source)
        with mock.patch.object(backupdata, 'MEMORY_INDEX', False):
            self.assertIsNone(bag._memory_index(b'anything'))
        self.assertFalse(bag.index_in_memory)

    def test_the_report_says_which_of_the_two_happened(self):
        import backupdata
        build_backup(self.source, encrypted=True, password=PASSWORD)
        finished(self.source)
        result = self.read(password=PASSWORD, files=(ACCOUNTS,))
        section = result['evidence'].section('backup')
        field = [f for f in section.fields if f.name == 'index_in_memory'][0]
        expected = 'yes' if backupdata.MEMORY_INDEX else 'no'
        self.assertEqual(field.value, expected)
        text = Path(result['report']).read_text(encoding='utf-8')
        if not backupdata.MEMORY_INDEX:
            self.assertIn('temporary folder', text)
            self.assertIn('Index decrypted in memory', text)


class TestGateAndReport(Base):

    def test_a_backup_read_without_the_ownership_confirmation_is_refused(self):
        build_backup(self.source, encrypted=False)
        finished(self.source)
        with self.assertRaises(forensics.ConsentError):
            forensics.snapshot_backup(self.request(), self.out, model.Operator(name='Hamedo'))
        self.assertFalse((self.out / 'manifest.json').exists())

    def test_the_report_says_which_backup_state_it_was(self):
        build_backup(self.source, encrypted=True, password=PASSWORD)
        finished(self.source)
        result = self.read()
        text = Path(result['report']).read_text(encoding='utf-8')
        self.assertIn('the backup is encrypted and no password was given', text)
        self.assertIn('This snapshot is PARTIAL', text)

    def test_a_backup_only_run_says_the_device_sections_were_not_asked_for(self):
        build_backup(self.source, encrypted=False)
        finished(self.source)
        result = self.read()
        text = Path(result['report']).read_text(encoding='utf-8')
        self.assertIn('this run read a backup, not a device', text)

    def test_stage_one_and_two_land_in_one_manifest(self):
        build_backup(self.source, encrypted=False)
        finished(self.source)
        result = forensics.snapshot('.', self.out, operator(), runner=runner(healthy()),
                                    backup_request=self.request(files=(ACCOUNTS,)))
        kinds = {a.kind for a in result['evidence'].artifacts}
        self.assertIn('raw', kinds)
        self.assertIn('backup-file', kinds)
        import forensics.manifest as manifest
        ok, rows = manifest.verify(str(self.out))
        self.assertTrue(ok)
        self.assertEqual(len(rows), len(result['evidence'].artifacts))


class TestStages(Base):

    def test_stage_three_orders_what_stage_one_and_two_collected(self):
        build_backup(self.source, encrypted=False)
        finished(self.source)
        result = self.read(files=(ACCOUNTS,))
        import json
        timeline_json = json.loads((self.out / 'timeline.json').read_text(encoding='utf-8'))
        kinds = [event['kind'] for event in timeline_json['events']]
        self.assertIn('collection-start', kinds)
        self.assertIn('artifact', kinds)
        self.assertIn('collection-finish', kinds)
        self.assertEqual(timeline_json['about'], 'a timeline of files, not of messages or events')
        self.assertFalse(timeline_json['content_parsing']['enabled'])
        self.assertEqual(timeline.STAGE, 3)

    def test_the_request_shape_is_what_stage_two_implements(self):
        request = backup.BackupRequest(path='x', files=(ACCOUNTS,), reason='why')
        self.assertEqual(request.files[0][0], 'HomeDomain')
        self.assertEqual(backup.STAGE, 2)


if __name__ == '__main__':
    unittest.main()
