"""The panic reader may only repeat what the report says."""
import unittest
from pathlib import Path

import panicread

BASE = Path(__file__).resolve().parent
REAL = BASE / 'tests/panic-full-ios11.ips'      # a real .ips report, bug_type 210, its two
# device-unique values replaced so the report can be committed; see the README beside it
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
        self.assertEqual(report['incident'], '00000000-0000-4000-8000-000000000000')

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


# His own report, quoted in the message that asked for this: iPhone13,2, iOS 27.2,
# bug_type 210, a watchdog timeout with no checkins from watchdogd.
HIS = (
    '{"bug_type":"210","timestamp":"2026-12-14 22:10:00.00 +0200",'
    '"os_version":"iPhone OS 27.2 (24C101)","incident_id":"11111111-2222-3333-4444-555555555555"}\n'
    '{\n'
    ' "build" : "iPhone OS 27.2 (24C101)",\n'
    ' "product" : "iPhone13,2",\n'
    ' "kernel" : "Darwin Kernel Version 25.0.0",\n'
    ' "date" : "2026-12-14 22:09:12.00 +0200",\n'
    ' "panicString" : "Debugger message: panic\\nMemory ID: 0x6\\nOS version: 24C101\\n'
    'Kernel version: Darwin Kernel Version 25.0.0\\niBoot version: iBoot-18000.0.0.0\\n'
    'secure boot?: YES\\nPaniclog version: 16\\nsocRevision: 11\\n'
    'Panicked task 0xffffffe1a1b2c3d4: 1234 pages, 12 threads: pid 0: kernel_task\\n'
    'Panicked thread: 0xffffffe1a1b2c3d5, backtrace: 0xffffffe1a1b2c3d6, tid: 99\\n'
    'watchdog timeout: no checkins from watchdogd in 133 seconds (122 totalcheckins since '
    'monitoring last enabled), shutdown in progress, vfs shutdown in progress, last vfs '
    'completion time: 124 seconds ago\\n",\n'
    ' "panicFlags" : "0x2"\n'
    '}\n'
)


class TestHisReport(unittest.TestCase):
    """The report he sent is the case that has to be right."""

    def setUp(self):
        self.report = panicread.read_text(HIS)

    def test_the_type_and_reason_come_from_the_log(self):
        self.assertEqual(panicread.crash_type(self.report), 'panic')
        reason = panicread.reason(self.report)
        self.assertTrue(reason.startswith('watchdog timeout: no checkins from watchdogd in 133 seconds'), reason)
        self.assertIn('last vfs completion time: 124 seconds ago', reason)

    def test_the_fields_the_log_carries_are_read(self):
        self.assertEqual(self.report['product'], 'iPhone13,2')
        self.assertEqual(self.report['build'], 'iPhone OS 27.2 (24C101)')
        self.assertEqual(self.report['fields']['paniclog_version'], '16')
        self.assertIn('socRevision: 11', self.report['blob'])

    def test_there_is_no_caller_in_a_debugger_report_and_the_code_stays_absent(self):
        self.assertIsNone(panicread.code(self.report))


class TestListing(unittest.TestCase):
    def test_identical_panics_are_counted_and_different_ones_are_not_merged(self):
        one = panicread.read(REAL)
        two = dict(one); two['name'] = 'panic-full-copy.ips'
        other = panicread.read(REAL2)
        rows = panicread.listing([one, two, other])
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]['count'], 2)
        self.assertEqual(rows[0]['names'], ['panic-full-ios11.ips', 'panic-full-copy.ips'])
        self.assertEqual(rows[1]['count'], 1)

    def test_a_row_carries_the_time_the_type_and_the_reason(self):
        rows = panicread.listing([panicread.read(REAL)])
        self.assertEqual(rows[0]['date'], '2019-01-13 16:41:45.65 -0500')
        self.assertEqual(rows[0]['type'], 'WDT timeout')
        self.assertTrue(rows[0]['reason'])


class Verdict(unittest.TestCase):
    def test_a_watchdog_report_is_named_with_the_seconds_the_log_states(self):
        v = panicread.verdict({'reason': 'watchdog timeout: no checkins from watchdogd in 133 seconds (122 totalcheckins since monitoring last enabled), shutdown in progress'})
        self.assertEqual(v['kind'], 'watchdog_timeout')
        self.assertEqual(v['seconds'], 133)
        self.assertEqual(v['evidence'], 'watchdog timeout: no checkins from watchdogd in 133 seconds')

    def test_a_report_that_fits_nothing_says_so_instead_of_borrowing_a_verdict(self):
        v = panicread.verdict({'reason': 'panic(cpu 0 caller 0xfffffff03b5cb28): something else entirely'})
        self.assertIsNone(v['kind'])
        self.assertIsNone(v['evidence'])

    def test_the_reading_never_names_a_part_or_asks_for_a_replacement(self):
        v = panicread.verdict({'reason': 'watchdog timeout: no checkins from watchdogd in 132 seconds'})
        for word in ('replace', 'battery', 'board', 'screen', 'part'):
            self.assertNotIn(word, (v['kind'] or '') + (v['evidence'] or ''))

    def test_the_summary_carries_the_verdict(self):
        report = panicread.with_summary({'blob': 'Debugger message: panic', 'reason': None})
        self.assertIn('verdict', report)


