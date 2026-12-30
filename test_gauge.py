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

    def test_the_chargers_own_numbers_are_read_from_its_adapter_details(self):
        """AdapterDetails is the charger's report inside the battery entry, not the phone's."""
        text = answer({'CycleCount': 512, 'Voltage': 4300,
                       'AdapterDetails': {'Watts': 20, 'Current': 3000, 'Voltage': 9000,
                                          'FamilyCode': 2147483648, 'Name': 'usb'}})
        values = gauge.parse(text)
        self.assertEqual(values['adapter_watts'], 20)
        self.assertEqual(values['adapter_current_ma'], 3000)
        self.assertEqual(values['adapter_voltage_mv'], 9000)
        self.assertEqual(values['adapter_family'], 2147483648)
        # The phone's own voltage is still the phone's, not the charger's.
        self.assertEqual(values['voltage'], 4300)

    def test_a_phone_on_battery_has_no_adapter_and_that_is_not_a_missing_number(self):
        values = gauge.parse(answer({'CycleCount': 512, 'Voltage': 3900}))
        self.assertNotIn('adapter_watts', values)
        self.assertNotIn('adapter_voltage_mv', values)

    def test_a_voltage_outside_adapter_details_is_not_the_chargers(self):
        values = gauge.parse(answer({'Voltage': 3900, 'Watts': 20}))
        self.assertNotIn('adapter_watts', values)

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


# The entry an iPhone 15 Pro on iOS 27.0 answered through
# `idevicediagnostics ioregentry AppleSmartBattery` (capax issue 2, September 2026): the cycle
# count is still at the top level, the mAh capacities moved into BatteryData, and MaxCapacity
# and CurrentCapacity are percentages.
IOS27 = {'CycleCount': 709, 'CurrentCapacity': 38, 'MaxCapacity': 100,
         'BatteryData': {'DesignCapacity': 3254, 'FullChargeCapacity': 3003,
                         'NominalChargeCapacity': 2951, 'RemainingCapacity': 1136}}

# The second report (Phosphor issue 86) is the same iOS with the mAh keys absent altogether:
# the entry carries the counters and the percentages, and no capacity in mAh at all.
IOS27_NO_MAH = {'CycleCount': 709, 'MaxCapacity': 100, 'CurrentCapacity': 38}

# An older phone, where every key is flat and the capacities are milliampere-hours.
IOS16 = {'CycleCount': 512, 'DesignCapacity': 3200, 'FullChargeCapacity': 2950,
         'Temperature': 3012, 'Voltage': 4010, 'InstantAmperage': -120}


class TheIos27Entry(unittest.TestCase):
    def test_the_cycle_count_is_read_from_the_top_level(self):
        self.assertEqual(gauge.parse(answer(IOS27))['cycle_count'], 709)

    def test_the_capacities_are_read_from_the_nested_battery_data(self):
        values = gauge.parse(answer(IOS27))
        self.assertEqual(values['design_capacity'], 3254)
        self.assertEqual(values['full_charge_capacity'], 3003)
        self.assertEqual(values['layout'], 'nested')

    def test_the_ratio_is_a_capacity_ratio_and_not_the_settings_percentage(self):
        values = gauge.parse(answer(IOS27))
        self.assertEqual(values['capacity_ratio'], 92)
        self.assertEqual(values['max_capacity_percent'], 100)

    def test_a_hundred_is_a_percentage_and_never_a_capacity(self):
        values = gauge.parse(answer(IOS27))
        self.assertEqual(values['max_capacity_percent'], 100)
        self.assertEqual(values['current_capacity_percent'], 38)
        self.assertNotIn('full_charge_capacity', gauge.parse(answer({'CycleCount': 1, 'FullChargeCapacity': 100})))
        self.assertNotIn('design_capacity', gauge.parse(answer({'CycleCount': 1, 'DesignCapacity': 100})))

    def test_an_entry_with_no_mah_keys_still_reports_the_counters(self):
        values = gauge.parse(answer(IOS27_NO_MAH))
        self.assertEqual(values['cycle_count'], 709)
        self.assertEqual(values['max_capacity_percent'], 100)
        self.assertNotIn('capacity_ratio', values)
        self.assertEqual(values['layout'], 'percent')
        self.assertIn('design_capacity', values['missing'])
        self.assertIn('full_charge_capacity', values['missing'])
        self.assertNotIn('cycle_count', values['missing'])

    def test_every_number_keeps_the_path_it_was_found_at(self):
        values = gauge.parse(answer(IOS27))
        self.assertEqual(values['keys']['full_charge_capacity'], 'BatteryData.FullChargeCapacity')
        self.assertEqual(values['keys']['cycle_count'], 'CycleCount')
        self.assertEqual(values['units']['full_charge_capacity'], 'mAh')


