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

    def test_hex_in_either_case(self):
        self.assertEqual(iboot.parse_code('0xBE'), 190)
        self.assertEqual(iboot.parse_code('0xbe'), 190)
        self.assertEqual(iboot.parse_code('0XBE'), 190)

    def test_nothing_that_is_not_a_code(self):
        for text in ('', '   ', 'hello', 'no digits here'):
            self.assertEqual(iboot.parse_code(text), 0, text)


class TestTheNine(unittest.TestCase):
    def test_the_conflicts_keep_every_reading(self):
        for code in ('2321', '206', '109', '226', '190', '224', '536', '79', '258'):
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
            self.assertEqual(iboot.model_soc(text), 'A16', text)

    def test_a_product_type_is_not_guessed_at(self):
        self.assertEqual(iboot.model_soc('iPhone14,7'), '')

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
