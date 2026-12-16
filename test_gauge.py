import plistlib
import unittest
from unittest.mock import patch

import gauge


def answer(mapping):
    return plistlib.dumps(mapping).decode('utf-8')


class TheBatteryRead(unittest.TestCase):
    def test_the_numbers_are_read_by_key_and_found_in_nested_dictionaries(self):
        """Capacities moved between the entry and its BatteryData across iOS versions."""
        text = answer({'CycleCount': 512, 'Temperature': 3012,
                       'BatteryData': {'DesignCapacity': 3200, 'FullChargeCapacity': 2950}})
        values = gauge.parse(text)
        self.assertEqual(values['cycle_count'], 512)
        self.assertEqual(values['design_capacity'], 3200)
        self.assertEqual(values['full_charge_capacity'], 2950)
        self.assertEqual(values['temperature'], 3012)

    def test_output_that_is_not_a_plist_is_no_answer_rather_than_a_zero(self):
        self.assertEqual(gauge.parse('ERROR: Unable to retrieve diagnostics from device.'), {})
        self.assertEqual(gauge.parse(''), {})

    def test_a_temperature_is_converted_only_where_the_sources_state_the_unit(self):
        self.assertEqual(gauge.temperature_celsius({'temperature': 3012}, 'entry:IOPMPowerSource'), 30.12)
        self.assertIsNone(gauge.temperature_celsius({'temperature': 3012}, 'domain:GasGauge'))

    def test_the_first_request_that_answers_is_the_one_the_numbers_come_from(self):
        with patch.object(gauge, '_ask', return_value=(0, answer({'CycleCount': 7, 'DesignCapacity': 1000,
                                                                 'FullChargeCapacity': 900, 'Temperature': 2500}))):
            result = gauge.read('/engine')
        self.assertEqual(result['state'], 'reported')
        self.assertEqual(result['source'], 'entry:AppleSmartBattery')
        self.assertEqual(result['values']['cycle_count'], 7)
        self.assertIn('entry:AppleSmartBattery', result['answered'])
        self.assertEqual(result['values']['temperature_unit'], 'celsius_hundredths')

    def test_a_phone_that_answers_nothing_is_silent_and_not_healthy(self):
        with patch.object(gauge, '_ask', return_value=(0, '')):
            result = gauge.read('/engine')
        self.assertEqual(result['state'], 'empty')
        self.assertEqual(result['values'], {})
        self.assertIn('entry:AppleSmartBattery', result['tried'])
        self.assertIn('entry:IOPMPowerSource', result['tried'])
        self.assertIn('domain:GasGauge', result['tried'])
        self.assertTrue(result['reason'])

    def test_a_missing_temperature_is_asked_for_in_the_pack_entry_by_name(self):
        first = answer({'CycleCount': 7, 'DesignCapacity': 1000, 'FullChargeCapacity': 900})
        empty = ''
        pack = answer({'BatteryData': {'Temperature': 2410}})
        with patch.object(gauge, '_ask', side_effect=[(0, first), (0, empty), (0, empty), (0, empty), (0, pack)]):
            result = gauge.read('/engine')
        self.assertEqual(result['values']['temperature'], 2410)
        self.assertEqual(result['values']['temperature_source'], 'entry:AppleSmartBatteryPack')
        self.assertEqual(result['values']['temperature_unit'], 'celsius_hundredths')

    def test_capacities_from_one_entry_and_a_temperature_from_another_are_merged(self):
        smart = answer({'CycleCount': 7, 'DesignCapacity': 1000, 'FullChargeCapacity': 900})
        power = answer({'Temperature': 3012})
        with patch.object(gauge, '_ask', side_effect=[(0, smart), (0, power), (0, ''), (0, '')]):
            result = gauge.read('/engine')
        self.assertEqual(result['values']['design_capacity'], 1000)
        self.assertEqual(result['values']['temperature'], 3012)
        self.assertEqual(result['values']['temperature_source'], 'entry:IOPMPowerSource')
        self.assertEqual(result['values']['temperature_unit'], 'celsius_hundredths')
        self.assertEqual(result['answered'], ['entry:AppleSmartBattery', 'entry:IOPMPowerSource'])


if __name__ == '__main__':
    unittest.main()
