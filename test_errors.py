"""The Errors view: parsing, candidates, flags, and the promise that it never gates a restore."""
import json
import re
import unittest

import core as c
import errorcodes
import i18n
from app import Studio

DATA = json.loads((c.BASE / 'error_codes.json').read_text(encoding='utf-8'))
CODES = {entry['code']: entry for entry in DATA['codes']}
PANIC = ['79', '109', '190', '224', '258', '2321']
CONFLICTED = ['4013', '4014', '4015', '14', '9', '56', '3', '-10', '1110', '1113', '53', '75']


class TestParsing(unittest.TestCase):
    def test_a_bare_code(self):
        self.assertEqual(errorcodes.extract('4013'), ['4013'])

    def test_a_negative_code(self):
        self.assertEqual(errorcodes.extract('-9800'), ['-9800'])

    def test_a_list_of_codes(self):
        self.assertEqual(errorcodes.extract('4013, 14'), ['4013', '14'])

    def test_a_pasted_log_line(self):
        line = '2026-12-11 21:04:11.902 [0x1f5] iTunes Restore: error 4013 writing filesystem'
        self.assertEqual(errorcodes.extract(line), ['4013'])

    def test_a_code_named_after_the_word_code(self):
        self.assertEqual(errorcodes.extract('AMRError code: -9800'), ['-9800'])

    def test_noise_is_not_a_code(self):
        self.assertEqual(errorcodes.extract('iOS 17.2 · IPSW 7.4 GB · 68% done · ECID 1234567890123'), [])

    def test_hex_is_not_a_decimal_code(self):
        # 0x226 is 550, not 226; 0xE0 is not 224. The two are never folded together.
        self.assertEqual(int('0x226', 16), 550)
        self.assertEqual(errorcodes.extract('registry 0x226'), [])
        self.assertEqual(errorcodes.extract('iBoot Panic 0xE0'), [])
        self.assertEqual(errorcodes.extract('panic 0x4F at 0x1000000'), [])
        # the decimal form still reads, including the way the log prints it
        self.assertEqual(errorcodes.extract('iBoot Panic :224'), ['224'])

    def test_the_hex_pairing_the_source_got_wrong(self):
        for decimal, printed in ((79, '0x4F'), (109, '0x6D'), (190, '0xBE'),
                                 (224, '0xE0'), (258, '0x102'), (2321, '0x911')):
            self.assertEqual(int(printed, 16), decimal, printed)
        for wrong in ('0x204', '0x208', '0x20A'):
            self.assertNotIn(int(wrong, 16), (109, 190, 224))

    def test_a_timestamp_is_not_a_code(self):
        self.assertEqual(errorcodes.extract('21:04:11 restore started'), [])
        self.assertEqual(errorcodes.extract('23:40'), [])

    def test_an_unknown_code_is_still_reported(self):
        self.assertEqual(errorcodes.extract('error 9999'), ['9999'])

    def test_empty_input(self):
        self.assertEqual(errorcodes.extract('   '), [])
        self.assertEqual(errorcodes.extract(None), [])

    def test_the_same_code_twice_is_reported_once(self):
        self.assertEqual(errorcodes.extract('error 4013 then error 4013'), ['4013'])


