"""The boot terminal, proved against captures of real phones.

Every file in `tests/boot_corpus` is a capture of a real device: an iBoot banner,
a recovery prompt, the restore ramdisk's CHECKPOINT stream, or a panic report.
The numbers asserted here are what those files hold, so a change that starts
swallowing lines, or a capture that starts flooding the view, fails the build
instead of reaching a technician.
"""
import json
import unittest

import bootlog
import core as c

CORPUS = c.BASE / 'tests' / 'boot_corpus'
CATALOG = json.loads((c.BASE / 'translations.json').read_text(encoding='utf-8'))['strings']
LANGUAGES = [entry['code'] for entry in json.loads(
    (c.BASE / 'translations.json').read_text(encoding='utf-8'))['languages']]
OTHER = [code for code in LANGUAGES if code != 'ru']


def captures():
    return sorted(path.name for path in CORPUS.glob('*.log'))


def read(name):
    return bootlog.read((CORPUS / name).read_text(encoding='utf-8', errors='replace'))


def kinds(result):
    return {row['kind'] for row in result['lines']}


class TestTheCorpus(unittest.TestCase):
    def test_the_corpus_is_here(self):
        """A parser proved against no captures is a parser proved against nothing."""
        self.assertGreaterEqual(len(captures()), 12, captures())

    def test_every_capture_parses_and_every_line_gets_a_kind(self):
        for name in captures():
            text = (CORPUS / name).read_text(encoding='utf-8', errors='replace')
            result = read(name)
            self.assertEqual(result['summary']['total'], len(text.splitlines()), name)
            for row in result['lines']:
                self.assertIn(row['kind'], bootlog.KINDS, (name, row))
                self.assertIn(row['severity'], ('info', 'warn', 'bad'), (name, row))

    def test_no_capture_shows_a_line_it_counted_as_noise(self):
        for name in captures():
            result = read(name)
            for row in result['lines']:
                self.assertEqual(bootlog.noise_kind(row['text']), '', (name, row['text'][:80]))

    def test_the_hidden_counts_and_the_shown_lines_account_for_every_line(self):
        """Nothing is lost between the file and the view: every line is shown, folded
        into a repeat, or counted as noise."""
        for name in captures():
            result = read(name)
            summary = result['summary']
            folded = sum(row.get('repeat', 1) - 1 for row in result['lines'])
            self.assertEqual(summary['shown'] + folded + summary['hidden_total'],
                             summary['total'], name)

    def test_a_capture_that_floods_is_still_readable(self):
        """The iPhone X capture is 444 lines of mostly iBoot's own trace; 39 carry
        something a technician can act on."""
        result = read('dcsd-ios11.1.2-iphonex-boot.log')
        summary = result['summary']
        self.assertEqual(summary['total'], 444)
        self.assertEqual(summary['hidden']['trace'], 401)
        self.assertEqual(summary['shown'], 39)
        self.assertEqual(len(result['lines']), 39)

    def test_the_modules_own_account_of_the_corpus_is_true(self):
        """The paragraph above `NOISE` states what these files hold, so it is checked
        like any other claim: a figure that drifts from the files fails here instead of
        being read by someone who trusts it."""
        buckets, shown, folded, hidden = {}, 0, 0, 0
        for name in captures():
            summary = read(name)['summary']
            shown += summary['shown']
            folded += summary['folded']
            hidden += summary['hidden_total']
            for bucket, count in summary['hidden'].items():
                buckets[bucket] = buckets.get(bucket, 0) + count
        doc = ' '.join((bootlog.__doc__ or '').split())
        stated = ('%d captures' % len(captures()),
                  '%d of those lines are iBoot' % buckets['trace'],
                  '%d are the restore ramdisk' % buckets['step_echo'],
                  '%d are progress ticks' % buckets['progress'],
                  '%d are ASR copy progress' % buckets['asr_progress'],
                  '%d are the same three connection-retry lines' % buckets['retry'],
                  '%d are blank' % buckets['blank'],
                  '%d are the recovery prompt' % buckets['command_list'],
                  '%d lines held back, %d shown' % (hidden, shown),
                  '%d folded into the line above them' % folded)
        for phrase in stated:
            self.assertIn(phrase, doc, 'the module states %r and the corpus holds it' % phrase)


