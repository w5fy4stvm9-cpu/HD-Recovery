"""The SysCfg field lists are Apple's, and every file says where it was read from.

Reference data, not used by the program yet: these tests exist so a hand edit cannot quietly
change a list or drop the provenance from one.
"""
import json
import re
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent
FOLDER = BASE / 'syscfg'


def files():
    return sorted(path for path in FOLDER.glob('*.json')
                  if path.name not in ('index.json', 'plan.json'))


class TestSyscfgLists(unittest.TestCase):
    def test_there_are_lists_to_check(self):
        self.assertGreaterEqual(len(files()), 7)

    def test_every_file_carries_its_provenance(self):
        for path in files():
            data = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(path.name, f"{data['board']}_{data['ios']}.json", path.name)
            self.assertRegex(data['board'], r'^[a-z]\d{2,3}[a-z]{0,3}ap$')
            self.assertTrue(data['ios'], path.name)
            self.assertTrue(data['build'], path.name)
            self.assertIn('updates.cdn-apple.com', data['ipsw'], path.name)
            self.assertIn(data['board'], data['member'], path.name)
            self.assertTrue(data['device_tree_version'].startswith('EmbeddedDeviceTrees-'), path.name)
            self.assertIn(data['payload_storage'], ('lzfse', 'stored'), path.name)
            self.assertTrue(data['read_at'], path.name)

    def test_every_list_is_whole_and_is_syscfg_paths(self):
        for path in files():
            data = json.loads(path.read_text(encoding='utf-8'))
            names = data['syscfg']
            self.assertEqual(names, sorted(names), path.name)
            self.assertEqual(len(names), len(set(names)), path.name)
            self.assertEqual(len(names), data['syscfg_fields'], path.name)
            for name in names:
                self.assertTrue(name.startswith('syscfg/'), (path.name, name))
                self.assertGreater(len(name), len('syscfg/'), (path.name, name))
                self.assertNotIn(' ', name, (path.name, name))

    def test_the_index_agrees_with_the_files(self):
        index = json.loads((FOLDER / 'index.json').read_text(encoding='utf-8'))
        rows = {(row['board'], row['ios']): row for row in index['reads']}
        for path in files():
            data = json.loads(path.read_text(encoding='utf-8'))
            key = (data['board'], data['ios'])
            self.assertIn(key, rows, path.name)
            self.assertEqual(rows[key]['syscfg_fields'], data['syscfg_fields'], path.name)
            self.assertEqual(rows[key]['build'], data['build'], path.name)

    def test_a_chip_is_not_turned_back_into_a_model(self):
        # the models a board belongs to come from Apple's own table, not from the IPSW's name
        for path in files():
            data = json.loads(path.read_text(encoding='utf-8'))
            self.assertIsInstance(data['models'], list, path.name)
            for model in data['models']:
                self.assertRegex(model, r'^iPhone\d{1,2},\d{1,2}$', path.name)

    def test_the_known_generations_are_where_they_were(self):
        counts = {}
        for path in files():
            data = json.loads(path.read_text(encoding='utf-8'))
            counts[(data['board'], data['ios'])] = data['syscfg_fields']
        self.assertEqual(counts[('n61ap', '12.5.8')], 47)
        self.assertEqual(counts[('n71ap', '15.8.8')], 61)
        self.assertEqual(counts[('d10ap', '15.8.8')], 72)
        self.assertEqual(counts[('d22ap', '16.7.16')], 78)
        # the set moves between iOS versions on the same board, which is why both are kept
        self.assertNotEqual(counts[('d10ap', '13.7')], counts[('d10ap', '15.8.8')])


if __name__ == '__main__':
    unittest.main()
