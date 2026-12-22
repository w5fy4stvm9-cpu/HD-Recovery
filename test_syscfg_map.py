"""His SysCfg map: twenty keys, the uncertain one still uncertain, and no value invented."""
import json
import re
import unittest

import core as c
import syscfgmap

DATA = json.loads((c.BASE / 'data' / 'syscfg_map.json').read_text(encoding='utf-8'))


class Map(unittest.TestCase):
    def test_the_page_holds_the_keys_the_workbook_holds(self):
        self.assertEqual(len(DATA['keys']), 20)
        keys = [row['key'] for row in DATA['keys']]
        for key in ('SrNm', 'MLB#', 'Batt', 'LCM#', 'NvSn'):
            self.assertIn(key, keys)

    def test_the_key_whose_type_the_file_doubts_stays_uncertain(self):
        self.assertEqual(syscfgmap.uncertain_keys(), ['LCM#'])
        row = next(row for row in DATA['keys'] if row['key'] == 'LCM#')
        self.assertIn('??', row['type'])

    def test_no_row_carries_a_value_beside_its_key(self):
        # A reference page, not a reader: nothing here may look like something the app read.
        for row in DATA['keys']:
            self.assertNotIn('value', row)
            self.assertNotIn('read', row)

    def test_the_boundary_is_the_one_device_the_file_names(self):
        self.assertEqual(DATA['meta']['evidence_device'], 'iPhone12,1 / CPID 8030')
        self.assertEqual(DATA['meta']['excluded'], 'A12/A13 BETA')

    def test_every_key_has_a_caveat(self):
        for row in DATA['keys']:
            self.assertTrue(row['caveat'], row['key'])

    def test_the_page_is_told_which_file_is_missing(self):
        saved = syscfgmap.DATA
        try:
            syscfgmap.DATA = c.BASE / 'data' / 'not_here.json'
            answer = syscfgmap.payload()
        finally:
            syscfgmap.DATA = saved
        self.assertEqual(answer['status'], 'unavailable')
        self.assertIn('not_here.json', answer['reason'])

    def test_the_accessory_table_reads_the_same_keys_as_the_map(self):
        # One read fills both cards, so a key cannot show a value in the map and a dash in
        # the accessory table on the same phone: the accessory rows must name keys this file
        # documents, and nothing else.
        html = (c.BASE / 'ui.html').read_text(encoding='utf-8')
        block = html.split('const SC_ACCESSORIES=[', 1)[1].split('];', 1)[0]
        keys = [k for k in re.findall(r"'([^']*)'\]", block) if k]
        self.assertTrue(keys)
        known = {row['key'] for row in DATA['keys']}
        for key in keys:
            self.assertIn(key, known)


if __name__ == '__main__':
    unittest.main()