class TestTheLogHeSent(unittest.TestCase):
    """The gist the user sent: an iPhone 6s Plus on iOS 10, booted into the recovery
    prompt from a root shell."""

    def setUp(self):
        self.result = read('iboot-n71map-recovery.log')
        self.device = self.result['summary']['device']

    def test_the_banner_names_the_stage_and_the_phone(self):
        self.assertEqual(self.device['stage_name'], 'iBootStage2')
        self.assertEqual(self.device['board'], 'n71m')
        self.assertEqual(self.device['board_name'], 'n71map')
        self.assertEqual(self.device['board_id'], '0x4')
        self.assertEqual(self.device['build'], 'iBoot-3406.1.77')
        self.assertEqual(self.device['build_style'], 'DEVELOPMENT')

    def test_the_serial_line_is_split_into_its_fields(self):
        self.assertEqual(self.device['CPID'], '8003')
        self.assertEqual(self.device['ECID'], '000E7056282B60A6')
        self.assertEqual(self.device['SRNM'], 'FFMW341JGRYG')

    def test_the_console_ends_in_the_recovery_prompt(self):
        self.assertEqual(self.result['summary']['mode'], 'recovery')
        self.assertEqual(self.result['summary']['stage'], 'recovery')

    def test_both_failure_counters_were_zero(self):
        self.assertEqual(self.result['summary']['counters'],
                         {'boot_failures': 0, 'panic_failures': 0})
        counter = [row for row in self.result['lines'] if row['kind'] == 'counter'][0]
        self.assertEqual(counter['severity'], 'info')

    def test_the_prompt_answers_and_its_list_is_reference(self):
        texts = [row['text'] for row in self.result['lines']]
        self.assertIn('help', texts)
        # The list of 23 commands is reference the app shows as a table, not 23 log
        # lines poured into the stream. It is still counted, so nothing vanishes.
        self.assertFalse(any('bootx' in text for text in texts), texts[-5:])
        self.assertEqual(self.result['summary']['commands'], 23)
        self.assertGreaterEqual(self.result['summary']['hidden'].get('command_list', 0), 23)

    def test_the_display_and_usb_lines_are_kept(self):
        self.assertIn('display', kinds(self.result))
        self.assertIn('usb', kinds(self.result))
        self.assertIn('Entering recovery mode, starting command prompt',
                      [row['text'] for row in self.result['lines']])


class TestTheRestoreConsole(unittest.TestCase):
    """An iPhone 11 restore ramdisk: the CHECKPOINT stream, ending in a failed FDR."""

    def setUp(self):
        self.result = read('restore-iphone11-ramdisk.log')
        self.summary = self.result['summary']

    def test_the_checkpoints_are_counted_by_state(self):
        self.assertEqual(self.summary['checkpoints'],
                         {'begin': 70, 'end': 67, 'notice': 6, 'warning': 1,
                          'failure': 2, 'progress': 1})
        self.assertEqual(self.summary['mode'], 'restore')

    def test_the_first_failure_is_the_step_that_failed(self):
        failure = self.summary['failure']
        self.assertEqual(failure['code'], '0x0634')
        self.assertEqual(failure['name'], 'fdr_recover')
        self.assertIn('DeviceAuth get SCRT failed', failure['detail'])

    def test_the_second_failure_is_reported_as_a_repeat_of_the_first(self):
        """The step above prints the same failure again; it is not a second cause."""
        self.assertEqual(self.summary['repeats'], 1)

    def test_the_noise_is_counted_and_never_shown(self):
        self.assertEqual(self.summary['hidden']['step_echo'], 552)
        self.assertEqual(self.summary['hidden']['progress'], 131)
        self.assertEqual(self.summary['hidden']['asr_progress'], 100)
        self.assertEqual(self.summary['hidden']['retry'], 144)
        self.assertEqual(self.summary['total'], 1845)
        self.assertEqual(self.summary['shown'], 900)

    def test_the_step_ids_a_technician_reads_are_the_ones_in_the_file(self):
        codes = [row['code'] for row in self.result['lines']
                 if row['kind'] == 'checkpoint' and row['code']]
        self.assertIn('0x0400', codes)
        self.assertIn('0x0634', codes)
        # Every BEGIN, END and FAILURE carries an id, and so does the one WARNING.
        self.assertEqual(len(codes), 70 + 67 + 2 + 1)

    def test_a_checkpoint_line_keeps_its_timestamp(self):
        first = self.result['lines'][0]
        self.assertEqual(first['kind'], 'checkpoint')
        self.assertEqual(first['ts'], '02:28:42.0125')


