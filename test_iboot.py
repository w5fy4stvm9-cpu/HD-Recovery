"""The iBoot layer: a code never gets one answer when the sources disagree."""
import unittest
import iboot


class TestParsing(unittest.TestCase):
    def test_a_bare_code(self):
        self.assertEqual(iboot.parse_code('190'), 190)
        self.assertEqual(iboot.parse_code(' 79 '), 79)

    def test_a_code_with_its_offset(self):
        self.assertEqual(iboot.parse_code('190:245'), 190)
        self.assertEqual(iboot.parse_code('iBoot Panic :190'), 190)
        self.assertEqual(iboot.parse_code('SOCD report: iBoot Panic :245'), 245)

    def test_a_hex_value_is_a_crash_log_and_not_a_code(self):
        # iBoot codes are decimal; a 0x value belongs to a panic-full report, not to this table
        for text in ('0xBE', '0xbe', '0XBE', '0x911'):
            self.assertEqual(iboot.parse_code(text), 0, text)
            self.assertTrue(iboot.is_crash_log(text), text)
            self.assertTrue(iboot.lookup(text)['crash_log'], text)
        self.assertFalse(iboot.is_crash_log('224'))
        self.assertFalse(iboot.is_crash_log('190:245'))

    def test_nothing_that_is_not_a_code(self):
        for text in ('', '   ', 'hello', 'no digits here'):
            self.assertEqual(iboot.parse_code(text), 0, text)


class TestTheNine(unittest.TestCase):
    def test_the_conflicts_keep_every_reading(self):
        # 536 is not in this list: it is settled as a source line number, and a proven answer
        # replaces the alternatives instead of standing beside them.
        for code in ('2321', '206', '109', '226', '190', '224', '79', '258'):
            answer = iboot.lookup(code)
            self.assertTrue(answer['known'], code)
            self.assertTrue(answer['conflict'], code)
            self.assertGreaterEqual(len(answer['readings']), 2, code)
            sources = {item['source'] for item in answer['readings']}
            self.assertGreaterEqual(len(sources), 2, (code, sources))

    def test_190_carries_all_of_its_meanings(self):
        """The worst case: two internal readings, a registry reading and a real log."""
        answer = iboot.lookup('190')
        meanings = ' '.join(item['meaning'] for item in answer['readings'])
        for needle in ('NAND', 'I2C', 'AOP', 'DDR'):
            self.assertIn(needle, meanings, needle)
        self.assertIn('SMC', meanings)
        self.assertTrue(any(item['source'] == 'case' for item in answer['readings']))

    def test_no_reading_is_presented_as_the_answer(self):
        answer = iboot.lookup('224')
        self.assertNotIn('answer', answer)
        self.assertTrue(answer['settle'])

    def test_a_single_source_code_is_not_a_conflict(self):
        answer = iboot.lookup('512')
        self.assertTrue(answer['known'])
        self.assertFalse(answer['conflict'])
        self.assertEqual(len(answer['readings']), 1)
        self.assertEqual(answer['readings'][0]['source'], 'numeric')

    def test_a_code_nobody_has_says_so(self):
        answer = iboot.lookup('999999')
        self.assertFalse(answer['known'])
        self.assertEqual(answer['readings'], [])


class TestTheOtherTables(unittest.TestCase):
    def test_the_phrases_carry_a_boot_stage(self):
        phrases = iboot.strings()
        self.assertGreater(len(phrases), 70)
        self.assertTrue(all(item['stage'] for item in phrases))

    def test_the_file_map_is_reference(self):
        rows = iboot.filemap()
        self.assertTrue(rows)
        self.assertTrue(all(item['file'] for item in rows))


class TestTheModelIsPartOfTheKey(unittest.TestCase):
    def test_a_chip_and_a_t_number_and_a_cpid_all_reach_the_family(self):
        for text in ('A16', 'a16', 'T8120', '0x8120', '8120'):
            self.assertEqual(iboot.resolve_model(text)['chips'], ['A16'], text)

    def test_a_family_name_reaches_its_chip_from_the_sheets(self):
        self.assertEqual(iboot.resolve_model('iPhone 13')['chips'], ['A15'])
        self.assertEqual(iboot.resolve_model('iPhone 13 Family')['chips'], ['A15'])

    def test_a_product_type_says_the_sheets_do_not_carry_it(self):
        answer = iboot.resolve_model('iPhone14,7')
        self.assertEqual(answer['kind'], 'product_type')
        self.assertEqual(answer['chips'], [])
        self.assertEqual(answer['reason'], 'product_type_not_in_sources')

    def test_a_cpid_apple_has_read_gets_apple_and_the_sheets_are_corrected(self):
        answer = iboot.resolve_model('0x8020')
        self.assertFalse(answer['conflict'])
        self.assertEqual(answer['chips'], ['A12'])
        self.assertEqual([row['product_type'] for row in answer['apple']],
                         ['iPhone11,2', 'iPhone11,4', 'iPhone11,6', 'iPhone11,8'])
        self.assertEqual(answer['readings'], [])          # not shown beside the answer
        self.assertTrue(answer['corrected'])              # recorded, not dropped silently

    def test_a_cpid_apple_has_not_read_keeps_its_sheet_reading(self):
        answer = iboot.resolve_model('0x8025')
        self.assertFalse(answer.get('apple'))
        self.assertEqual({row['source'] for row in answer['readings']}, {'bootstage'})
        self.assertEqual(answer.get('corrected') or [], [])

    def test_536_is_a_source_line_and_not_a_conflict(self):
        answer = iboot.lookup('536')
        self.assertFalse(answer['conflict'])
        self.assertEqual(answer['settled']['answer'], 'source_line')
        lines = [item['line'] for item in answer['settled']['evidence']]
        self.assertEqual(lines, ['c8d5b655d2ecb93d:536', '13cf2b5c8b4ce76:179'])
        self.assertEqual(len(answer['readings']), 2)      # his workbook rows are kept

    def test_the_two_sheets_disagree_from_a14_up(self):
        by_sheet = {}
        for row in iboot.models():
            by_sheet.setdefault(row['chip'], set()).add(row['cpid'])
        self.assertEqual(by_sheet['A15'], {'8025', '8110'})
        self.assertEqual(by_sheet['A12'], {'8020'})

    def test_a_capture_names_its_own_cpid_and_nothing_else(self):
        self.assertEqual(iboot.derive_model('CPID:8120 BDID:04'), '0x8120')
        self.assertEqual(iboot.derive_model('no counter here'), '')

    def test_a_reading_scoped_to_another_soc_is_out_of_scope(self):
        answer = iboot.lookup('512', 'A15')
        self.assertEqual(answer['in_scope'], [])
        self.assertEqual(len(answer['out_of_scope']), 1)
        self.assertEqual(answer['out_of_scope'][0]['scope_state'], 'out')

    def test_the_same_code_is_in_scope_for_the_soc_it_names(self):
        answer = iboot.lookup('512', 'A16')
        self.assertEqual(len(answer['in_scope']), 1)
        self.assertEqual(answer['out_of_scope'], [])

    def test_no_model_groups_by_scope_and_blends_nothing(self):
        answer = iboot.lookup('190')
        self.assertTrue(answer['groups'])
        labels = [group['scope'] for group in answer['groups']]
        self.assertTrue(any('A1' in label for label in labels), labels)
        self.assertTrue(any(label == '' for label in labels), labels)

    def test_a_model_independent_reading_is_not_a_model_claim(self):
        answer = iboot.lookup('190', 'A15')
        sources = {item['source']: item['scope_state'] for item in answer['readings']}
        self.assertEqual(sources['master'], 'any')
