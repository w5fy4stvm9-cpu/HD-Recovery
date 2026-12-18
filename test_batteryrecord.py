"""The battery card: twelve rows, each with a number and its source, or the reason it is absent."""
import unittest
from unittest import mock

import batteryrecord as b
import matrix_readings as m

# A gauge answer of the shape gauge.read returns: values, per-field keys and per-field sources.
GAUGE = {'state': 'reported', 'answered': ['entry:AppleSmartBattery'],
         'values': {'design_capacity': 3200, 'full_charge_capacity': 2950,
                    'nominal_capacity': 3040, 'cycle_count': 412, 'amperage': -320,
                    'voltage': 3980, 'temperature': 2850, 'battery_serial': 'F8Y1234567',
                    'trusted_battery': 0, 'auth_pass': 0,
                    'keys': {'design_capacity': 'DesignCapacity',
                             'full_charge_capacity': 'FullChargeCapacity',
                             'nominal_capacity': 'NominalChargeCapacity',
                             'cycle_count': 'CycleCount', 'amperage': 'InstantAmperage',
                             'voltage': 'Voltage', 'temperature': 'Temperature',
                             'battery_serial': 'Serial', 'trusted_battery': 'TrustedBatteryEnabled'},
                    'sources': {'design_capacity': 'entry:AppleSmartBattery',
                                'temperature': 'entry:IOPMPowerSource',
                                'trusted_battery': 'entry:AppleSmartBattery'}},
         'problems': []}

DOMAIN = """BatteryCurrentCapacity: 64
BatteryIsCharging: true
ExternalConnected: true
FullyCharged: false
ExternalChargeCapable: true
"""


class Base(unittest.TestCase):
    def read(self, gauge=None, battery_text=DOMAIN, domains=None):
        answer = GAUGE if gauge is None else gauge
        with mock.patch.object(b.m, 'read', lambda root: domains or
                               {'disk': '', 'battery': battery_text, 'problems': []}), \
                mock.patch('gauge.read', lambda root: answer):
            return b.record('/engine')

    def fields(self, record):
        return {field['n']: field for field in record['fields']}


class TestTheRows(Base):
    def test_the_twelve_rows_are_in_the_matrix_order_with_their_modes(self):
        rows = [(f['n'], f['key'], f['mode']) for f in self.read()['fields']]
        self.assertEqual(rows, [(1, 'design_capacity', 'U'), (2, 'full_charge_capacity', 'U'),
                                (3, 'nominal_capacity', 'U'), (4, 'health', 'U'),
                                (5, 'cycle_count', 'U'), (6, 'current_draw', 'U'),
                                (7, 'voltage', 'U'), (8, 'temperature', 'U'),
                                (9, 'charging_state', 'U'), (10, 'charge_level', 'U'),
                                (11, 'battery_serial', 'U'), (12, 'battery_auth', 'U')])

    def test_every_read_row_carries_the_number_the_matrix_names(self):
        fields = self.fields(self.read())
        self.assertEqual('3200 mAh', fields[1]['value']['text'])
        self.assertEqual('2950 mAh', fields[2]['value']['text'])
        self.assertEqual('3040 mAh', fields[3]['value']['text'])
        self.assertEqual('412', fields[5]['value']['text'])
        self.assertEqual('-320 mA', fields[6]['value']['text'])
        self.assertEqual('3980 mV', fields[7]['value']['text'])
        self.assertEqual('F8Y1234567', fields[11]['value']['text'])

    def test_health_is_computed_from_the_two_capacities_and_says_so(self):
        field = self.fields(self.read())[4]
        self.assertEqual('95%', field['value']['text'])
        self.assertIn('Settings', str(field['note']))
        self.assertEqual('read', field['state'])

    def test_the_temperature_is_raw_because_two_sources_disagree_about_the_unit(self):
        field = self.fields(self.read())[8]
        self.assertEqual('2850', field['value']['text'])
        self.assertTrue(field['caveat'])
        self.assertIn('pymobiledevice3', str(field['note']))
        self.assertIn('Цельсия', str(field['note']))

    def test_a_trusted_battery_flag_of_zero_is_not_verified_not_failed(self):
        field = self.fields(self.read())[12]
        self.assertIn('TrustedBatteryEnabled = 0', field['value']['text'])
        self.assertIn('не проверено', str(field['note']))
        self.assertNotIn('failed', str(field).lower())

    def test_the_charging_row_is_built_from_the_domain_keys(self):
        field = self.fields(self.read())[9]
        self.assertEqual('read', field['state'])
        self.assertIn('ExternalConnected=true', field['note']['text'])

    def test_the_charge_level_is_a_percentage(self):
        field = self.fields(self.read())[10]
        self.assertEqual('64%', field['value']['text'])

    def test_a_reading_row_names_the_source_that_answered_it(self):
        fields = self.fields(self.read())
        self.assertEqual('entry:AppleSmartBattery', fields[1]['source'])
        self.assertEqual('entry:IOPMPowerSource', fields[8]['source'])


class TestTheAbsences(Base):
    def test_a_silent_gauge_is_a_source_that_did_not_answer_not_a_zero(self):
        fields = self.fields(self.read(gauge={'state': 'empty', 'values': {}, 'sources': {},
                                              'problems': ['entry:AppleSmartBattery: exit 1']}))
        for number in b.GAUGE_ROWS:
            if number in (9, 10):
                continue
            self.assertEqual('no-answer', fields[number]['state'], number)
            self.assertEqual({}, fields[number]['value'], number)
            self.assertEqual('source-silent', fields[number]['reason'])

    def test_a_gauge_that_answered_without_a_key_says_which_key_was_asked_for(self):
        thin = {'state': 'reported', 'answered': ['entry:AppleSmartBattery'],
                'values': {'cycle_count': 412, 'keys': {'cycle_count': 'CycleCount'},
                           'sources': {'cycle_count': 'entry:AppleSmartBattery'}},
                'problems': []}
        fields = self.fields(self.read(gauge=thin))
        self.assertEqual('read', fields[5]['state'])
        self.assertEqual('not-reported', fields[1]['state'])
        self.assertEqual('key-not-returned', fields[1]['reason'])
        self.assertIn('DesignCapacity', fields[1]['sought'])

    def test_an_empty_domain_does_not_invent_a_charge_level(self):
        fields = self.fields(self.read(battery_text=''))
        for number in b.DOMAIN_ROWS:
            self.assertEqual('no-answer', fields[number]['state'])
            self.assertEqual({}, fields[number]['value'])

    def test_a_charge_level_above_a_hundred_is_not_printed_as_a_percentage(self):
        fields = self.fields(self.read(battery_text='BatteryCurrentCapacity: 4200\n'))
        self.assertEqual('not-reported', fields[10]['state'])
        self.assertEqual({}, fields[10]['value'])

    def test_nothing_on_the_card_is_filled_from_a_neighbour(self):
        record = self.read(gauge={'state': 'empty', 'values': {}, 'sources': {}, 'problems': []},
                           battery_text='')
        for field in record['fields']:
            self.assertIn(field['state'], ('no-answer', 'not-reported'), field['key'])
            self.assertEqual({}, field['value'], field['key'])


class TestReadOnly(unittest.TestCase):
    def test_the_module_has_no_write_path(self):
        with open(b.__file__.replace('.pyc', '.py'), encoding='utf-8') as handle:
            source = handle.read()
        for word in ('WriteFile', 'write(', 'open(', 'send', 'erase'):
            self.assertNotIn(word, source, word)


if __name__ == '__main__':
    unittest.main()
