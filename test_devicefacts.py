"""The facts layer: the phone's numbers as they arrived, and our thresholds named as ours."""
import unittest

import devicefacts as d


class ChargeBands(unittest.TestCase):
    def test_the_number_and_the_direction_come_before_any_sentence(self):
        row = d.charge(1200)
        self.assertEqual(row['ma'], 1200)
        self.assertEqual(row['direction'], 'in')
        self.assertEqual(row['band'], 'normal')

    def test_a_negative_value_is_current_going_out(self):
        row = d.charge(-450)
        self.assertEqual(row['ma'], -450)
        self.assertEqual(row['direction'], 'out')
        self.assertEqual(row['band'], 'none')

    def test_the_band_boundaries_are_the_thresholds_we_named(self):
        self.assertEqual(d.charge(500)['band'], 'normal')
        self.assertEqual(d.charge(499)['band'], 'low')
        self.assertEqual(d.charge(100)['band'], 'low')
        self.assertEqual(d.charge(99)['band'], 'none')
        self.assertEqual(d.charge(0)['band'], 'none')

    def test_a_low_reading_sends_him_to_another_cable_and_charger_first(self):
        row = d.charge(180)
        self.assertEqual(row['band'], 'low')
        self.assertEqual(row['sentence'], 'charging_low_try_cable_and_charger')

    def test_no_band_ever_names_a_failed_component(self):
        for ma in (2000, 300, 50, -800):
            row = d.charge(ma)
            self.assertNotIn('fault', str(row))
            self.assertNotIn('failed', str(row))
            self.assertNotIn('broken', str(row))

    def test_a_missing_reading_is_absent_not_zero(self):
        row = d.charge('')
        self.assertIsNone(row['ma'])
        self.assertIsNone(row['band'])
        self.assertIsNone(d.charge(None)['ma'])


class StorageBands(unittest.TestCase):
    def test_the_figure_is_always_reported_with_the_band(self):
        row = d.storage(500_000_000, 64_000_000_000)
        self.assertEqual(row['free_bytes'], 500_000_000)
        self.assertEqual(row['free_gb'], 0.5)
        self.assertEqual(row['band'], 'low')

    def test_below_two_hundred_megabytes_is_named_as_a_boot_loop_cause(self):
        self.assertEqual(d.storage(199_999_999)['sentence'], 'storage_bootloop_cause')
        self.assertEqual(d.storage(200_000_000)['sentence'], 'storage_low')

    def test_a_gigabyte_is_the_low_line(self):
        self.assertEqual(d.storage(999_999_999)['band'], 'low')
        self.assertEqual(d.storage(1_000_000_000)['band'], 'ok')

    def test_silence_is_absent_not_zero(self):
        self.assertIsNone(d.storage(None)['free_bytes'])
        self.assertIsNone(d.storage('')['band'])


class Battery(unittest.TestCase):
    def test_health_is_derived_from_the_phones_two_capacities_and_says_so(self):
        row = d.battery({'design_capacity': 2210, 'full_charge_capacity': 1768,
                         'cycle_count': 812, 'voltage': 3570, 'level': 43, 'amperage': -320})
        self.assertEqual(row['health_percent'], 80.0)
        self.assertTrue(row['health_derived'])
        self.assertEqual(row['cycles'], 812)
        self.assertEqual(row['voltage_mv'], 3570)
        self.assertEqual(row['charge']['ma'], -320)

    def test_no_health_is_computed_without_both_capacities(self):
        row = d.battery({'full_charge_capacity': 1768})
        self.assertIsNone(row['health_percent'])
        self.assertNotIn('health_derived', row)


class Facts(unittest.TestCase):
    def test_activation_carries_its_own_limit(self):
        row = d.facts(identity={'ActivationState': 'Activated', 'PasswordProtected': 'true'})
        self.assertEqual(row['activation']['state'], 'Activated')
        self.assertEqual(row['activation']['passcode_protected'], 'true')
        self.assertFalse(row['activation']['find_my_readable'])

    def test_identity_is_returned_as_it_arrived(self):
        identity = {'ProductType': 'iPhone10,3', 'BuildVersion': '20B101'}
        self.assertEqual(d.facts(identity=identity)['identity'], identity)

    def test_the_thresholds_are_exposed_so_the_page_can_say_whose_number_they_are(self):
        self.assertEqual(d.charge(1000)['threshold'], {'normal': 500, 'low': 100})
        self.assertEqual(d.storage(5_000_000_000)['threshold'],
                         {'low_bytes': 1_000_000_000, 'critical_bytes': 200_000_000})


if __name__ == '__main__':
    unittest.main()
