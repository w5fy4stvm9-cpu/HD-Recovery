"""What the wallpaper card keeps, and what it refuses to keep.

The image comes from a tool this program builds itself, and the tool can fail for reasons that
belong on the phone (locked, unpaired, no SpringBoard in this mode) and for reasons that belong
here (no tool in this engine, a file that will not write). None of them may reach the card as a
sentence or as an error: the card shows the picture or the plain outline, and the reason is a
log line.
"""
import tempfile
import unittest
from pathlib import Path

import wallpaper

PNG = b'\x89PNG\r\n\x1a\n' + b'\x00' * 64


def engine(folder, with_tool=True):
    root = Path(folder) / 'engine'
    (root / 'deps' / 'bin').mkdir(parents=True, exist_ok=True)
    if with_tool:
        (root / 'deps' / 'bin' / wallpaper.TOOL).write_bytes(b'MZ')
    return root


class Card(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name) / 'data'
        self.root = engine(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def runner_writing(self, data=PNG, code=0, stderr=b'STATUS: ok %d\n' % len(PNG)):
        def runner(argv, timeout):
            out = Path(argv[argv.index('-o') + 1])
            if code == 0:
                out.write_bytes(data)
            return code, b'', stderr
        return runner

    def test_a_png_is_kept_under_this_phone_and_this_image(self):
        card = wallpaper.card(self.root, 'abc123', self.folder, runner=self.runner_writing())
        self.assertEqual(card['state'], 'ok')
        self.assertEqual(card['bytes'], len(PNG))
        kept = self.folder / card['file']
        self.assertTrue(kept.is_file())
        self.assertEqual(kept.read_bytes(), PNG)
        self.assertIn('abc123', card['file'])

    def test_the_same_image_keeps_its_name_and_a_new_one_does_not(self):
        first = wallpaper.card(self.root, 'abc123', self.folder, runner=self.runner_writing())
        again = wallpaper.card(self.root, 'abc123', self.folder, runner=self.runner_writing())
        self.assertEqual(first['file'], again['file'])
        other = wallpaper.card(self.root, 'abc123', self.folder,
                               runner=self.runner_writing(data=PNG + b'more'))
        self.assertNotEqual(first['file'], other['file'])
        # The phone's older picture is dropped, so the folder does not fill with them.
        self.assertFalse((self.folder / first['file']).exists())
        self.assertTrue((self.folder / other['file']).exists())

    def test_two_phones_do_not_overwrite_each_other(self):
        one = wallpaper.card(self.root, 'aaa', self.folder, runner=self.runner_writing())
        two = wallpaper.card(self.root, 'bbb', self.folder, runner=self.runner_writing())
        self.assertTrue((self.folder / one['file']).exists())
        self.assertTrue((self.folder / two['file']).exists())

    def test_an_engine_without_the_tool_is_a_reason_and_no_file(self):
        bare = engine(self.tmp.name + '/bare', with_tool=False)
        card = wallpaper.card(bare, 'abc123', self.folder, runner=self.runner_writing())
        self.assertEqual(card, {'state': 'none', 'reason': 'no-tool'})
        self.assertFalse(list(self.folder.glob('*.png')) if self.folder.exists() else [])

    def test_no_phone_is_a_reason(self):
        card = wallpaper.card(self.root, '', self.folder, runner=self.runner_writing())
        self.assertEqual(card['reason'], 'no-device')

    def test_every_exit_code_has_a_reason_in_the_catalogue(self):
        for code, reason in wallpaper.BY_CODE.items():
            self.assertIn(reason, wallpaper.REASONS)
            card = wallpaper.card(self.root, 'abc123', self.folder,
                                  runner=self.runner_writing(code=code,
                                                             stderr=b'STATUS: something\n'))
            self.assertEqual(card['state'], 'none')
            self.assertEqual(card['reason'], reason)

    def test_an_unknown_exit_code_is_an_error_not_a_crash(self):
        card = wallpaper.card(self.root, 'abc123', self.folder,
                              runner=self.runner_writing(code=42))
        self.assertEqual(card['reason'], 'error')

    def test_a_file_that_is_not_a_png_is_refused(self):
        for data in (b'', b'GIF89a' + b'\x00' * 40, b'\x89PNG\r\n\x1a' + b'\x00' * 40):
            card = wallpaper.card(self.root, 'abc123', self.folder,
                                  runner=self.runner_writing(data=data))
            self.assertEqual(card['state'], 'none', data[:8])
            self.assertEqual(card['reason'], 'no-image')

    def test_an_image_past_the_ceiling_is_refused(self):
        big = wallpaper.PNG_SIGNATURE + b'\x00' * (wallpaper.MAX_BYTES + 1)
        card = wallpaper.card(self.root, 'abc123', self.folder, runner=self.runner_writing(data=big))
        self.assertEqual(card['reason'], 'no-image')

    def test_a_tool_that_will_not_run_is_a_reason(self):
        def runner(argv, timeout):
            raise OSError('no such file')
        card = wallpaper.card(self.root, 'abc123', self.folder, runner=runner)
        self.assertEqual(card['state'], 'none')
        self.assertEqual(card['reason'], 'error')

    def test_the_tool_is_asked_for_the_home_screen_and_nothing_else(self):
        seen = {}

        def runner(argv, timeout):
            seen['argv'] = argv
            Path(argv[argv.index('-o') + 1]).write_bytes(PNG)
            return 0, b'', b''
        wallpaper.card(self.root, 'abc123', self.folder, runner=runner)
        argv = seen['argv']
        self.assertEqual(argv[0], str(self.root / 'deps' / 'bin' / wallpaper.TOOL))
        self.assertEqual(argv[argv.index('-u') + 1], 'abc123')
        self.assertEqual(argv[argv.index('-k') + 1], 'homescreen')
        # Three flags and three values: the output, the device and the kind of image, and
        # nothing else - no command, no writable option can be smuggled in here.
        self.assertEqual([a for a in argv if a.startswith('-')], ['-o', '-u', '-k'])

    def test_the_reason_is_a_catalogue_key(self):
        import i18n
        catalog = i18n.catalog()
        for reason in wallpaper.REASONS.values():
            self.assertIn(reason, catalog.strings)
            for code in catalog.codes:
                self.assertTrue(str(catalog.strings[reason].get(code, '')).strip())


if __name__ == '__main__':
    unittest.main()
