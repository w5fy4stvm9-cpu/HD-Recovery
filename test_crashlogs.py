"""The crash-report pull: what it copies, what it calls each file, and what it will not claim.

The phone is replaced by a stub command, so these tests are about the module's own judgement:
a refused service is not an empty folder, a pull that returns nothing is not a success, and
the sysdiagnose sentence says what the phone has to do rather than promising the app can do it.
"""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import crashlogs


def _write(folder, name, data=b'x'):
    path = Path(folder) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


class Classify(unittest.TestCase):
    def test_four_kinds(self):
        self.assertEqual(crashlogs.classify('sysdiagnose_2026.12.27.tar.gz'), 'sysdiagnose')
        self.assertEqual(crashlogs.classify('panic-full-2026-12-27.ips'), 'panic')
        self.assertEqual(crashlogs.classify('JetsamEvent-2026-12-27.ips'), 'crash')
        self.assertEqual(crashlogs.classify('com.apple.x.plist.synced'), 'crash')
        self.assertEqual(crashlogs.classify('notes.txt'), 'other')


class Pull(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / 'deps/bin').mkdir(parents=True)

    def _pull(self, files, rc=0, out=''):
        def fake_command(args, env=None, timeout=60):
            folder = Path(args[-1])
            for name in files:
                _write(folder, name, b'y' * 10)
            return rc, out
        with mock.patch.object(crashlogs.x, 'normal_id', return_value='udid'), \
             mock.patch.object(crashlogs.x, 'tool', return_value=self.root / 'deps/bin/idevicecrashreport.exe'), \
             mock.patch.object(crashlogs.c, 'command', side_effect=fake_command):
            return crashlogs.pull(self.root)

    def test_a_pull_lists_every_kind_and_counts_them(self):
        result = self._pull(['panic-full-1.ips', 'JetsamEvent-2.ips',
                             'sysdiagnose_2026.12.27.tar.gz'])
        self.assertEqual(result['count'], 3)
        self.assertEqual(result['counts']['panic'], 1)
        self.assertEqual(result['counts']['crash'], 1)
        self.assertEqual(result['counts']['sysdiagnose'], 1)
        self.assertTrue(Path(result['folder']).is_dir())

    def test_nothing_copied_is_a_failure_not_an_empty_list(self):
        with self.assertRaises(ValueError) as caught:
            self._pull([], rc=1, out='afcclient: device locked')
        self.assertIn('device locked', str(caught.exception))

    def test_a_quiet_phone_says_so(self):
        with self.assertRaises(ValueError) as caught:
            self._pull([], rc=0)
        self.assertIn('Crash Reporter', str(caught.exception))

    def test_the_sysdiagnose_sentence_is_the_catalogues(self):
        # The sentence is translated, so what is checked is that it is a catalogue key with a
        # value in every language, and that it names the tool that has no such command.
        import json
        import core as c
        catalog = json.loads((c.BASE / 'translations.json').read_text(encoding='utf-8'))['strings']
        key = crashlogs.SYSDIAGNOSE_KEY
        self.assertIn(key, catalog)
        self.assertIn('libimobiledevice', key)
        for code, text in catalog[key].items():
            self.assertTrue(str(text).strip(), code)

    def test_newest_picks_by_kind(self):
        items = [{'kind': 'crash', 'mtime': 5, 'name': 'a'},
                 {'kind': 'sysdiagnose', 'mtime': 1, 'name': 'old'},
                 {'kind': 'sysdiagnose', 'mtime': 9, 'name': 'new'}]
        self.assertEqual(crashlogs.newest(items, 'sysdiagnose')['name'], 'new')
        self.assertIsNone(crashlogs.newest(items, 'panic'))


if __name__ == '__main__':
    unittest.main()
