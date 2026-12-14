"""The panic reader may only repeat what the report says."""
import unittest
from pathlib import Path

import panicread

BASE = Path(__file__).resolve().parent
REAL = BASE / 'tests/panic-full-ios11.ips'      # a real .ips report, bug_type 210
# A real panic() line quoted inside a published write-up about a jailbreak-era crash, kept
# because it is the only real sample to hand with the panic(cpu N caller 0x...) shape. It
# exercises that path and the absent-OS-fields case; it is not shown in the interface.
REAL2 = BASE / 'tests/panic-cpu-caller.txt'


class TestRealReport(unittest.TestCase):
    def test_the_ips_header_and_body_are_read(self):
        report = panicread.read(REAL)
        self.assertEqual(report['bug_type'], '210')
        self.assertEqual(report['product'], 'iPhone9,2')
        self.assertEqual(report['build'], 'iPhone OS 11.3.1 (15E302)')
        self.assertEqual(report['incident'], '0EA4A6C2-8B1D-44BB-A779-CCF1ADA35AF1')

    def test_the_labelled_lines_are_the_phones_own(self):
        report = panicread.read(REAL)
        self.assertEqual(report['fields']['os_version'], '15E302')
        self.assertEqual(report['fields']['iboot_version'], 'iBoot-4076.50.126')
        self.assertEqual(report['fields']['kernelcache_uuid'], '4F985BD3AA3B730083D7D4041C591CBE')
        self.assertTrue(report['fields']['kernel_version'].startswith('Darwin Kernel Version 17.5.0'))

    def test_a_watchdog_report_has_no_cpu_and_no_caller_and_the_reader_says_so(self):
        report = panicread.read(REAL)
        self.assertIsNone(report['cpu'])
        self.assertIsNone(report['caller'])
        self.assertEqual(report['debugger_message'], 'WDT timeout')

    def test_the_panicked_process_and_thread_are_read(self):
        report = panicread.read(REAL)
        self.assertEqual(report['panicked_task']['pid'], '0')
        self.assertEqual(report['panicked_task']['name'], 'kernel_task')
        self.assertEqual(report['panicked_thread']['tid'], '102')

    def test_the_raw_text_is_the_panic_string_itself(self):
        report = panicread.read(REAL)
        self.assertIn('Debugger message: WDT timeout', report['blob'])
        self.assertTrue(report['blob'].startswith('Debugger message:'))
        # The whole file is not shipped to the page: the panic text is.
        self.assertGreater(len(report['raw']), len(report['blob']))


class TestPanicLine(unittest.TestCase):
    def test_a_panic_line_carries_the_cpu_the_caller_and_the_message(self):
        report = panicread.read(REAL2)
        self.assertEqual(report['cpu'], '0')
        self.assertEqual(report['caller'], '0xfffffff0168b7404')
        self.assertIn('vm_map_delete', report['panic_message'])

    def test_fields_the_file_does_not_carry_are_none_not_empty_strings(self):
        report = panicread.read(REAL2)
        for name in ('os_version', 'kernel_version', 'iboot_version', 'kernelcache_uuid'):
            self.assertIsNone(report['fields'][name], name)
        self.assertIsNone(report['panicked_task'])
        self.assertEqual(report['kexts'], [])

    def test_a_plain_text_report_is_read_without_a_json_header(self):
        text = 'panic(cpu 2 caller 0xdeadbeef): "test message"\nOS version: 21A123\n'
        report = panicread.read_text(text)
        self.assertIsNone(report['bug_type'])
        self.assertEqual(report['cpu'], '2')
        self.assertEqual(report['fields']['os_version'], '21A123')