class TestOldAndNewIBoot(unittest.TestCase):
    def test_the_old_banner_reads_the_same_way(self):
        """iOS 4.2.1 has no "Local boot, Board ..." line: the board is named once, on
        the stage line, and the banner carries only the tag, the style and the serial."""
        device = read('dcsd-ios4.2.1-iphone3g-boot.log')['summary']['device']
        self.assertEqual(device['stage_name'], 'iBoot')
        self.assertEqual(device['board'], 'n82ap')
        self.assertNotIn('board_name', device)
        self.assertEqual(device['build'], 'iBoot-931.71.16')
        self.assertEqual(device['CPID'], '8900')

    def test_an_old_iboot_prints_no_trace_at_all(self):
        """The 4.2.1 capture has no hash:line trace, so nothing is counted as one."""
        summary = read('dcsd-ios4.2.1-iphone3g-boot.log')['summary']
        self.assertEqual(summary['hidden'].get('trace', 0), 0)
        self.assertEqual(summary['shown'], 71)

    def test_a_new_iboot_trace_is_counted(self):
        summary = read('dcsd-ios12.1.3-iphone6s-boot.log')['summary']
        self.assertEqual(summary['hidden']['trace'], 78)
        self.assertEqual(summary['shown'], 51)

    def test_the_kernel_handover_is_a_stage(self):
        stages = [row['stage'] for row in read('dcsd-ios12.1.3-iphone6s-boot.log')['lines']
                  if row['kind'] == 'stage']
        self.assertIn('autoboot', stages)


class TestWhatIsNotABoot(unittest.TestCase):
    def test_a_panic_report_is_a_panic(self):
        result = read('panic-report-xnu-3789.log')
        self.assertEqual(result['summary']['mode'], 'panic')
        texts = [row['text'] for row in result['lines'] if row['kind'] == 'panic']
        self.assertTrue(any('assertion failed' in text for text in texts), texts[:3])

    def test_a_boot_failure_count_is_a_finding(self):
        summary = read('dcsd-ios6.1.3-iphone4s-boot.log')['summary']
        self.assertEqual(summary['counters']['boot_failures'], 1)
        counter = [row for row in read('dcsd-ios6.1.3-iphone4s-boot.log')['lines']
                   if row['kind'] == 'counter'][0]
        self.assertEqual(counter['severity'], 'bad')

    def test_iboot_saying_it_saved_no_panic_log_is_shown(self):
        texts = [row['text'] for row in read('dcsd-ios8.0-iphone4s-restore-iboot-ibec.log')['lines']
                 if row['kind'] == 'panic']
        self.assertIn('iBoot not saving panic log.', texts)

    def test_a_power_down_is_a_stage(self):
        stages = [row['stage'] for row in read('dcsd-ios11.3.1-iphone6s-power-down.log')['lines']
                  if row['kind'] == 'stage']
        self.assertIn('powerdown', stages)

    def test_the_capture_tools_own_lines_are_not_the_phones(self):
        """The adapter announces its port and its baud rate; that is the tool talking."""
        result = read('dcsd-ios4.2.1-iphone3g-boot.log')
        host = [row['text'] for row in result['lines'] if row['kind'] == 'host']
        self.assertIn('Communicating at 115200,N,8,1, No flow control', host)
        self.assertEqual(len(host), 7)
        self.assertNotIn('host', [row['kind'] for row in result['lines']
                                  if row['kind'] in ('stage', 'banner')])


