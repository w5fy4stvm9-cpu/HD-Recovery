"""The log check: what the log did, where it stopped, and the traps it sets."""
import ast
import json
import unittest

import core as c
import i18n
import logcheck

DATA = json.loads((c.BASE / 'checkpoints.json').read_text(encoding='utf-8'))

BASE = (
    'ProductType: iPhone12,1\n'
    'Product Version: 17.2\n'
    'Product BuildVersion: 21C62\n'
    'Checkpoint started id: 0x680 (read_new_os_build_version)\n'
    'Checkpoint completed id: 0x680 (read_new_os_build_version) result=0\n'
    'Checkpoint started id: 0x68B (seal_system_volume)\n'
)


class TestWalk(unittest.TestCase):
    def test_the_real_failure_is_the_stop_point(self):
        log = BASE + ('Checkpoint FAILURE id: 0x6A6 result=100: [0]D(failed to install splat)\n'
                      'Checkpoint FAILURE id: 0x648 result=0: [0]D(failed to install splat)\n')
        result = logcheck.walk(log, 'en')
        self.assertEqual(result['stopped']['code'], '0x06A6')
        self.assertEqual(result['stopped']['function'], 'install_splat')
        self.assertEqual(result['stopped']['result'], 100)

    def test_a_cleanup_step_that_repeats_the_message_is_not_the_stop_point(self):
        log = BASE + ('Checkpoint FAILURE id: 0x6A6 result=100: [0]D(failed to install splat)\n'
                      'Checkpoint FAILURE id: 0x647 result=0: [0]D(failed to install splat)\n'
                      'Checkpoint FAILURE id: 0x6C6 result=0: [0]D(failed to install splat)\n')
        result = logcheck.walk(log, 'en')
        self.assertEqual(result['stopped']['code'], '0x06A6')
        states = {stage['code']: stage['state'] for stage in result['stages']}
        self.assertEqual(states['0x0647'], 'replay')
        self.assertEqual(states['0x06C6'], 'replay')
        replay = [trap for trap in result['traps'] if trap['kind'] == 'cleanup_replay'][0]
        self.assertEqual(replay['origin'], '0x06A6')
        self.assertIn('0x0647', replay['codes'])

    def test_a_failure_line_with_result_zero_did_not_fail(self):
        log = BASE + 'Checkpoint FAILURE id: 0x67B result=0: [0]D(failed to install splat)\n'
        result = logcheck.walk(log, 'en')
        self.assertIsNone(result['stopped'])

    def test_the_thirty_tools_success_line_after_a_failure_is_a_trap(self):
        log = BASE + ('Checkpoint FAILURE id: 0x6A6 result=100: [0]D(failed to install splat)\n'
                      'Congratulations! Flashing completed successfully!\n')
        result = logcheck.walk(log, 'en')
        kinds = [trap['kind'] for trap in result['traps']]
        self.assertIn('success_after_failure', kinds)
        self.assertEqual(result['stopped']['code'], '0x06A6')

    def test_a_success_line_alone_is_not_a_trap(self):
        log = BASE + ('Checkpoint completed id: 0x68B (seal_system_volume) result=0\n'
                      'Congratulations! Flashing completed successfully!\n')
        result = logcheck.walk(log, 'en')
        self.assertEqual(result['traps'], [])
        self.assertEqual(result['stopped']['code'], '0x068B')

    def test_a_colliding_number_is_named_not_guessed(self):
        log = BASE + 'Checkpoint FAILURE id: 0x1001 result=-1: [0]D(no function named)\n'
        result = logcheck.walk(log, 'en')
        trap = [item for item in result['traps'] if item['kind'] == 'collision'][0]
        self.assertEqual(trap['code'], '0x1001')
        self.assertIn('TrustZone', trap['kernel'])
        self.assertIn('Baseband', trap['baseband'])
        stage = [item for item in result['stages'] if item['code'] == '0x1001'][0]
        self.assertEqual(stage['collision']['kernel'], trap['kernel'])

    def test_the_device_and_the_firmware_come_out_of_the_log(self):
        device = logcheck.walk(BASE, 'en')['device']
        self.assertEqual(device['product'], 'iPhone12,1')
        self.assertEqual(device['build'], '21C62')
        self.assertEqual(device['ios'], '17.2')

    def test_a_log_that_ends_inside_a_step_says_so(self):
        log = BASE + 'Checkpoint started id: 0x06B4 (await_system_image_invert_retry)\n'
        result = logcheck.walk(log, 'en')
        self.assertEqual(result['stopped']['code'], '0x06B4')
        self.assertIn('ends inside', result['stopped']['why'])

    def test_the_error_the_log_ends_on_is_extracted(self):
        log = BASE + ('Checkpoint FAILURE id: 0x6A6 result=100: [0]D(failed)\n'
                      'AMRestorePerformRestoreModeRestoreWithError failed with error: 1113\n'
                      'Flash error code: 100\n'
                      'ERROR: Unable to restore iDevice(-100)\n')
        codes = [item['code'] for item in logcheck.walk(log, 'en')['errors']]
        self.assertEqual(codes, ['1113', '100', '-100'])

    def test_stages_stay_in_log_order(self):
        log = BASE + ('Checkpoint started id: 0x6A6 (install_splat)\n'
                      'Checkpoint FAILURE id: 0x6A6 result=100: [0]D(failed)\n')
        stages = logcheck.walk(log, 'en')['stages']
        self.assertEqual([stage['code'] for stage in stages],
                         ['0x0680', '0x0680', '0x068B', '0x06A6', '0x06A6'])
        self.assertEqual([stage['line'] for stage in stages], sorted(stage['line'] for stage in stages))

    def test_only_log_grounded_checkpoints_are_in_the_data(self):
        excluded = DATA['meta']['excluded']
        for kind in ('Standard', 'Deep-Inferred', 'New 2026', 'Predicted'):
            self.assertIn(kind, excluded)
        self.assertEqual(DATA['meta']['kept'], len(DATA['checkpoints']))
        self.assertLessEqual(DATA['meta']['kept'], 250)

    def test_cleanup_codes_come_from_the_workbook_not_a_hand_list(self):
        cleanup = DATA['meta']['cleanup']
        for code in ('0647', '0648', '06C2', '06C6'):
            self.assertIn(code, cleanup)
        for code in cleanup:
            self.assertTrue(DATA['checkpoints'][code]['function'].startswith('cleanup_'), code)

    def test_identifiers_stay_verbatim_and_prose_is_read_from_the_catalogue(self):
        catalog = json.loads((c.BASE / 'translations.json').read_text(encoding='utf-8'))['strings']
        for code, entry in DATA['checkpoints'].items():
            if entry['kind'] == 'identifier':
                self.assertEqual(entry['function'], entry['identifier'], code)
                self.assertTrue(entry['identifier'], code)
                self.assertEqual(entry['gloss'], '', code)
            else:
                self.assertTrue(entry['gloss'], code)
                self.assertIn(entry['gloss'], catalog, code)
            self.assertIn(entry['category'], catalog, code)
            self.assertIn(entry['confidence'], catalog, code)
        self.assertEqual(DATA['meta']['kinds'],
                         {'identifier': 65, 'identifier+gloss': 105, 'prose': 23, 'sample': 54})

    def test_a_known_stage_is_answered_in_the_language_asked_for(self):
        log = BASE + 'Checkpoint FAILURE id: 0x6A6 result=100: [0]D(failed to install splat)\n'
        for language, token in (('en', 'failed to install splat'), ('ru', 'splat'), ('ar', 'splat')):
            stage = [item for item in logcheck.walk(log, language)['stages'] if item['code'] == '0x06A6'][0]
            self.assertEqual(stage['identifier'], 'install_splat')
            self.assertIn('splat', stage['gloss'].lower() if language == 'en' else stage['gloss'])

    def test_odd_input_does_not_raise(self):
        for text in ('', None, 'x' * 5000, 'Checkpoint', '0x', 'Checkpoint FAILURE id: 0xZZZ'):
            logcheck.walk(text, 'en')


