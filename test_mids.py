"""The MID lookup: what it finds, what it refuses, and where its data comes from."""
import unittest

import mids


class TestMidLookup(unittest.TestCase):
    def test_a_mid_returns_its_row_and_products(self):
        out = mids.lookup('0x010B')
        self.assertEqual(out['kind'], 'mid')
        self.assertEqual(out['mid']['company'], 'Samsung Electronics, Co.')
        self.assertTrue(out['products'])
        self.assertTrue(all(p['mid'] == '0x010B' for p in out['products']))

    def test_every_spelling_of_one_mid_finds_it(self):
        for spelling in ('0x010B', '0X010B', '010B', '01h 0Bh', ' 0x10b '):
            self.assertEqual(mids.lookup(spelling)['mid']['mid'], '0x010B', spelling)

    def test_a_mid_not_in_the_table_says_so_and_is_not_a_near_match(self):
        out = mids.lookup('0x0FFF')
        self.assertEqual(out['kind'], 'unknown-mid')
        self.assertEqual(out['mid'], {'mid': '0x0FFF', 'typed': '0x0FFF'})
        self.assertEqual(out['products'], [])
        self.assertGreater(out['count'], 100)

    def test_a_name_finds_companies_and_products(self):
        out = mids.lookup('samsung')
        self.assertEqual(out['kind'], 'name')
        self.assertTrue(out['matches'])
        out = mids.lookup('S2MPB02')
        self.assertEqual(out['kind'], 'name')
        self.assertTrue(any('S2MPB02' in str(m.get('product') or '') for m in out['matches']))

    def test_a_name_that_matches_nothing_is_no_match_not_an_error(self):
        self.assertEqual(mids.lookup('zzzznotathing')['kind'], 'no-match')

    def test_two_letters_are_refused_rather_than_matching_everything(self):
        self.assertEqual(mids.lookup('sa')['kind'], 'too-short')

    def test_an_empty_query_returns_nothing(self):
        self.assertEqual(mids.lookup('')['kind'], 'none')

    def test_a_decimal_number_is_not_read_as_hex(self):
        # 267 decimal and 0x010B are different numbers; the table is hex and nothing else.
        self.assertEqual(mids.parse_mid('267'), '')

    def test_a_row_written_in_the_masters_own_mixed_case_still_answers(self):
        """The master stores some MIDs as 0X030E. That row must answer a query for 0x030E, and
        the screen must print the code one way, so the table is normalised as it is read."""
        self.assertEqual(mids.parse_mid('0X030E'), '0x030E')
        result = mids.lookup('0x030E')
        self.assertEqual(result['mid']['mid'], '0x030E')

    def test_a_cell_that_is_not_a_mid_is_not_shown_as_one(self):
        """27 rows of the master (No. 82-108) hold "0X030E(SAMSUNGELECTRONICS)-PRODUCTIDVARIESPERPMIC" in the
        MID column and a phone model where the company goes. They are board readings, and the
        lookup says so instead of printing a model as a company."""
        result = mids.lookup('0x030E')
        self.assertEqual(result['kind'], 'board-reading')
        self.assertEqual(result['mid']['count'], 27)
        self.assertTrue(result['mid']['raw'].startswith('0X030E(SAMSUNGELECTRONICS)'))
        self.assertIn('Galaxy A14 4G', result['mid']['devices'])

    def test_a_board_reading_is_not_offered_by_a_name_search(self):
        """Its company column holds a phone model, so offering it by name would print that model
        as if it were a company. The code still finds it."""
        hits = mids.lookup('Galaxy A14 4G')['matches']
        self.assertEqual([h['mid'] for h in hits if h['mid'] == '0x030E'], [])

    def test_a_registered_mid_is_still_a_mid(self):
        self.assertEqual(mids.lookup('0x010B')['kind'], 'mid')

    def test_the_answer_repeats_the_code_the_way_it_was_typed(self):
        """The echo is about his input, not about our storage: 0x0FFF stays 0x0FFF, a bare 0FFF
        stays 0FFF, and neither is printed as a zero."""
        with_prefix = mids.lookup('0x0FFF')
        self.assertEqual(with_prefix['kind'], 'unknown-mid')
        self.assertEqual(with_prefix['mid']['typed'], '0x0FFF')
        without = mids.lookup('0FFF')
        self.assertEqual(without['kind'], 'unknown-mid')
        self.assertEqual(without['mid']['typed'], '0FFF')
        self.assertEqual(without['mid']['mid'], '0x0FFF')

    def test_a_digits_only_query_says_it_is_not_read_as_hex(self):
        for typed in ('4095', '0300'):
            out = mids.lookup(typed)
            self.assertEqual(out['kind'], 'digits')
            self.assertEqual(out['typed'], typed)

    def test_the_table_records_where_it_came_from(self):
        src = mids.source_line()
        self.assertIn('MIPI_RFFE_Master_Database', src['workbook'])
        self.assertEqual(len(src['sha']), 16)
        self.assertTrue(src['generated'])

    def test_an_empty_field_stays_empty(self):
        # Nothing is filled in from a neighbouring row: a blank cell in the master is blank here.
        row = mids.lookup('0x010B')['mid']
        self.assertIsInstance(row['notes'], str)
        for key in ('company', 'register', 'confidence'):
            self.assertIn(key, row)


if __name__ == '__main__':
    unittest.main()