class TestTheStream(unittest.TestCase):
    """The terminal reads a file as it grows, so the stream must survive any split."""

    def test_a_line_split_across_reads_is_one_line(self):
        text = (CORPUS / 'restore-iphone11-ramdisk.log').read_text(encoding='utf-8')
        whole = bootlog.Stream()
        whole.feed(text)
        whole.flush()
        pieces = bootlog.Stream()
        for start in range(0, len(text), 61):
            pieces.feed(text[start:start + 61])
        pieces.flush()
        self.assertEqual([row['text'] for row in pieces.report(0)['lines']],
                         [row['text'] for row in whole.report(0)['lines']])

    def test_a_line_that_has_not_finished_yet_is_not_shown(self):
        stream = bootlog.Stream()
        stream.feed('Boot Failure Count: 1\tPanic Fail')
        self.assertEqual(stream.report(0)['lines'], [])
        stream.feed(' Count: 2\n')
        self.assertEqual(len(stream.report(0)['lines']), 1)

    def test_the_cursor_returns_only_what_is_new(self):
        stream = bootlog.Stream()
        stream.feed('Entering recovery mode, starting command prompt\n')
        first = stream.report(0)
        self.assertEqual(len(first['lines']), 1)
        self.assertEqual(stream.report(first['cursor'])['lines'], [])
        stream.feed('Boot Failure Count: 0\tPanic Fail Count: 0\n')
        second = stream.report(first['cursor'])
        self.assertEqual(len(second['lines']), 1)
        self.assertEqual(second['lines'][0]['kind'], 'counter')

    def test_a_repeated_line_collapses_into_a_count(self):
        """A phone stuck repeating one line must not push everything else out."""
        stream = bootlog.Stream()
        for _ in range(9):
            stream.feed('power supply type usb host\n')
        lines = stream.report(0)['lines']
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]['repeat'], 9)

    def test_an_empty_capture_says_that_it_is_empty(self):
        result = bootlog.read('')
        self.assertTrue(result['summary']['empty'])
        self.assertEqual(result['lines'], [])
        self.assertTrue(result['summary']['note_keys'])
        for key in result['summary']['note_keys']:
            self.assertIn(key, CATALOG)

    def test_a_long_capture_keeps_the_newest_lines_and_says_what_it_dropped(self):
        stream = bootlog.Stream(limit=5)
        stream.feed((CORPUS / 'restore-iphone11-ramdisk.log').read_text(encoding='utf-8'))
        report = stream.report(0)
        self.assertEqual(len(report['lines']), 5)
        self.assertGreater(report['summary']['dropped'], 0)


class TestTheWords(unittest.TestCase):
    def test_every_word_the_view_shows_is_in_the_catalogue(self):
        keys = set(bootlog.KIND_KEYS.values()) | set(bootlog.MODES.values()) \
            | set(bootlog.STAGE_KEYS.values()) | set(bootlog.NOISE_KEYS.values())
        missing = sorted(key for key in keys if key not in CATALOG)
        self.assertEqual(missing, [], missing)

    def test_every_word_carries_every_language(self):
        keys = set(bootlog.KIND_KEYS.values()) | set(bootlog.MODES.values()) \
            | set(bootlog.STAGE_KEYS.values()) | set(bootlog.NOISE_KEYS.values())
        gaps = [(key, code) for key in keys for code in OTHER
                if not str(CATALOG[key].get(code, '')).strip()]
        self.assertEqual(gaps, [], gaps[:5])

    def test_every_kind_and_every_noise_bucket_has_a_word(self):
        self.assertEqual(set(bootlog.KIND_KEYS), set(bootlog.KINDS))
        self.assertEqual(set(bootlog.NOISE_KEYS), {name for name, _ in bootlog.NOISE})
        self.assertEqual(set(bootlog.MODES), {'restore', 'recovery', 'boot', 'shell', 'panic', 'unknown'})

    def test_what_is_guessed_is_written_down(self):
        """The module promises to separate a proven rule from an inference."""
        self.assertTrue(bootlog.GUESSES)
        self.assertTrue(any('DFU' in guess for guess in bootlog.GUESSES))


if __name__ == '__main__':
    unittest.main(verbosity=2)