class TheOlderLayout(unittest.TestCase):
    def test_a_flat_entry_still_reads_as_it_always_did(self):
        values = gauge.parse(answer(IOS16))
        self.assertEqual(values['design_capacity'], 3200)
        self.assertEqual(values['full_charge_capacity'], 2950)
        self.assertEqual(values['capacity_ratio'], 92)
        self.assertEqual(values['layout'], 'flat')
        self.assertEqual(values['voltage'], 4010)
        self.assertEqual(values['amperage'], -120)

    def test_reading_a_flat_phone_still_answers_with_all_its_numbers(self):
        with patch.object(gauge, '_ask', return_value=(0, answer(IOS16))):
            result = gauge.read('/engine')
        self.assertEqual(result['state'], 'reported')
        self.assertEqual(result['values']['cycle_count'], 512)
        self.assertEqual(result['values']['capacity_ratio'], 92)
        self.assertEqual(result['values']['temperature'], 3012)


class TheReadingOnIos27(unittest.TestCase):
    def test_the_reading_carries_the_counters_and_the_ratio(self):
        with patch.object(gauge, '_ask', return_value=(0, answer(IOS27))):
            result = gauge.read('/engine')
        self.assertEqual(result['state'], 'reported')
        self.assertEqual(result['values']['cycle_count'], 709)
        self.assertEqual(result['values']['capacity_ratio'], 92)
        self.assertEqual(result['values']['layout'], 'nested')
        self.assertEqual(result['sources']['cycle_count'], 'entry:AppleSmartBattery')

    def test_the_gas_gauge_percentage_is_not_reported_as_a_capacity(self):
        smart = answer({'CycleCount': 709, 'BatteryData': {'DesignCapacity': 3254}})
        gauge_domain = answer({'CycleCount': 709, 'FullChargeCapacity': 100})
        with patch.object(gauge, '_ask', side_effect=[(0, smart), (0, ''), (0, ''), (0, gauge_domain), (0, '')]):
            result = gauge.read('/engine')
        self.assertEqual(result['values']['cycle_count'], 709)
        self.assertNotIn('full_charge_capacity', result['values'])
        self.assertNotIn('capacity_ratio', result['values'])

    def test_a_gas_gauge_capacity_that_agrees_with_the_design_capacity_is_kept(self):
        """An older phone answers that domain in milliampere-hours, and that still counts."""
        smart = answer({'CycleCount': 512, 'DesignCapacity': 3200})
        gauge_domain = answer({'CycleCount': 512, 'FullChargeCapacity': 2950})
        with patch.object(gauge, '_ask', side_effect=[(0, smart), (0, ''), (0, ''), (0, gauge_domain), (0, '')]):
            result = gauge.read('/engine')
        self.assertEqual(result['values']['full_charge_capacity'], 2950)
        self.assertEqual(result['values']['capacity_ratio'], 92)

    def test_the_pack_counter_is_read_beside_the_entrys(self):
        """Two counters on one phone: the entry's top level and the pack's own BatteryData.

        A battery that has been through a bench can carry one count in AppleSmartBattery and
        another in the pack. Two tools then quote two numbers for one battery, so both are read
        and the page names the one it does not show.
        """
        smart = answer({'CycleCount': 132, 'BatteryData': {'DesignCapacity': 3254,
                                                           'FullChargeCapacity': 3003}})
        pack = answer({'BatteryData': {'CycleCount': 125}})
        with patch.object(gauge, '_ask', side_effect=[(0, smart), (0, ''), (0, ''), (0, ''),
                                                      (0, pack)]):
            result = gauge.read('/engine')
        self.assertEqual(result['values']['cycle_count'], 125)
        self.assertEqual(result['values']['cycle_count_pack'], 125)
        self.assertEqual(result['values']['cycle_count_entry'], 132)
        self.assertEqual(result['sources']['cycle_count'], 'entry:AppleSmartBatteryPack')
        self.assertEqual(result['sources']['cycle_count_entry'], 'entry:AppleSmartBattery')

    def test_the_pack_entry_is_asked_once_for_both_of_its_answers(self):
        asked = []

        def ask(root, args):
            asked.append(args[1])
            if args[1] == 'AppleSmartBattery':
                return 0, answer({'CycleCount': 132})
            if args[1] == 'AppleSmartBatteryPack':
                return 0, answer({'BatteryData': {'CycleCount': 125, 'Temperature': 2410}})
            return 0, ''

        with patch.object(gauge, '_ask', side_effect=ask):
            result = gauge.read('/engine')
        self.assertEqual(asked.count('AppleSmartBatteryPack'), 1)
        self.assertEqual(result['values']['temperature'], 2410)
        self.assertEqual(result['values']['cycle_count'], 125)

    def test_the_fields_the_entry_did_not_carry_are_named_one_by_one(self):
        with patch.object(gauge, '_ask', return_value=(0, answer(IOS27_NO_MAH))):
            result = gauge.read('/engine')
        missing = result['values']['missing']
        self.assertIn('design_capacity', missing)
        self.assertIn('full_charge_capacity', missing)
        self.assertIn('temperature', missing)
        self.assertNotIn('cycle_count', missing)

    def test_a_phone_that_answers_nothing_is_still_silent(self):
        with patch.object(gauge, '_ask', return_value=(0, '')):
            result = gauge.read('/engine')
        self.assertEqual(result['state'], 'empty')
        self.assertTrue(result['reason'])



if __name__ == '__main__':
    unittest.main()
