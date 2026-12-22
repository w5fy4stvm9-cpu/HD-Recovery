"""The NAND identity card reports what the phone published, and nothing else."""
import plistlib
import unittest

import nandidentity as n


def answer(values):
    return {'state': 'reported', 'node': 'ASPStorage', 'values': values,
            'raw': plistlib.dumps(values).decode('latin-1') if False else plistlib.dumps(values)}


class Identity(unittest.TestCase):
    def test_a_node_that_names_the_four_fields_is_reported_with_its_keys(self):
        values = {'NANDVendor': 'SanDisk', 'NANDModel': 'SDMAB3', 'NANDFirmware': '0100',
                  'NVMe Serial Number': 'ABC123'}
        got = n.read('/engine', entry=lambda root, node: answer(values))
        self.assertEqual(got['state'], 'reported')
        self.assertEqual({row['field']: row['value'] for row in got['rows']},
                         {'vendor': 'SanDisk', 'model': 'SDMAB3', 'firmware': '0100', 'serial': 'ABC123'})
        self.assertEqual(got['missing'], [])

    def test_a_field_the_phone_does_not_publish_stays_empty_and_is_listed(self):
        got = n.read('/engine', entry=lambda root, node: answer({'NANDVendor': 'Kioxia'}))
        rows = {row['field']: row for row in got['rows']}
        self.assertEqual(rows['vendor']['value'], 'Kioxia')
        self.assertEqual(rows['model']['value'], '')
        self.assertEqual(sorted(got['missing']), ['firmware', 'model', 'serial'])

    def test_the_keys_the_phone_does_carry_are_kept_for_the_next_build(self):
        got = n.read('/engine', entry=lambda root, node: answer({'SomethingNew': 'x'}))
        self.assertIn('SomethingNew', got['seen'])

    def test_a_phone_that_answers_nothing_says_so_and_names_what_it_tried(self):
        got = n.read('/engine', entry=lambda root, node: {'state': 'absent', 'node': node, 'values': {}})
        self.assertEqual(got['state'], 'absent')
        self.assertEqual(got['tried'], list(n.NODES))
        self.assertTrue(all(row['value'] == '' for row in got['rows']))
        self.assertIn('не отдал', got['note'])

    def test_the_first_node_that_answers_is_the_one_reported(self):
        def entry(root, node):
            if node == 'AppleANS2NVMeController':
                return answer({'NANDVendor': 'Toshiba'})
            return {'state': 'absent', 'node': node, 'values': {}}
        got = n.read('/engine', entry=entry)
        self.assertEqual(got['node'], 'AppleANS2NVMeController')
        self.assertEqual(got['rows'][0]['value'], 'Toshiba')


if __name__ == '__main__':
    unittest.main()