class TestData(unittest.TestCase):
    def test_every_code_can_be_read(self):
        for code, entry in CODES.items():
            if entry['boundary']:
                continue
            self.assertTrue(entry['domains'], f'{code} has no candidate domain')
            self.assertTrue(entry['action'], f'{code} has no technician action')

    def test_competing_candidates_are_never_collapsed(self):
        for code in CONFLICTED:
            names = ' / '.join(domain['name'] for domain in CODES[code]['domains'])
            parts = [part for part in re.split(r'\s*/\s*', names) if part]
            self.assertGreaterEqual(len(parts), 2, f'{code} collapsed to one hint: {names}')
        # 4013 keeps all three documented readings, the third naming six parts
        self.assertEqual(len(CODES['4013']['domains']), 3)
        self.assertEqual(len(re.split(r'\s*/\s*', CODES['4013']['domains'][2]['name'])), 6)

    def test_each_candidate_keeps_the_context_that_separates_it(self):
        contexts = [domain['context'] for domain in CODES['1113']['domains']]
        self.assertEqual(len(contexts), len(set(contexts)), 'candidates need distinct context')

    def test_blocking_means_a_hardware_candidate(self):
        for code, entry in CODES.items():
            hardware = [domain for domain in entry['domains'] if domain['class'] == 'hardware']
            self.assertEqual(entry['blocking'], bool(hardware), code)
            self.assertEqual(entry['blocking_reason'], hardware[0]['name'] if hardware else None, code)

    def test_environment_and_server_codes_stay_informational(self):
        for code in ('3194', '-9800', '-100', '75', '-9000'):
            self.assertFalse(CODES[code]['blocking'], code)

    def test_panic_readings_survive_the_review(self):
        def names(code, language='en'):
            return [item['name'] for item in errorcodes.lookup(code, language)['codes'][0]['readings']]
        self.assertEqual(names('190')[0], 'AOP / sensor hub')
        self.assertIn('NAND', names('190'))
        self.assertEqual(names('224'), ['PMIC / i2c0'])
        self.assertEqual(names('109'), ['NAND (recognised, not verified)'])
        self.assertEqual(names('190', 'ar')[0], 'AOP / مركز المستشعرات')

    def test_every_entry_says_where_it_came_from(self):
        for code, entry in CODES.items():
            self.assertTrue(entry['source'] and entry['source']['file'], code)
            self.assertTrue(entry['source']['sheet'], code)
            self.assertTrue(entry['not_apple'], code)
            self.assertTrue(entry['app_reading'], code)

    def test_the_source_names_the_file_the_sheet_and_the_label(self):
        source = errorcodes.lookup('-9800', 'en')['codes'][0]['source']
        self.assertEqual(source['file'], 'Update .xlsx')
        self.assertEqual(source['sheet'], '01_Error_Codes_Master')
        self.assertEqual(source['label'], 'SOURCE')
        self.assertIn('not confirmed by a measurement', source['meaning'])

    def test_a_quick_lookup_row_shows_no_label_it_does_not_have(self):
        source = errorcodes.lookup('-18', 'en')['codes'][0]['source']
        self.assertEqual(source['sheet'], '02_Quick_Lookup')
        self.assertIsNone(source['label'])

    def test_panic_readings_name_the_review_file_not_the_workbook(self):
        entry = CODES['224']
        self.assertEqual(entry['readings_source']['file'], 'error_codes_review.json')
        self.assertNotEqual(entry['readings_source']['file'], entry['source']['file'])
        meaning = errorcodes.lookup('224', 'en')['codes'][0]['readings_source']['meaning']
        self.assertIn('not the workbook', meaning)

    def test_no_card_claims_apple_provenance(self):
        # the only line allowed to mention Apple is the one that denies it
        for code in CODES:
            entry = errorcodes.lookup(code, 'en')['codes'][0]
            for text in (entry['app_reading'], entry['source']['meaning'],
                         entry['source']['label'], entry['source']['sheet'], entry['source']['file']):
                if text:
                    self.assertNotIn('Apple', text, code)
            self.assertIn('not Apple documentation', entry['not_apple'], code)

    def test_9800_rests_on_one_workbook_row(self):
        entry = CODES['-9800']
        self.assertEqual(entry['source']['sheet'], '01_Error_Codes_Master')
        self.assertEqual(entry['confidence'], 'источник')
        self.assertIsNone(entry['readings_source'])
        self.assertEqual({domain['source'] for domain in entry['domains']}, {'01_Error_Codes_Master'})

    def test_the_panic_note_reads_as_a_sentence(self):
        # 1.4.0 shipped an internal label here instead of the English sentence.
        for code in ('79', '109', '190', '224', '258', '2321'):
            note = errorcodes.lookup(code, 'en')['codes'][0]['boundary']
            self.assertIn('iBoot panic', note, code)
            self.assertNotIn('BOUNDARY_PANIC', note, code)

    def test_no_internal_token_is_shipped_as_text(self):
        def strings(value):
            if isinstance(value, str):
                yield value
            elif isinstance(value, dict):
                for item in value.values():
                    yield from strings(item)
            elif isinstance(value, list):
                for item in value:
                    yield from strings(item)
        # an internal key looks like BOUNDARY_PANIC; component names such as
        # NAND or EEPROM are real text and must stay allowed
        for text in strings(DATA):
            self.assertFalse(re.fullmatch(r'[A-Z][A-Z0-9]*_[A-Z0-9_]+', text), text)

    def test_the_rejected_ddr_reading_is_not_a_candidate(self):
        for code in ('109', '190', '224'):
            for item in CODES[code]['readings']:
                text = item['name'] + ' ' + (item['context'] or '')
                self.assertNotIn('DDR', text, code)
        rejected = DATA['meta']['panic_review']['rejected'][0]
        self.assertEqual(rejected['codes'], ['109', '190', '224'])
        self.assertEqual(rejected['reading'], 'DDR training')

    def test_three_panic_numbers_stay_bare_boundaries(self):
        for code in ('79', '258', '2321'):
            self.assertEqual(CODES[code]['readings'], [], code)
            self.assertTrue(CODES[code]['boundary'], code)

    def test_panic_numbers_get_no_restore_advice(self):
        for code in PANIC:
            entry = CODES[code]
            self.assertEqual(entry['domains'], [], code)
            self.assertIsNone(entry['action'], code)
            self.assertTrue(entry['boundary'], code)

    def test_no_destructive_step_survives(self):
        for code, entry in CODES.items():
            for field in ('action', 'note', 'do_not_assume'):
                text = entry[field] or ''
                for word in ('DFU', 'Fix Flash', 'erase', 'стира'):
                    self.assertNotIn(word, text, f'{code}.{field} carries {word}')

    def test_what_the_generator_dropped_is_recorded(self):
        meta = DATA['meta']
        self.assertEqual([item['code'] for item in meta['duplicates']], ['1600'])
        self.assertEqual(sorted({item['code'] for item in meta['sanitized']}),
                         ['-20', '1110', '20', '4037', '9006'])
        self.assertEqual({item['field'] for item in meta['sanitized']}, {'action', 'note'})
        self.assertTrue(meta['not_codes'])
        for entry in meta['not_codes']:
            self.assertFalse(errorcodes.WHOLE.match(entry['cell'].split('/')[0]), entry['cell'])

    def test_a_code_the_workbook_repeats_keeps_one_reading(self):
        self.assertIn('1600', CODES)
        self.assertIn('1601', CODES)
        self.assertNotEqual(CODES['1600']['action'], CODES['1601']['action'])