class TestCatalogue(unittest.TestCase):
    def test_every_sentence_the_module_shows_is_translated(self):
        catalog = json.loads((c.BASE / 'translations.json').read_text(encoding='utf-8'))['strings']
        tree = ast.parse((c.BASE / 'logcheck.py').read_bytes())
        checked = 0
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, 'id', '') or getattr(node.func, 'attr', '')
            if name != 'tr':
                continue
            for argument in node.args:
                if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
                    checked += 1
                    self.assertIn(argument.value, catalog, argument.value[:60])
                    for code in ('en', 'zh', 'ar'):
                        self.assertTrue(str(catalog[argument.value].get(code, '')).strip())
        self.assertGreaterEqual(checked, 4, 'the scan found no sentences to check')


class TestReadOnly(unittest.TestCase):
    def test_the_module_cannot_reach_the_restore_path(self):
        source = (c.BASE / 'logcheck.py').read_text(encoding='utf-8')
        for name in ('launch_restore', 'standard_plan', 'make_plan', 'revalidate', 'require('):
            self.assertNotIn(name, source, f'logcheck.py reaches {name}')

    def test_the_answer_is_json_for_the_window(self):
        json.dumps(logcheck.walk(BASE, 'ar'))


NOTE_KEY = 'Строка модема опознана по записи; причина из неё не выводится.'
ENGLISH_NOTE = json.loads((c.BASE / 'translations.json').read_text(encoding='utf-8'))['strings'][NOTE_KEY]['en']


