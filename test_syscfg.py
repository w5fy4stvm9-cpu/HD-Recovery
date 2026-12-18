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
        self.assertGreaterEqual(len(files()), 19)

    def test_every_file_carries_its_provenance(self):
        for path in files():
            data = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(path.name, f"{data['board']}_{data['ios']}.json", path.name)
            # a board class ends in ap, or in dev for a development board
            self.assertRegex(data['board'], r'^[a-z]\d{2,3}[a-z]{2,5}$')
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
        lists = {}
        for path in files():
            data = json.loads(path.read_text(encoding='utf-8'))
            counts[(data['board'], data['ios'])] = data['syscfg_fields']
            lists[(data['board'], data['ios'])] = data['syscfg']
        self.assertEqual(counts[('n61ap', '12.5.8')], 47)
        self.assertEqual(counts[('n71ap', '15.8.8')], 61)
        self.assertEqual(counts[('d10ap', '15.8.8')], 72)
        self.assertEqual(counts[('d22ap', '16.7.16')], 78)
        self.assertEqual(counts[('d53gap', '15.5')], 71)
        self.assertEqual(counts[('d53gap', '14.1')], 70)
        self.assertEqual(counts[('d331ap', '12.0')], 69)
        self.assertEqual(counts[('d22ap', '12.0')], 68)
        # stable inside an era: the A8 list does not move across the builds it has
        self.assertEqual(lists[('n61ap', '11.4.1')], lists[('n61ap', '12.4.1')])
        self.assertEqual(lists[('n61ap', '12.4.1')], lists[('n61ap', '12.5.8')])
        # and it does move across the 12/13 to 15 boundary, on A9 and on A10 alike
        self.assertNotEqual(counts[('d10ap', '13.7')], counts[('d10ap', '15.8.8')])
        added = set(lists[('d10ap', '15.8.8')]) - set(lists[('d10ap', '13.7')])
        self.assertEqual(added, set(lists[('n71ap', '15.8.8')]) - set(lists[('n71ap', '12.4.1')]))
        # boards of one chip agree where they were read on the same build (A11 on 12.0 is the exception)
        for group in (('n71ap', 'n71map'), ('d10ap', 'd101ap'), ('d22ap', 'd221ap'),
                      ('d53gap', 'd53gdev', 'd53pap', 'd53pdev')):
            shared = None
            for board in group:
                ios_seen = {key[1] for key in lists if key[0] == board}
                shared = ios_seen if shared is None else (shared & ios_seen)
            for ios in shared or set():
                first = lists[(group[0], ios)]
                for board in group[1:]:
                    self.assertEqual(first, lists[(board, ios)], (group[0], board, ios))
        # except A11, where two boards on the same build do not agree
        self.assertNotEqual(lists[('d22ap', '12.0')], lists[('d331ap', '12.0')])

    def test_a_later_chip_does_not_mean_more_fields(self):
        """No single rule predicts the count: the chip moves it a lot at one era and the wrong way at another."""
        counts = {}
        for path in files():
            data = json.loads(path.read_text(encoding='utf-8'))
            counts[(data['board'], data['ios'])] = data['syscfg_fields']
        # a later chip with fewer fields than an earlier one on a later iOS
        self.assertLess(counts[('d53gap', '15.5')], counts[('d10ap', '15.8.8')])
        self.assertLess(counts[('d53gap', '15.5')], counts[('d22ap', '16.7.16')])
        # and at one era the chip moves it a long way: iOS 12 runs from the 6 to the XS Max
        self.assertEqual(counts[('n61ap', '12.4.1')], 47)
        self.assertGreater(counts[('d331ap', '12.0')] - counts[('n61ap', '12.4.1')], 20)
        # the same chip on two boards is not the same list
        self.assertNotEqual(counts[('d22ap', '12.0')], counts[('d331ap', '12.0')])


if __name__ == '__main__':
    unittest.main()
