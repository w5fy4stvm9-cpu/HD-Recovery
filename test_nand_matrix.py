"""The NAND_Query table the NAND page draws is his sheet's, and it is never invented.

The page used to hold only a part-number lookup; he asked for the table he keeps outside
the program, with a column per model family and RW and Format in each cell. The rows come
from a file generated from his live Google Sheet (`tools/build_nand_matrix.py`), so these
tests check the shape the page depends on and the one rule that matters at the bench:
a cell is only filled with a value the sheet states, and a blank cell is unknown.
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import i18n
import nandmatrix

DATA = json.loads(nandmatrix.DATA.read_text(encoding='utf-8'))
CODES = {'rf', 'r', 'x'}


class TheShippedTable(unittest.TestCase):
    def test_it_is_the_generated_schema_and_says_where_it_came_from(self):
        self.assertEqual(DATA['meta']['schema'], 'nand-query/1')
        self.assertIn('NAND_Compatibility_Master', DATA['meta']['source_file'])
        self.assertTrue(DATA['meta']['generated'])

    def test_the_counts_the_page_prints_match_the_rows(self):
        self.assertEqual(DATA['meta']['row_count'], len(DATA['rows']))
        self.assertEqual(DATA['meta']['rows_with_matrix_data'],
                         sum(1 for row in DATA['rows'] if row.get('gen')))
        self.assertEqual(len(DATA['rows']), 454)
        self.assertEqual(DATA['meta']['rows_with_matrix_data'], 135)

    def test_every_row_names_a_part(self):
        for row in DATA['rows']:
            self.assertTrue(str(row.get('model') or '').strip(), row)

    def test_every_cell_uses_a_code_the_key_explains(self):
        for row in DATA['rows']:
            for family, code in (row.get('gen') or {}).items():
                self.assertIn(code, CODES, (row['model'], family, code))
        self.assertEqual(set(DATA['meta']['codes']), CODES)

    def test_every_cell_names_a_column_the_header_can_draw(self):
        families = {generation['id'] for generation in DATA['generations']}
        for row in DATA['rows']:
            for family in (row.get('gen') or {}):
                self.assertIn(family, families, (row['model'], family))

    def test_each_generation_says_what_it_is(self):
        seen = set()
        for generation in DATA['generations']:
            for field in ('id', 'label', 'devices', 'soc', 'platform'):
                self.assertTrue(generation.get(field), (generation.get('id'), field))
            self.assertNotIn(generation['id'], seen, 'two columns share one id')
            seen.add(generation['id'])
        self.assertEqual(len(seen), 19)
        # His page stops at the phone families; the Mac ones are a group of their own and the
        # page keeps them behind a checkbox instead of widening every look at the table.
        platforms = [generation['platform'] for generation in DATA['generations']]
        self.assertEqual(platforms.count('Mac'), 5)

    def test_the_codes_carry_both_answers_the_page_prints(self):
        codes = DATA['meta']['codes']
        self.assertTrue(codes['rf']['rw'] and codes['rf']['fmt'])
        self.assertTrue(codes['r']['rw'] and not codes['r']['fmt'])
        self.assertFalse(codes['x']['rw'] or codes['x']['fmt'])
        for code in codes.values():
            self.assertTrue(code.get('master'), 'a code with no symbol cannot go in the key')

    def test_the_file_stays_small_enough_to_send_to_the_page(self):
        # The page asks for this once, through the bridge. It is a table, not a library: a
        # regeneration that doubles it is a mistake worth seeing before it ships.
        self.assertLess(nandmatrix.DATA.stat().st_size, 200 * 1024)


class ThePageSide(unittest.TestCase):
    def test_the_payload_is_the_table_and_says_it_is_ready(self):
        answer = nandmatrix.payload()
        self.assertEqual(answer['status'], 'ok')
        self.assertEqual(len(answer['rows']), 454)
        self.assertTrue(answer['generations'])
        self.assertEqual(answer['meta']['codes'], DATA['meta']['codes'])

    def test_the_window_hands_the_page_the_same_table(self):
        from app import Studio
        answer = Studio().nand_matrix()
        self.assertEqual(answer['status'], 'ok')
        self.assertEqual(len(answer['rows']), len(DATA['rows']))

    def test_a_copy_without_the_file_says_which_file_it_looked_for(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / 'nand_matrix.json'
            with patch.object(nandmatrix, 'DATA', missing):
                self.assertFalse(nandmatrix.available())
                answer = nandmatrix.payload()
        self.assertEqual(answer['status'], 'unavailable')
        self.assertEqual(answer['missing_path'], str(missing))
        self.assertEqual(answer['reason'], nandmatrix.MISSING_DATA)

    def test_the_missing_file_sentence_is_a_catalogue_key(self):
        # The page prints it, so every language has to carry it.
        values = i18n.catalog().strings.get(nandmatrix.MISSING_DATA)
        self.assertTrue(values, 'the sentence is not in translations.json')
        for language in ('en', 'zh', 'ar', 'es', 'pt', 'vi'):
            self.assertTrue(str(values.get(language, '')).strip(), language)

    def test_an_empty_file_is_not_an_empty_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / 'nand_matrix.json'
            empty.write_text('{"meta":{}, "rows":[], "generations":[]}', encoding='utf-8')
            with patch.object(nandmatrix, 'DATA', empty):
                answer = nandmatrix.payload()
        self.assertEqual(answer['status'], 'unavailable', 'an empty table reads as "nothing fits"')


if __name__ == '__main__':
    unittest.main()