class PastedText(unittest.TestCase):
    """The paste path has to give the same reading as the file path."""

    def test_pasted_text_is_summarised_like_a_file(self):
        report = panicread.with_summary(panicread.read_text(HIS))
        self.assertEqual(report['crash_type'], 'panic')
        self.assertEqual((report['verdict'] or {}).get('kind'), 'watchdog_timeout')
        self.assertIn('action', report)


class Codes(unittest.TestCase):
    def test_a_known_code_is_reported_with_the_dataset_s_answer(self):
        report = {'blob': 'SMC PANIC: bitmask 0x200000 asserted'}
        found = panicread.codes(report, 'iPhone13,2')
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]['status'], 'unmapped_for_model')
        self.assertIn('Face ID / TrueDepth', found[0]['components'])

    def test_a_value_the_dataset_does_not_index_is_not_called_a_code(self):
        report = {'blob': 'caller 0xfffffff03b5cb28 lr 0x00000001'}
        self.assertEqual(panicread.codes(report, 'iPhone13,2'), [])


class TestARealAppleLog(unittest.TestCase):
    """What a phone's own .ips does that the sample fixture never did.

    Both of these were found by running two real reports from two phones: the kext block is
    indented in a real log, and the iOS path never set the state every reader of the payload
    asks for.
    """

    BODY = ('{"bug_type":"210","timestamp":"2026-10-11 03:24:33.00 +0300","os_version":"22D82",'
            '"incident":"X"}\n'
            '{"product":"iPhone12,1","build":"iPhone OS 18.3.2 (22D82)",'
            '"panicString":"panic(cpu 2 caller 0xfffffff01efce128): Gate used is invalid.\\n'
            '      Kernel Extensions in backtrace:\\n'
            '         com.apple.filesystems.apfs(2317.82.1)@0xfffffff0209ee4e0\\n'
            '            dependency: com.apple.driver.AppleARMWatchdogTimer(1)@0xfffffff0201f0000\\n'
            '      BSD process name corresponding to current thread: kernel_task"}')

    def test_an_indented_kext_block_is_read(self):
        report = panicread.with_summary(panicread.read_text(self.BODY))
        self.assertEqual(len(report['kexts']), 2)
        self.assertIn('com.apple.filesystems.apfs', report['kexts'][0])

    def test_a_report_that_was_read_says_so(self):
        report = panicread.with_summary(panicread.read_text(self.BODY))
        self.assertEqual(report['state'], 'ok')

    def test_this_is_not_a_watchdog(self):
        report = panicread.with_summary(panicread.read_text(self.BODY))
        self.assertIsNone(report['verdict']['kind'])
        self.assertEqual(report['crash_type'], 'panic')


class TestTheRealReportsInTheCorpus(unittest.TestCase):
    """The two .ips files a technician sent, read exactly as they arrived.

    Every parser change runs against these now, so a shape only our own sample has cannot pass
    for the shape a phone writes.
    """

    CORPUS = Path(__file__).resolve().parent / 'tests' / 'panic_corpus'
    FILES = {
        'panic-full-2026-10-11-032433.0002-b4fa4618.ips': ('iPhone12,1', 'iPhone OS 18.3.2 (22D82)'),
        'panic-full-2026-06-23-210037.0002-38238ee9.ips': ('iPhone17,1', 'iPhone OS 18.1 (22B83)'),
    }

    def test_both_reports_read_and_say_what_they_are(self):
        for name, (product, build) in self.FILES.items():
            report = panicread.read(str(self.CORPUS / name))
            self.assertEqual(report['state'], 'ok', name)
            self.assertEqual(report['product'], product, name)
            self.assertEqual(report['build'], build, name)
            self.assertEqual(report['crash_type'], 'panic', name)
            self.assertIsNone(report['verdict']['kind'], f'{name} is not a watchdog')
            self.assertTrue(report['reason'], name)

    def test_the_kext_list_and_the_kernelcache_uuid_come_out(self):
        for name in self.FILES:
            report = panicread.read(str(self.CORPUS / name))
            self.assertGreaterEqual(len(report['kexts']), 5, name)
            self.assertTrue(report['fields']['kernelcache_uuid'], name)

    def test_neither_report_yields_a_component(self):
        import likelycause
        for name in self.FILES:
            out = likelycause.rank(panic=panicread.read(str(self.CORPUS / name)))
            self.assertFalse(out['has_lead'], name)
            for row in out['rows']:
                self.assertNotIn('component', row['fields'], name)

    def test_the_first_row_carries_the_phones_own_sentence(self):
        import likelycause
        report = panicread.read(str(self.CORPUS / 'panic-full-2026-10-11-032433.0002-b4fa4618.ips'))
        out = likelycause.rank(panic=report)
        self.assertTrue(out['rows'][0]['fields']['crash'].startswith('Gate used is invalid'))
        self.assertLessEqual(len(out['rows'][0]['fields']['crash']), likelycause.REASON_LIMIT + 1)