class TestBaseband(unittest.TestCase):
    """A log carrying only the baseband rejection used to produce no answer at all."""

    LINE = "ERROR: device didn't accept BasebandData\n"

    def test_a_log_with_only_that_line_is_answered(self):
        result = logcheck.walk(self.LINE, 'en')
        self.assertEqual(len(result['baseband']), 1)
        self.assertEqual(result['baseband'][0]['kind'], 'rejected')
        self.assertEqual(result['baseband'][0]['line'], 1)
        self.assertIn('BasebandData', result['baseband'][0]['text'])
        self.assertEqual(result['errors'], [])
        self.assertEqual(result['stages'], [])
        self.assertIsNone(result['stopped'])

    def test_the_record_is_quoted_and_no_cause_is_invented(self):
        row = logcheck.walk(self.LINE, 'en')['baseband'][0]
        self.assertEqual(set(row), {'line', 'kind', 'label', 'text', 'record'})
        record = row['record']
        self.assertEqual(record['code'], '0x132A-S')
        self.assertTrue(record['reading'])
        self.assertTrue(record['confidence'])

    def test_the_line_is_recognised_in_the_shapes_logs_print_it(self):
        for line in ("ERROR: device didn't accept BasebandData",
                     'ERROR: device didn’t accept BasebandData',
                     'error: Device did not accept BasebandData'):
            result = logcheck.walk(line + '\n', 'en')
            self.assertEqual([row['kind'] for row in result['baseband']], ['rejected'], line)

    def test_the_other_baseband_failure_lines_are_named(self):
        cases = {'ERROR: Unable to send BasebandData data': 'send',
                 'ERROR: Unable to fetch Baseband TSS': 'ticket',
                 'error sending data request message (BasebandData): -1': 'device'}
        for line, kind in cases.items():
            rows = logcheck.walk(line + '\n', 'en')['baseband']
            self.assertEqual([row['kind'] for row in rows], [kind], line)

    def test_a_log_that_sent_the_data_cleanly_is_not_a_failure(self):
        log = ('About to send BasebandData...\nSending BasebandData now...\n'
               'Done sending BasebandData\nUpdating Baseband in progress...\n')
        self.assertEqual(logcheck.walk(log, 'en')['baseband'], [])

    def test_the_stop_point_is_unchanged_by_a_baseband_line(self):
        log = BASE + 'Checkpoint FAILURE id: 0x6A6 result=100: [0]D(failed)\n' + self.LINE
        result = logcheck.walk(log, 'en')
        self.assertEqual(result['stopped']['code'], '0x06A6')
        self.assertEqual(len(result['baseband']), 1)

    def test_a_log_without_the_line_says_nothing_about_the_modem(self):
        result = logcheck.walk(BASE, 'en')
        self.assertEqual(result['baseband'], [])
        self.assertNotIn(ENGLISH_NOTE, result['notes'])

    def test_the_labels_and_the_note_are_translated_everywhere(self):
        catalog = json.loads((c.BASE / 'translations.json').read_text(encoding='utf-8'))['strings']
        keys = list(logcheck.BASEBAND_LABELS.values()) + [NOTE_KEY]
        for key in keys:
            self.assertIn(key, catalog)
            for code in ('en', 'zh', 'ar', 'es', 'pt', 'vi'):
                self.assertTrue(str(catalog[key].get(code, '')).strip(), (key, code))
        self.assertIn(ENGLISH_NOTE, logcheck.walk(self.LINE, 'en')['notes'])


