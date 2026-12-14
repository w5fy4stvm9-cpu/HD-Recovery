"""The automatic half of the acceptance checklist must be able to fail."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import acceptance as a
import core


def write(folder, name, data):
    path = Path(folder) / name
    path.write_bytes(data if isinstance(data, bytes) else data.encode('utf-8'))
    return path


class Release(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.folder = Path(self.dir.name)

    def good_release(self, version=None):
        version = version or core.VERSION
        write(self.folder, 'HDRecovery.exe', b'app-bytes')
        write(self.folder, 'HDRecovery_Setup.exe', b'setup-bytes')
        sums = ''
        for name in ('HDRecovery.exe', 'HDRecovery_Setup.exe'):
            digest = hashlib.sha256((self.folder / name).read_bytes()).hexdigest()
            sums += digest + '  ' + name + '\n'
        write(self.folder, 'SHA256SUMS.txt', sums)
        write(self.folder, 'self-test.json',
              json.dumps({'ok': True, 'frozen': True, 'platform': 'nt', 'version': version,
                          'checks': {'cryptex_mib': 6733}}))
        return sums

    def test_a_good_release_passes_every_automatic_check(self):
        self.good_release()
        for name, ok, detail in a.run(self.folder, core.VERSION):
            self.assertTrue(ok, name + ': ' + detail)

    def test_a_tampered_installer_fails_the_sums_check(self):
        self.good_release()
        write(self.folder, 'HDRecovery_Setup.exe', b'tampered')
        name, ok, detail = a.check_sums(self.folder)
        self.assertFalse(ok)
        self.assertIn('does not match its hash', detail)

    def test_a_listed_file_that_is_not_there_fails(self):
        self.good_release()
        (self.folder / 'HDRecovery.exe').unlink()
        name, ok, detail = a.check_sums(self.folder)
        self.assertFalse(ok)
        self.assertIn('not in the folder', detail)

    def test_a_sums_file_without_the_installer_fails(self):
        self.good_release()
        write(self.folder, 'SHA256SUMS.txt', 'a' * 64 + '  HDRecovery.exe\n')
        name, ok, detail = a.check_sums(self.folder)
        self.assertFalse(ok)
        self.assertIn('HDRecovery_Setup.exe is not listed', detail)

    def test_a_missing_self_test_is_a_failure_not_a_skip(self):
        self.good_release()
        (self.folder / 'self-test.json').unlink()
        name, ok, detail = a.check_self_test(self.folder, core.VERSION)
        self.assertFalse(ok)
        self.assertIn('missing', detail)

    def test_a_self_test_from_another_version_fails(self):
        self.good_release(version='1.0.0')
        name, ok, detail = a.check_self_test(self.folder, core.VERSION)
        self.assertFalse(ok)
        self.assertIn('version is', detail)

    def test_an_unfrozen_self_test_fails(self):
        self.good_release()
        write(self.folder, 'self-test.json',
              json.dumps({'ok': True, 'frozen': False, 'platform': 'nt', 'version': core.VERSION,
                          'checks': {'cryptex_mib': 6733}}))
        name, ok, detail = a.check_self_test(self.folder, core.VERSION)
        self.assertFalse(ok)
        self.assertIn('frozen', detail)


class Checklist(unittest.TestCase):
    def test_the_human_list_is_what_the_file_still_leaves_open(self):
        items = a.human_items()
        self.assertGreaterEqual(len(items), 10)
        self.assertTrue(all(not item.startswith('[') for item in items))

    def test_the_interface_check_passes_on_this_tree(self):
        name, ok, detail = a.check_interface()
        self.assertTrue(ok, detail)

    def test_the_languages_are_complete_on_this_tree(self):
        name, ok, detail = a.check_languages()
        self.assertTrue(ok, detail)