class TestLookup(unittest.TestCase):
    def test_english_answer(self):
        result = errorcodes.lookup('4013', 'en')
        self.assertEqual(result['codes'][0]['kind'], 'Blocking')
        self.assertEqual(result['codes'][0]['domains'][0]['name'], 'Ear Speaker Flex / I2C short')

    def test_arabic_answer(self):
        result = errorcodes.lookup('4013', 'ar')
        self.assertEqual(result['codes'][0]['kind'], 'مانع')

    def test_russian_answer_is_the_source(self):
        result = errorcodes.lookup('4013', 'ru')
        self.assertEqual(result['codes'][0]['kind'], 'Блокирующая')

    def test_unknown_code_is_named(self):
        result = errorcodes.lookup('error 9999', 'en')
        self.assertEqual(result['codes'], [])
        self.assertEqual(result['unknown'], ['9999'])

    def test_an_empty_input_asks_for_one(self):
        result = errorcodes.lookup('', 'en')
        self.assertEqual(result['codes'], [])
        self.assertEqual(result['unknown'], [])

    def test_the_answer_is_json_for_the_window(self):
        json.dumps(errorcodes.lookup('4013 14 -9800 79', 'ar'))

    def test_odd_input_does_not_raise(self):
        for text in ('error', 'x' * 5000, '0' * 40, '—', None, '4013\n14\n-100'):
            errorcodes.lookup(text, 'en')


class TestNeverGatesARestore(unittest.TestCase):
    def test_the_module_cannot_reach_the_restore_path(self):
        source = (c.BASE / 'errorcodes.py').read_text(encoding='utf-8')
        for name in ('launch_restore', 'standard_plan', 'make_plan', 'revalidate', 'require('):
            self.assertNotIn(name, source, f'errorcodes.py reaches {name}')

    def test_a_lookup_leaves_the_plan_and_the_window_state_alone(self):
        studio = Studio()
        studio._plan = 'plan-sentinel'
        studio._standard_plan = 'standard-sentinel'
        before = studio.state()
        studio.errors_lookup('4013')
        studio.errors_lookup('error 9999')
        self.assertEqual(studio._plan, 'plan-sentinel')
        self.assertEqual(studio._standard_plan, 'standard-sentinel')
        after = studio.state()
        for field in ('ready', 'standard_ready', 'busy', 'result', 'stage', 'signing'):
            self.assertEqual(before[field], after[field], field)

    def test_the_view_is_not_part_of_the_utility_dispatch(self):
        studio = Studio()
        self.assertEqual(studio.utility('errors')['ok'], False)
        self.assertEqual(studio.utility('error_codes')['ok'], False)


if __name__ == '__main__':
    unittest.main(verbosity=2)
