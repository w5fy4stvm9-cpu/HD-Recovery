import unittest

import diagnostics

NODES = {'display': {'state': 'reported', 'node': 'AppleCLCD2', 'tried': ['AppleCLCD2'],
                     'values': {'panel': 'DMP12345'}, 'reason': ''},
         'cameras': {'state': 'reported', 'node': 'AppleH13CamIn', 'tried': ['AppleH20CamIn', 'AppleH13CamIn'],
                     'values': {'Front': 'F1A2', 'Back': 'R9Z8'}, 'reason': ''}}
ABSENT = {'state': 'absent', 'node': '', 'tried': ['AppleH20CamIn', 'AppleH19CamIn'],
          'values': {}, 'reason': 'no camera node answered'}
REFUSED = {'state': 'refused', 'reason': 'MobileGestaltDeprecated', 'values': {}}
GAUGE = {'state': 'reported', 'source': 'entry:IOPMPowerSource',
         'values': {'cycle_count': 512, 'design_capacity': 3200, 'full_charge_capacity': 2950,
                    'temperature': 3012, 'temperature_unit': 'celsius_hundredths',
                    'voltage': 4010, 'amperage': -120, 'source': 'entry:IOPMPowerSource'}}


class TheChecks(unittest.TestCase):
    def test_a_check_that_cannot_run_says_why_instead_of_passing(self):
        rows = diagnostics.run_all({}, [])
        display = [r for r in rows if r['id'] == 'display'][0]
        self.assertEqual(display['state'], 'not_run')
        self.assertEqual(display['reason'], 'no_device')

    def test_missing_identity_is_named_rather_than_reported_as_normal(self):
        row = diagnostics.check_basic({'product': 'iPhone13,2'})
        self.assertEqual(row['state'], 'not_run')
        self.assertIn('serial', row['missing'])

    def test_a_read_that_happened_is_reported_with_its_value(self):
        row = diagnostics.check_storage({'storage_total': '64000000000', 'storage_free': '1000000000'})
        self.assertEqual(row['state'], 'ok')
        self.assertEqual(row['value']['total'], '64000000000')

    def test_the_order_is_the_page_order(self):
        self.assertEqual([r['id'] for r in diagnostics.run_all({}, [])],
                         ['basic', 'storage', 'display', 'battery', 'usage_logs', 'user',
                          'statistics', 'front_camera', 'rear_camera'])

    def test_a_charge_percentage_alone_is_not_a_battery_report(self):
        """A word like "normal" has to rest on the numbers, or it is the green tick again."""
        row = diagnostics.check_battery({'battery': 82}, {'state': 'empty', 'values': {}})
        self.assertEqual(row['state'], 'not_run')
        self.assertEqual(row['reason'], 'battery_numbers_missing')
        self.assertEqual(row['missing'], ['design_capacity', 'full_charge_capacity', 'temperature'])
        self.assertEqual(row['value']['charge'], 82)

    def test_the_battery_row_is_normal_only_when_all_four_numbers_were_read(self):
        row = diagnostics.check_battery({'battery': 82}, GAUGE)
        self.assertEqual(row['state'], 'ok')
        self.assertEqual(row['value']['design_capacity'], 3200)
        self.assertEqual(row['value']['full_charge_capacity'], 2950)
        self.assertEqual(row['value']['temperature_celsius'], 30.12)

    def test_a_component_row_carries_the_serial_the_phone_reported(self):
        row = diagnostics.check_part(NODES['display'], 'panel')
        self.assertEqual(row['state'], 'ok')
        self.assertEqual(row['value']['serial'], 'DMP12345')
        self.assertEqual(row['value']['node'], 'AppleCLCD2')

    def test_a_refused_request_is_described_as_the_phones_refusal(self):
        row = diagnostics.check_part(REFUSED, 'panel')
        self.assertEqual(row['state'], 'not_run')
        self.assertEqual(row['reason'], 'relay_deprecated')

    def test_an_absent_node_is_absent_for_the_generation_and_names_what_was_asked(self):
        row = diagnostics.check_part(ABSENT, 'Front')
        self.assertEqual(row['state'], 'not_run')
        self.assertEqual(row['reason'], 'node_absent')
        self.assertEqual(row['tried'], ['AppleH20CamIn', 'AppleH19CamIn'])

    def test_an_answer_without_the_key_is_not_a_failure_of_our_reading(self):
        row = diagnostics.check_part(NODES['cameras'], 'BackSuperWide')
        self.assertEqual(row['reason'], 'key_not_reported')

    def test_statistics_say_what_the_counters_say(self):
        row = diagnostics.check_statistics(GAUGE)
        self.assertEqual(row['state'], 'ok')
        self.assertEqual(row['value']['cycle_count'], 512)
        self.assertEqual(row['value']['voltage'], 4010)

    def test_statistics_without_a_cycle_count_do_not_pass(self):
        row = diagnostics.check_statistics({'state': 'empty', 'values': {}})
        self.assertEqual(row['state'], 'not_run')
        self.assertEqual(row['reason'], 'no_cycle_count')

    def test_the_user_group_keeps_its_place_and_says_where_the_data_is_read(self):
        row = diagnostics.check_user()
        self.assertEqual(row['reason'], 'no_user_domain')

    def test_every_row_names_the_group_it_belongs_to(self):
        groups = {r['id']: r['group'] for r in diagnostics.run_all({}, [], NODES, GAUGE)}
        self.assertEqual(groups['display'], 'display')
        self.assertEqual(groups['front_camera'], 'other')
        self.assertEqual(groups['statistics'], 'statistics')


if __name__ == '__main__':
    unittest.main()
