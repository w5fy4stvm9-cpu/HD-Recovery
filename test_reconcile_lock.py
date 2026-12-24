"""The lock against the payload: a mirror update is accepted, everything else still stops the run.

The rule this file holds: a newer version of a pinned package is not a defect, so the run accepts
it and records it. A package that disappears, a version that goes backwards, or a package that
owns a shipped DLL without being pinned are defects, and they still fail the run.
"""
import subprocess
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent
SCRIPT = BASE / 'tools' / 'reconcile_lock.sh'


def run(lock_lines, owner_lines, write=False):
    with tempfile.TemporaryDirectory() as tmp:
        lock = Path(tmp) / 'packages.lock'
        owners = Path(tmp) / 'owners.sorted'
        lock.write_text('\n'.join(lock_lines) + '\n', encoding='utf-8')
        owners.write_text('\n'.join(owner_lines) + '\n', encoding='utf-8')
        args = ['bash', str(SCRIPT), str(lock), str(owners)] + (['--write'] if write else [])
        done = subprocess.run(args, capture_output=True, text=True)
        return done.returncode, done.stdout + done.stderr, lock.read_text(encoding='utf-8')


LOCK = ['mingw-w64-ucrt-x86_64-nghttp2 1.71.0-1', 'mingw-w64-ucrt-x86_64-zlib 1.4-3']


class Accepted(unittest.TestCase):
    def test_a_newer_version_is_accepted_and_written_back(self):
        code, out, text = run(LOCK, ['mingw-w64-ucrt-x86_64-nghttp2 1.72.0-1',
                                     'mingw-w64-ucrt-x86_64-zlib 1.4-3'], write=True)
        self.assertEqual(code, 0, out)
        self.assertIn('accepted and recorded', out)
        self.assertIn('mingw-w64-ucrt-x86_64-nghttp2 1.72.0-1', text)
        self.assertIn('mingw-w64-ucrt-x86_64-zlib 1.4-3', text)
        self.assertNotIn('1.71.0-1', text)

    def test_a_patch_release_is_newer_and_a_negative_pkgrel_is_older(self):
        code, out, text = run(['pkg 1.26.0-3'], ['pkg 1.27.0-1'], write=True)
        self.assertEqual(code, 0, out)
        self.assertIn('pkg 1.27.0-1', text)

    def test_without_write_the_lock_is_left_alone(self):
        code, out, text = run(LOCK, ['mingw-w64-ucrt-x86_64-nghttp2 1.72.0-1',
                                     'mingw-w64-ucrt-x86_64-zlib 1.4-3'])
        self.assertEqual(code, 0, out)
        self.assertIn('1.71.0-1', text)
        self.assertIn('would now pin', out)

    def test_a_matching_payload_says_so_and_changes_nothing(self):
        code, out, text = run(LOCK, LOCK)
        self.assertEqual(code, 0, out)
        self.assertIn('matches engine/packages.lock exactly', out)
        self.assertEqual(text.strip().splitlines(), LOCK)


class StillFatal(unittest.TestCase):
    def test_a_package_that_disappears_fails(self):
        code, out, _text = run(LOCK, ['mingw-w64-ucrt-x86_64-zlib 1.4-3'], write=True)
        self.assertEqual(code, 1)
        self.assertIn('no longer carries it', out)

    def test_a_version_going_backwards_fails(self):
        code, out, _text = run(LOCK, ['mingw-w64-ucrt-x86_64-nghttp2 1.70.0-1',
                                      'mingw-w64-ucrt-x86_64-zlib 1.4-3'], write=True)
        self.assertEqual(code, 1)
        self.assertIn('goes backwards', out)

    def test_an_unpinned_package_in_the_payload_fails(self):
        code, out, _text = run(LOCK, LOCK + ['mingw-w64-ucrt-x86_64-newdep 2.0-1'], write=True)
        self.assertEqual(code, 1)
        self.assertIn('is not in the lock', out)

    def test_an_empty_lock_fails(self):
        code, out, _text = run([], LOCK)
        self.assertEqual(code, 1)
        self.assertIn('missing or empty', out)

    def test_nothing_traced_from_the_payload_fails(self):
        code, out, _text = run(LOCK, [])
        self.assertEqual(code, 1)
        self.assertIn('nothing to reconcile', out)


class Shape(unittest.TestCase):
    def test_the_lock_stays_sorted_and_unique_after_a_write(self):
        lock = ['zlib 1.4-3', 'aaa 1.0-1']
        code, out, text = run(lock, ['zlib 1.5-1', 'aaa 1.0-1'], write=True)
        self.assertEqual(code, 0, out)
        lines = [line for line in text.strip().splitlines() if line]
        self.assertEqual(lines, sorted(lines))
        self.assertEqual(len(lines), len(set(lines)))

    def test_the_script_does_not_touch_a_hash_or_a_signature(self):
        text = SCRIPT.read_text(encoding='utf-8')
        for forbidden in ('minisign', 'sha256sum', 'SHA256SUMS'):
            self.assertNotIn(forbidden, text)


if __name__ == '__main__':
    unittest.main()
