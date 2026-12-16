"""Whatever gets pasted is read as the kind it is, and the kind is always said out loud."""
import unittest
from pathlib import Path

import pasted

BASE = Path(__file__).resolve().parent
IPS_A = (BASE / 'tests/panic_corpus/panic-full-2026-10-11-032433.0002-b4fa4618.ips').read_text(
    encoding='utf-8', errors='replace')
IPS_B = (BASE / 'tests/panic_corpus/panic-full-2026-06-23-210037.0002-38238ee9.ips').read_text(
    encoding='utf-8', errors='replace')
PANIC_TEXT = (BASE / 'tests/boot_corpus/panic-report-xnu-3789.log').read_text(encoding='utf-8', errors='replace')
FLASH = (BASE / 'tests/sample_log.txt').read_text(encoding='utf-8', errors='replace')


class TestDetection(unittest.TestCase):
    def test_a_whole_ips_copied_as_text_is_an_ips(self):
        self.assertEqual(pasted.detect(IPS_A), 'panic-ips')

    def test_a_plain_panic_log_is_panic_text(self):
        self.assertEqual(pasted.detect(PANIC_TEXT), 'panic-text')

    def test_a_restore_log_is_a_flash_log(self):
        self.assertEqual(pasted.detect(FLASH), 'flash-log')

    def test_another_program_wrapping_the_report_does_not_hide_it(self):
        wrapped = 'Copied from iMazing 16.12\n\n' + IPS_B + '\n\nEnd of paste\n'
        self.assertEqual(pasted.detect(wrapped), 'panic-ips')
        report = pasted.read(wrapped)['panic']
        self.assertEqual(report['product'], 'iPhone17,1')
        self.assertGreaterEqual(len(report['kexts']), 5)

    def test_empty_and_junk_are_named(self):
        self.assertEqual(pasted.detect('  \n\t'), 'empty')
        self.assertEqual(pasted.detect('hello world'), 'unknown')
        self.assertEqual(pasted.detect(''), 'empty')

    def test_a_restore_log_carrying_no_marker_we_listed_is_still_recognised(self):
        text = ('requested restore behavior: Update\n'
                'CHECKPOINT FAILURE: install_splat (failed to install splat)\n')
        self.assertEqual(pasted.detect(text), 'flash-log')


class TestTheVerdict(unittest.TestCase):
    def test_each_kind_says_its_own_label(self):
        for text, kind in ((IPS_A, 'panic-ips'), (PANIC_TEXT, 'panic-text'),
                           (FLASH, 'flash-log'), ('', 'empty'), ('junk', 'unknown')):
            out = pasted.read(text)
            self.assertEqual(out['kind'], kind)
            self.assertEqual(out['label'], pasted.LABELS[kind])

    def test_a_panic_verdict_carries_what_the_report_said(self):
        out = pasted.read(IPS_A)
        self.assertEqual(out['panic']['product'], 'iPhone12,1')
        self.assertTrue(out['panic']['reason'].startswith('Gate used is invalid'))
        self.assertFalse(out['panic']['verdict']['kind'] == 'watchdog')

    def test_a_flash_verdict_carries_the_log_walk(self):
        out = pasted.read(FLASH)
        self.assertGreaterEqual(out['log']['lines'], 1)

    def test_every_label_is_a_catalogue_key(self):
        import i18n
        catalog = i18n.catalog()
        for key in pasted.LABELS.values():
            self.assertIn(key, catalog.strings)
            for code in catalog.codes[1:]:
                self.assertTrue(str(catalog.strings[key].get(code, '')).strip(), (key, code))


if __name__ == '__main__':
    unittest.main()


class TestTheClipboardItself(unittest.TestCase):
    def test_an_unreadable_clipboard_is_not_an_empty_one(self):
        import threading
        import app
        s = app.Studio.__new__(app.Studio)
        s._lock = threading.RLock(); s._paste = None; s._language = 'ru'
        self.assertEqual(s.paste_check()['kind'], 'unreadable')
        self.assertEqual(s._paste_payload()['kind'], 'unreadable')
        self.assertEqual(s.paste_check('   ')['kind'], 'empty')
        self.assertEqual(pasted.LABELS['unreadable'], 'Буфер обмена не прочитан')
