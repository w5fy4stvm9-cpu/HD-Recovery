"""The install path refuses more than it accepts, and every refusal has a name."""
import hashlib
import io
import tempfile
import unittest
from pathlib import Path

import selfupdate

GOOD = b'MZ fake installer bytes'
SUMS = hashlib.sha256(GOOD).hexdigest() + '  HDRecovery_Setup.exe\n'


def spool_ok(url, limit):
    return io.BytesIO(GOOD), hashlib.sha256(GOOD).hexdigest(), len(GOOD)


def spool_short(url, limit):
    return io.BytesIO(b'other'), hashlib.sha256(b'other').hexdigest(), 5


class TestStaging(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_a_verified_release_is_staged_with_a_marker(self):
        got = selfupdate.stage(self.root, 'v1.19.1', sums_reader=lambda tag: (SUMS, 'primary'),
                               spool=spool_ok)
        self.assertTrue(got['ok'])
        self.assertEqual(got['sha256'], hashlib.sha256(GOOD).hexdigest())
        staged = Path(got['path'])
        self.assertEqual(staged.read_bytes(), GOOD)
        data = selfupdate.pending(self.root)
        self.assertEqual(data['tag'], 'v1.19.1')
        self.assertEqual(data['signed_by'], 'primary')

    def test_a_release_whose_sums_do_not_verify_is_never_downloaded(self):
        called = []
        got = selfupdate.stage(self.root, 'v9.9.9',
                               sums_reader=lambda tag: (_ for _ in ()).throw(ValueError('bad signature')),
                               spool=lambda url, limit: called.append(url))
        self.assertFalse(got['ok'])
        self.assertEqual(got['reason'], 'not_verified')
        self.assertEqual(called, [])

    def test_a_release_whose_sums_name_no_installer_is_refused(self):
        got = selfupdate.stage(self.root, 'v9.9.9', sums_reader=lambda tag: ('00' * 32 + '  other.exe\n', 'primary'),
                               spool=spool_ok)
        self.assertFalse(got['ok'])
        self.assertEqual(got['reason'], 'no_asset_in_sums')

    def test_bytes_that_do_not_match_the_signed_digest_are_refused_and_not_kept(self):
        got = selfupdate.stage(self.root, 'v1.19.1', sums_reader=lambda tag: (SUMS, 'primary'),
                               spool=spool_short)
        self.assertFalse(got['ok'])
        self.assertEqual(got['reason'], 'digest_mismatch')
        self.assertFalse((selfupdate.update_dir(self.root) / selfupdate.ASSET).exists())
        self.assertIsNone(selfupdate.pending(self.root))

    def test_a_failed_download_leaves_nothing_behind(self):
        got = selfupdate.stage(self.root, 'v1.19.1', sums_reader=lambda tag: (SUMS, 'primary'),
                               spool=lambda url, limit: (_ for _ in ()).throw(OSError('offline')))
        self.assertFalse(got['ok'])
        self.assertEqual(got['reason'], 'download_failed')
        self.assertFalse((selfupdate.update_dir(self.root) / selfupdate.ASSET).exists())

    def test_a_staged_file_that_changed_is_not_offered_for_install(self):
        got = selfupdate.stage(self.root, 'v1.19.1', sums_reader=lambda tag: (SUMS, 'primary'),
                               spool=spool_ok)
        Path(got['path']).write_bytes(b'tampered')
        self.assertIsNone(selfupdate.pending(self.root))

    def test_clearing_removes_the_copy_and_the_marker(self):
        got = selfupdate.stage(self.root, 'v1.19.1', sums_reader=lambda tag: (SUMS, 'primary'),
                               spool=spool_ok)
        out = selfupdate.clear_pending(self.root)
        self.assertEqual(out['removed'], [got['path']])
        self.assertFalse(Path(got['path']).exists())
        self.assertIsNone(selfupdate.pending(self.root))


class TestInstalling(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_the_installer_runs_silently_after_the_pause(self):
        command = selfupdate.install_command(Path('C:/x/HDRecovery_Setup.exe'))
        self.assertIn('/VERYSILENT', command)
        self.assertIn('/SUPPRESSMSGBOXES', command)
        self.assertIn('/NORESTART', command)
        self.assertIn('ping -n 4', command)

    def test_nothing_is_launched_when_the_file_is_not_there(self):
        called = []
        got = selfupdate.launch(self.root / 'missing.exe', spawn=called.append)
        self.assertFalse(got['ok'])
        self.assertEqual(got['reason'], 'not_staged')
        self.assertEqual(called, [])

    def test_a_staged_file_is_launched_detached(self):
        path = self.root / 'HDRecovery_Setup.exe'
        path.write_bytes(GOOD)
        called = []
        got = selfupdate.launch(path, spawn=called.append)
        self.assertTrue(got['ok'])
        self.assertEqual(len(called), 1)
        self.assertIn(str(path), called[0])


if __name__ == '__main__':
    unittest.main()
