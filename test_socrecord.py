"""The SoC card: identity and build are real, RAM and performance rows say what they cannot do."""
import unittest

import socrecord as s

FIELDS = {'chip_id': '0x8030', 'hardware_platform': 't8030', 'board_id': '0x0E',
          'cpu': 'arm64e', 'hardware': 'D321AP', 'product': 'iPhone12,3',
          'ecid': '1234567890123456', 'version': '17.3', 'build': '21D61'}


class TestTheRows(unittest.TestCase):
    def fields(self, record):
        return {field['key']: field for field in record['fields']}

    def test_the_six_rows_are_in_the_matrix_order_with_their_modes(self):
        rows = [(f['n'], f['key'], f['mode']) for f in s.record(FIELDS)['fields']]
        self.assertEqual(rows, [(1, 'soc_identity', 'U'), (2, 'ios_build', 'U'), (3, 'ram', 'U'),
                                (4, 'load', 'D'), (5, 'benchmark', '-'), (6, 'thermals', '-')])

    def test_the_identity_row_prints_every_identifier_the_matrix_names(self):
        field = self.fields(s.record(FIELDS))['soc_identity']
        self.assertEqual('read', field['state'])
        for pair in ('ChipID=0x8030', 'HardwarePlatform=t8030', 'BoardId=0x0E',
                     'CPUArchitecture=arm64e', 'HardwareModel=D321AP', 'ProductType=iPhone12,3',
                     'UniqueChipID=1234567890123456'):
            self.assertIn(pair, field['extra']['published'])

    def test_no_marketing_name_is_invented_for_a_chip(self):
        text = str(s.record(FIELDS))
        for name in ('A13', 'A14', 'A15', 'A16', 'A17', 'Bionic'):
            self.assertNotIn(name, text, name)

    def test_the_build_row_is_version_and_build(self):
        field = self.fields(s.record(FIELDS))['ios_build']
        self.assertEqual('17.3 (21D61)', field['value'])

    def test_ram_says_the_documented_path_went_away_rather_than_printing_a_number(self):
        field = self.fields(s.record(FIELDS))['ram']
        self.assertEqual('not-reported', field['state'])
        self.assertEqual('mobilegestalt-unavailable', field['reason'])
        self.assertEqual('', field['value'])
        self.assertEqual('mobilegestalt-17-4', field['extra']['note'])

    def test_the_three_performance_rows_carry_their_reason_and_device_step(self):
        fields = self.fields(s.record(FIELDS))
        for key, reason, instead in (('load', 'no-sampling-command', 'load-needs-sampling-command'),
                                     ('benchmark', 'on-device-app', 'benchmark-on-device'),
                                     ('thermals', 'no-host-path', 'battery-temperature-only')):
            self.assertEqual('not-measurable', fields[key]['state'])
            self.assertEqual(reason, fields[key]['reason'])
            self.assertEqual(instead, fields[key]['extra']['instead'])
            self.assertEqual('', fields[key]['value'])

    def test_no_identity_at_all_leaves_the_identity_row_empty(self):
        fields = self.fields(s.record({}))
        self.assertEqual('not-reported', fields['soc_identity']['state'])
        self.assertIn('ChipID', fields['soc_identity']['extra']['keys'])


class TestReadOnly(unittest.TestCase):
    def test_the_module_has_no_write_path(self):
        with open(s.__file__.replace('.pyc', '.py'), encoding='utf-8') as handle:
            source = handle.read()
        for word in ('WriteFile', 'write(', 'open(', 'send', 'erase'):
            self.assertNotIn(word, source, word)


if __name__ == '__main__':
    unittest.main()
