"""The storage card: two real numbers, one raw group, and two rows the phone does not give."""
import unittest
from unittest import mock

import storagerecord as s

DISK = """TotalDataCapacity: 127845212160
TotalDataAvailable: 41123456000
TotalDiskCapacity: 127845212160
AmountDataAvailable: 41123456000
"""
NAND = """<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict><key>NANDInfo</key><dict><key>pages</key><integer>1</integer></dict></dict></plist>
"""


class Base(unittest.TestCase):
    def read(self, disk=DISK, nand=(0, NAND), domains=None):
        with mock.patch.object(s.m, 'read', lambda root: domains or
                               {'disk': disk, 'battery': '', 'problems': []}), \
                mock.patch.object(s, 'nand_group', lambda root: {'rc': nand[0], 'text': nand[1]}):
            return s.record('/engine')

    def fields(self, record):
        return {field['key']: field for field in record['fields']}


class TestTheRows(Base):
    def test_the_five_rows_are_in_the_matrix_order_with_their_modes(self):
        rows = [(f['n'], f['key'], f['mode']) for f in self.read()['fields']]
        self.assertEqual(rows, [(1, 'capacity', 'U'), (2, 'per_app', 'U'),
                                (3, 'nand_group', 'U'), (4, 'nand_maker', 'U'),
                                (5, 'wear', '-')])

    def test_the_capacity_row_shows_free_of_total_and_the_four_keys_behind_it(self):
        field = self.fields(self.read())['capacity']
        self.assertEqual('read', field['state'])
        self.assertIn('свободно', str(field['extra']['value']))
        self.assertIn('TotalDataCapacity=127845212160', field['extra']['published'])
        self.assertIn('AmountDataAvailable=41123456000', field['extra']['published'])

    def test_a_silent_disk_domain_is_not_a_zero_and_not_a_full_disk(self):
        field = self.fields(self.read(disk=''))['capacity']
        self.assertEqual('no-answer', field['state'])
        self.assertEqual('source-silent', field['reason'])
        self.assertNotIn('value', field['extra'])

    def test_the_nand_group_is_shown_raw_because_its_structure_is_undocumented(self):
        field = self.fields(self.read())['nand_group']
        self.assertEqual('read', field['state'])
        self.assertIn('NANDInfo', field['extra']['raw'])
        self.assertEqual('structure-undocumented', field['extra']['note'])

    def test_a_refused_nand_group_says_the_source_was_silent(self):
        field = self.fields(self.read(nand=(1, 'No device found')))['nand_group']
        self.assertEqual('no-answer', field['state'])
        self.assertEqual('source-silent', field['reason'])

    def test_the_per_app_row_points_at_the_page_that_reads_it(self):
        field = self.fields(self.read())['per_app']
        self.assertEqual('elsewhere', field['state'])
        self.assertEqual('read-on-apps-page', field['reason'])
        self.assertEqual('per-app-on-apps-page', field['extra']['instead'])

    def test_the_nand_maker_and_wear_rows_say_why_they_are_not_here(self):
        fields = self.fields(self.read())
        self.assertEqual('not-measured-here', fields['nand_maker']['state'])
        self.assertEqual('needs-sysdiagnose', fields['nand_maker']['reason'])
        self.assertEqual('not-measurable', fields['wear']['state'])
        self.assertEqual('no-host-path', fields['wear']['reason'])
        for key in ('nand_maker', 'wear'):
            self.assertEqual('', fields[key]['value'])


class TestReadOnly(unittest.TestCase):
    def test_the_module_has_no_write_path(self):
        with open(s.__file__.replace('.pyc', '.py'), encoding='utf-8') as handle:
            source = handle.read()
        for word in ('WriteFile', 'write(', 'open(', 'send', 'erase'):
            self.assertNotIn(word, source, word)


if __name__ == '__main__':
    unittest.main()