class TestTheImporterFixes(unittest.TestCase):
    """The two rows the workbook writes with a suffix, and the samples the importer used to trust.

    The workbook files the BasebandData step and the rejection line as 0X132A-D and 0X132A-S.
    Stripping non-hex characters turned one into 132AD (a code no log prints) and the other
    into 132A, where it was dropped as a duplicate, so the line could never be recognised.
    """

    def test_a_suffixed_code_keeps_its_suffix(self):
        import sys
        sys.path.insert(0, str(c.BASE / 'tools'))
        import gen_checkpoints
        self.assertEqual(gen_checkpoints.normalise('0X132A-S'), '132A-S')
        self.assertEqual(gen_checkpoints.normalise('0X132A-D'), '132A-D')
        self.assertEqual(gen_checkpoints.normalise('0x067B-F1'), '067B-F1')
        self.assertEqual(gen_checkpoints.normalise('0X68B'), '068B')
        self.assertEqual(gen_checkpoints.normalise('068b'), '068B')

    def test_both_variants_are_in_the_data_as_their_own_entries(self):
        self.assertIn('132A-S', DATA['checkpoints'])
        self.assertIn('132A-D', DATA['checkpoints'])
        self.assertNotIn('132AD', DATA['checkpoints'])
        self.assertEqual(DATA['checkpoints']['132A-S']['code'], '0x132A-S')

    def test_the_rejection_row_is_not_limited_to_the_newest_phones(self):
        models = DATA['checkpoints']['132A-S']['models']
        self.assertNotIn('16 – 18', models)
        for model in ('iPhone 6s', 'iPhone 7', 'iPhone 12 Pro'):
            self.assertIn(model, models)

    def test_a_status_sample_is_labelled_and_never_read_as_a_checkpoint(self):
        samples = [code for code, entry in DATA['checkpoints'].items() if entry['kind'] == 'sample']
        self.assertEqual(len(samples), 54)
        for code in samples:
            entry = DATA['checkpoints'][code]
            self.assertIn('выборка состояния', entry['confidence'], code)
            self.assertTrue(entry['workbook_confidence'], code)
        log = 'Checkpoint started id: 0x1001 (kernel_start)\n'
        stage = logcheck.walk(log, 'en')['stages'][0]
        self.assertFalse(stage['known'])
        self.assertEqual(stage['function'], 'kernel_start')

    def test_the_tools_own_closing_line_is_read(self):
        errors = logcheck.walk('Failed to restore device(-1)\n', 'en')['errors']
        self.assertEqual([(item['code'], item['source']) for item in errors], [('-1', 'restore')])

    def test_the_rejection_and_the_plain_132a_do_not_collapse(self):
        """One means the phone rejected the data; the other means the programmer is missing."""
        rejection = logcheck.walk("ERROR: device didn't accept BasebandData\n", 'en')
        self.assertEqual(rejection['baseband'][0]['record']['code'], '0x132A-S')
        self.assertEqual(rejection['baseband'][0]['record']['reading'],
                         "Device didn't accept BasebandData (Error)")
        self.assertEqual(rejection['stages'], [])
        plain = logcheck.walk('Checkpoint FAILURE id: 0x132A result=-1: [0]D(baseband)\n', 'en')
        self.assertEqual(plain['baseband'], [])
        self.assertEqual(plain['stopped']['code'], '0x132A')
        self.assertIn('Programmer', plain['stopped']['bridge']['domain'])
        self.assertNotEqual(plain['stopped']['bridge']['how'], rejection['baseband'][0]['record']['reading'])


if __name__ == '__main__':
    unittest.main(verbosity=2)

# What idevicerestore prints when the phone hands over its SavedDebugInfo record at
# the start of a restore (src/restore.c in the pinned tree). The value of a
# multi-line field follows on raw lines, and the next engine line ends it.
ENGINE = ('21:35:12.400    <Info> Hardware Information:\n'
          '21:35:12.401    <Info> BoardID: 10\n'
          '21:35:12.500    <Info> Previous restore exit status: 0\n'
          '21:35:12.501    <Info> USB log is available:\n'
          '21:35:12.502    <Info> Panic log is available:\n')


