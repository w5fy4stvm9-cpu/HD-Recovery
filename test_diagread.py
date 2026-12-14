import plistlib
import unittest

import diagread


class ParseEntry(unittest.TestCase):
    def test_a_real_plist_becomes_a_dict(self):
        raw = plistlib.dumps({'CycleCount': 125, 'DesignCapacity': 2815})
        self.assertEqual(diagread.parse_entry(raw)['CycleCount'], 125)

    def test_empty_output_raises_rather_than_looking_like_a_blank_phone(self):
        with self.assertRaises(ValueError):
            diagread.parse_entry('   ')

    def test_a_plist_that_is_not_a_dictionary_raises(self):
        with self.assertRaises(ValueError):
            diagread.parse_entry(plistlib.dumps(['not', 'a', 'dict']))


class Fields(unittest.TestCase):
    def test_absent_keys_are_absent_not_zero(self):
        rows = {r['id']: r for r in diagread.fields_from({}, diagread.BATTERY_FIELDS)}
        self.assertFalse(rows['cycle_count']['present'])
        self.assertIsNone(rows['cycle_count']['value'])

    def test_the_specific_key_wins_over_the_fallback(self):
        node = {'AppleRawCurrentCapacity': 2400, 'CurrentCapacity': 100}
        rows = {r['id']: r for r in diagread.fields_from(node, diagread.BATTERY_FIELDS)}
        self.assertEqual(rows['current_capacity']['value'], 2400)
        self.assertEqual(rows['current_capacity']['key'], 'AppleRawCurrentCapacity')

    def test_nested_adapter_details_are_reached(self):
        node = {'AdapterDetails': {'Watts': 18, 'Voltage': 5000}}
        rows = {r['id']: r for r in diagread.fields_from(node, diagread.CHARGER_FIELDS)}
        self.assertEqual(rows['watts']['value'], 18)
        self.assertEqual(rows['watts']['key'], 'AdapterDetails.Watts')


class Health(unittest.TestCase):
    def test_health_is_marked_computed_and_keeps_its_inputs(self):
        h = diagread.health(2400, 2815)
        self.assertTrue(h['computed'])
        self.assertEqual(h['from'], {'current_capacity': 2400, 'design_capacity': 2815})
        self.assertEqual(h['percent'], 85.3)

    def test_no_division_when_design_capacity_is_missing(self):
        self.assertIsNone(diagread.health(2400, None))
        self.assertIsNone(diagread.health(2400, 0))


class Charge(unittest.TestCase):
    def test_a_slow_rate_is_derived_and_carries_its_threshold(self):
        s = diagread.charge_state({'IsCharging': True, 'AdapterDetails': {'Watts': 1.4}})
        self.assertTrue(s['slow'])
        self.assertEqual(s['slow_threshold_watts'], 5.0)

    def test_a_fast_rate_is_not_slow(self):
        s = diagread.charge_state({'IsCharging': True, 'AdapterDetails': {'Watts': 18}})
        self.assertFalse(s['slow'])

    def test_no_adapter_wattage_is_none_rather_than_a_held_number(self):
        s = diagread.charge_state({'IsCharging': False})
        self.assertIsNone(s['slow'])
        self.assertIsNone(s['watts'])
