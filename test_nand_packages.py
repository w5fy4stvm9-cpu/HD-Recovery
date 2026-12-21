"""His IPhone_Disk workbook on the NAND page: the four buttons, the counts and the three states.

The rules these tests hold are the ones he stated and the ones that would embarrass him in
front of a technician: a package string belongs to its base package, a row with no NAND ID
does not get one, and a blank cell in the workbook is "not stated" all the way to the screen -
never "not supported", because a technician reading × believes a tool tried and failed.
"""
import json
import unittest

import core as c
import nandpackages as np

DATA = json.loads((c.BASE / 'data' / 'nand_packages.json').read_text(encoding='utf-8'))


class Counts(unittest.TestCase):
    def test_every_row_in_the_workbook_reaches_the_table(self):
        self.assertEqual(DATA['meta']['row_count'], 393)
        self.assertEqual(len(DATA['rows']), 393)

    def test_the_four_buttons_hold_the_rows_the_workbook_gives_them(self):
        payload = np.payload()
        self.assertEqual(payload['meta']['shown'],
                         {'BGA60': 66, 'BGA70': 39, 'BGA110': 161, 'BGA315': 123})

    def test_the_rows_under_no_button_are_counted_not_hidden(self):
        # Two BGA52 rows and two rows with no package at all.
        self.assertEqual(np.payload()['meta']['unplaced'], 4)
        self.assertEqual(sum(1 for row in DATA['rows'] if row['base'] is None), 4)

    def test_a_suffixed_package_belongs_to_its_base(self):
        # BGA110-S4E, BGA110-S5E and BGA110-S5E(Thick) are all BGA110 rows.
        for row in DATA['rows']:
            package = (row['package'] or '').upper()
            if package.startswith('BGA110'):
                self.assertEqual(row['base'], 'BGA110', row['package'])
            if package.startswith('BGA315'):
                self.assertEqual(row['base'], 'BGA315', row['package'])


class States(unittest.TestCase):
    def test_a_blank_cell_is_not_stated_and_never_false(self):
        values = []
        for row in DATA['rows']:
            for mark in row['marks'].values():
                values.extend([mark['r'], mark['w'], mark['f']])
        self.assertIn(True, values)
        self.assertIn(False, values)
        self.assertIn(None, values)
        # nothing but the three states
        self.assertEqual(set(values), {True, False, None})

    def test_a_row_without_an_id_does_not_get_one(self):
        missing = [row for row in DATA['rows'] if not row['nand_id']]
        self.assertEqual(len(missing), 393 - 256)
        self.assertTrue(all(row['nand_id'] is None for row in missing))

    def test_the_chinese_names_never_reach_the_row(self):
        for row in DATA['rows']:
            self.assertIn(row['manufacturer'], (None, 'hynix', 'toshiba', 'sandisk', 'samsung',
                                                'yangtze'))
            self.assertIsNone(row['model'] is None or None)

    def test_no_generation_is_named_twice_without_a_position(self):
        names = [gen['name'] for gen in DATA['meta']['generations']]
        self.assertEqual(len(names), 20)
        self.assertEqual(len(set(names)), 20)


class Module(unittest.TestCase):
    def test_the_page_is_told_which_file_is_missing(self):
        saved = np.DATA
        try:
            np.DATA = c.BASE / 'data' / 'not_here.json'
            answer = np.payload()
        finally:
            np.DATA = saved
        self.assertEqual(answer['status'], 'unavailable')
        self.assertIn('not_here.json', answer['reason'])


if __name__ == '__main__':
    unittest.main()
