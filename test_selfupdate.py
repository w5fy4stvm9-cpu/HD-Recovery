"""The install path refuses more than it accepts, and every refusal has a name."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import selfupdate

GOOD = b'MZ fake installer bytes'
SUMS = hashlib.sha256(GOOD).hexdigest() + '  HDRecovery_Setup.exe\n'


def writer(body, digest=None, fail_after=None, calls=None):
    """A downloader with the real one's contract: it writes into the part file it is given,
    continues from what is already there, and reports the bytes it has."""
    def download(url, path, limit, report=None):
        path = Path(path)
        if calls is not None:
            calls.append({'url': url, 'have': path.stat().st_size if path.is_file() else 0})
        start = path.stat().st_size if path.is_file() else 0
        if report:
            report('download', start, len(body), resumed_from=start)
        if fail_after is not None:
            with open(path, 'ab' if start else 'wb') as out:
                out.write(body[start:start + fail_after])
            raise OSError('connection reset by peer')
        with open(path, 'ab' if start else 'wb') as out:
            out.write(body[start:])
        if report:
            report('download', len(body), len(body), resumed_from=start)
        return {'bytes': len(body), 'resumed_from': start,
                'sha256': digest or hashlib.sha256(body).hexdigest()}
    return download


class TestStaging(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_a_verified_release_is_staged_with_a_marker(self):
        got = selfupdate.stage(self.root, 'v1.19.1', sums_reader=lambda tag: (SUMS, 'primary'),
                               downloader=writer(GOOD))
        self.assertTrue(got['ok'])
        self.assertEqual(got['sha256'], hashlib.sha256(GOOD).hexdigest())
        staged = Path(got['path'])
        self.assertEqual(staged.read_bytes(), GOOD)
        data = selfupdate.pending(self.root)
        self.assertEqual(data['tag'], 'v1.19.1')
        self.assertEqual(data['signed_by'], 'primary')
        self.assertFalse((selfupdate.update_dir(self.root) / (selfupdate.ASSET + '.part')).exists())

    def test_a_release_whose_sums_do_not_verify_is_never_downloaded(self):
        called = []
        got = selfupdate.stage(self.root, 'v9.9.9',
                               sums_reader=lambda tag: (_ for _ in ()).throw(ValueError('bad signature')),
                               downloader=writer(GOOD, calls=called))
        self.assertFalse(got['ok'])
        self.assertEqual(got['reason'], 'not_verified')
        self.assertEqual(called, [])

    def test_a_release_whose_sums_name_no_installer_is_refused(self):
        got = selfupdate.stage(self.root, 'v9.9.9', sums_reader=lambda tag: ('00' * 32 + '  other.exe\n', 'primary'),
                               downloader=writer(GOOD))
        self.assertFalse(got['ok'])
        self.assertEqual(got['reason'], 'no_asset_in_sums')

    def test_bytes_that_do_not_match_the_signed_digest_are_refused_and_not_kept(self):
        got = selfupdate.stage(self.root, 'v1.19.1', sums_reader=lambda tag: (SUMS, 'primary'),
                               downloader=writer(b'other'))
        self.assertFalse(got['ok'])
        self.assertEqual(got['reason'], 'digest_mismatch')
        self.assertFalse((selfupdate.update_dir(self.root) / selfupdate.ASSET).exists())
        self.assertFalse((selfupdate.update_dir(self.root) / (selfupdate.ASSET + '.part')).exists())
        self.assertIsNone(selfupdate.pending(self.root))

    def test_a_failed_download_stages_nothing_and_keeps_the_bytes_it_received(self):
        # The bytes are the whole point of the retry: they are what the next attempt continues
        # from. Nothing is staged, so a half file can never be installed.
        got = selfupdate.stage(self.root, 'v1.19.1', sums_reader=lambda tag: (SUMS, 'primary'),
                               downloader=writer(GOOD, fail_after=8))
        self.assertFalse(got['ok'])
        # A refused connection names its kind now, not the one word that covered every failure.
        self.assertEqual(got['reason'], 'download_offline')
        self.assertIn('connection reset', got['detail'])
        self.assertFalse((selfupdate.update_dir(self.root) / selfupdate.ASSET).exists())
        part = selfupdate.update_dir(self.root) / (selfupdate.ASSET + '.part')
        self.assertEqual(part.read_bytes(), GOOD[:8])
        self.assertIsNone(selfupdate.pending(self.root))

    def test_the_next_attempt_continues_from_the_part_it_left(self):
        first = selfupdate.stage(self.root, 'v1.19.1', sums_reader=lambda tag: (SUMS, 'primary'),
                                 downloader=writer(GOOD, fail_after=8))
        self.assertFalse(first['ok'])
        calls = []
        second = selfupdate.stage(self.root, 'v1.19.1', sums_reader=lambda tag: (SUMS, 'primary'),
                                  downloader=writer(GOOD, calls=calls))
        self.assertTrue(second['ok'])
        self.assertEqual(second['resumed_from'], 8)
        self.assertEqual(calls[0]['have'], 8)
        self.assertEqual(Path(second['path']).read_bytes(), GOOD)

    def test_a_part_left_by_another_release_is_not_continued(self):
        selfupdate.stage(self.root, 'v1.19.1', sums_reader=lambda tag: (SUMS, 'primary'),
                         downloader=writer(GOOD, fail_after=8))
        calls = []
        got = selfupdate.stage(self.root, 'v1.20.0', sums_reader=lambda tag: (SUMS, 'primary'),
                               downloader=writer(GOOD, calls=calls))
        self.assertTrue(got['ok'])
        self.assertEqual(calls[0]['have'], 0)
        self.assertEqual(got['resumed_from'], 0)

    def test_a_digest_mismatch_after_a_resume_gets_one_clean_fetch(self):
        # A part file spliced from two builds hashes to neither. Before the release is refused,
        # the whole file is fetched once from zero.
        selfupdate.stage(self.root, 'v1.19.1', sums_reader=lambda tag: (SUMS, 'primary'),
                         downloader=writer(GOOD, fail_after=8))
        calls = []

        def wrong_when_resumed(url, path, limit, report=None):
            have = Path(path).stat().st_size if Path(path).is_file() else 0
            calls.append(have)
            Path(path).write_bytes(GOOD)
            digest = '0' * 64 if have else hashlib.sha256(GOOD).hexdigest()
            return {'bytes': len(GOOD), 'resumed_from': have, 'sha256': digest}

        got = selfupdate.stage(self.root, 'v1.19.1', sums_reader=lambda tag: (SUMS, 'primary'),
                               downloader=wrong_when_resumed)
        self.assertTrue(got['ok'])
        self.assertEqual(calls, [8, 0])
        self.assertEqual(Path(got['path']).read_bytes(), GOOD)

    def test_the_progress_is_reported_with_the_phase_and_the_bytes(self):
        seen = []
        selfupdate.stage(self.root, 'v1.19.1', sums_reader=lambda tag: (SUMS, 'primary'),
                         downloader=writer(GOOD), progress=seen.append)
        phases = [item['phase'] for item in seen]
        self.assertEqual(phases[0], 'sums')
        self.assertIn('download', phases)
        self.assertEqual(phases[-1], 'verify')
        downloads = [item for item in seen if item['phase'] == 'download']
        self.assertEqual(downloads[-1]['done'], len(GOOD))
        self.assertEqual(downloads[-1]['total'], len(GOOD))

    def test_a_staged_file_that_changed_is_not_offered_for_install(self):
        got = selfupdate.stage(self.root, 'v1.19.1', sums_reader=lambda tag: (SUMS, 'primary'),
                               downloader=writer(GOOD))
        Path(got['path']).write_bytes(b'tampered')
        self.assertIsNone(selfupdate.pending(self.root))

    def test_clearing_removes_the_copy_the_marker_and_the_part(self):
        got = selfupdate.stage(self.root, 'v1.19.1', sums_reader=lambda tag: (SUMS, 'primary'),
                               downloader=writer(GOOD))
        part = selfupdate.update_dir(self.root) / (selfupdate.ASSET + '.part')
        part.write_bytes(b'half')
        out = selfupdate.clear_pending(self.root)
        self.assertEqual(out['removed'], [got['path']])
        self.assertFalse(Path(got['path']).exists())
        self.assertFalse(part.exists())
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