class TestSavedDebugInfo(unittest.TestCase):
    def test_the_phone_record_is_read_whole(self):
        log = (BASE + ENGINE +
               'panic(cpu 0 caller 0xfffffff0273d4a10): "userspace watchdog timeout"\n'
               'Debugger message: panic\n'
               'OS version: 17.0\n'
               '21:35:13.000    <Info> TSS: Requesting SHSH\n')
        info = logcheck.walk(log, 'en')['saved_debug']
        self.assertEqual(info['exit_status'], {'state': 'reported', 'value': '0'})
        self.assertEqual(info['panic_log']['state'], 'reported')
        self.assertEqual(info['panic_log']['value'],
                         'panic(cpu 0 caller 0xfffffff0273d4a10): "userspace watchdog timeout"\n'
                         'Debugger message: panic\n'
                         'OS version: 17.0')

    def test_a_log_without_the_record_reports_nothing(self):
        # No SavedDebugInfo block at all, which is what an iTunes or 3uTools log looks
        # like. Absent is its own state, and it is not the same answer as "no panic".
        info = logcheck.walk(BASE, 'en')['saved_debug']
        self.assertEqual(info['exit_status']['state'], 'absent')
        self.assertEqual(info['panic_log']['state'], 'absent')
        self.assertEqual(info['panic_log']['value'], '')

    def test_the_wording_for_absent_is_not_reported_in_every_language(self):
        catalog = i18n.catalog()
        for code in catalog.codes:
            wording = catalog.t('Не сообщено', code)
            self.assertTrue(wording.strip(), code)
            if code != catalog.source:
                self.assertNotEqual(wording, 'Не сообщено', code)

    def test_an_empty_value_is_not_reported_as_a_clean_phone(self):
        log = ('21:35:12.500    <Info> Previous restore exit status:\n'
               '21:35:12.502    <Info> Panic log is available:\n'
               '21:35:13.000    <Info> TSS: Requesting SHSH\n')
        info = logcheck.saved_debug(log)
        self.assertEqual(info['exit_status']['state'], 'empty')
        self.assertEqual(info['panic_log']['state'], 'empty')

    def test_the_record_is_read_even_with_no_checkpoints(self):
        # The phone that will not boot is exactly the log with no checkpoint lines, so
        # the record has to arrive without them.
        log = '21:35:12.500    <Info> Previous restore exit status: -1\n'
        result = logcheck.walk(log, 'en')
        self.assertEqual(result['stages'], [])
        self.assertEqual(result['saved_debug']['exit_status'], {'state': 'reported', 'value': '-1'})


class TheCorrectionsLayer(unittest.TestCase):
    """Rows the workbook gets wrong are corrected in one place, with the reason, and stay corrected.

    The workbook remains the source: data/checkpoints_corrections.json is applied by
    tools/gen_checkpoints.py, so a regeneration cannot quietly bring a wrong label back.
    """

    def test_the_two_rows_the_workbook_gets_wrong_are_corrected(self):
        row = DATA['checkpoints']['1330']
        self.assertEqual(row['namespace'], 'Restore')
        self.assertIn('Stockholm', row['gloss'])
        self.assertIn('NFC', row['gloss'])
        self.assertEqual(row['identifier'], 'await_update_stockholm')
        self.assertNotIn('067BF1', DATA['checkpoints'])

    def test_every_correction_carries_its_reason_and_what_it_did(self):
        applied = DATA['meta'].get('corrections') or []
        self.assertEqual(len(applied), 4)
        for entry in applied:
            self.assertTrue(entry.get('why'), entry)
            self.assertIn(entry['result'], ('patched', 'removed', 'unchanged', 'absent'))

    def test_the_corrections_file_is_the_record_of_why(self):
        import json
        from pathlib import Path
        data = json.loads(Path('data/checkpoints_corrections.json').read_text(encoding='utf-8'))
        codes = {entry['code'] for entry in data['corrections']}
        self.assertEqual(codes, {'0x1330', '0x067B-F1', '0x132A-S', '0x132A-D'})
        for entry in data['corrections']:
            self.assertGreater(len(entry.get('why', '')), 80, entry['code'])
