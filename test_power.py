"""The charging panel: every number with its key, every absent number with its reason.

Two things are being held here. One: a field the phone did not send stays absent, with the key
that was asked for, instead of being replaced by a number computed from something else. Two: the
charging direction comes from the phone's own flag, and from the sign the matrix documents, and
never from a guess that mixes the two.
"""
import unittest

import gauge
import power

FULL = {'state': 'reported',
        'values': {'cycle_count': 214, 'design_capacity': 3110, 'full_charge_capacity': 2960,
                   'temperature': 3012, 'voltage': 4013, 'amperage': -412,
                   'temperature_unit': 'celsius_hundredths', 'temperature_source': 'entry:IOPMPowerSource',
                   'source': 'entry:AppleSmartBattery',
                   'keys': {'cycle_count': 'CycleCount', 'voltage': 'Voltage',
                            'amperage': 'InstantAmperage', 'temperature': 'Temperature'},
                   'sources': {'cycle_count': 'entry:AppleSmartBattery',
                               'voltage': 'entry:AppleSmartBattery',
                               'amperage': 'entry:AppleSmartBattery',
                               'temperature': 'entry:IOPMPowerSource'},
                   'answered': ['entry:AppleSmartBattery']},
        'answered': ['entry:AppleSmartBattery']}

DOMAIN = {'BatteryIsCharging': 'false', 'ExternalConnected': 'true', 'FullyCharged': 'false',
          'BatteryCurrentCapacity': '87'}


class EveryNumberCarriesItsKey(unittest.TestCase):
    def test_the_four_fields_are_the_ones_the_panel_shows(self):
        brief = power.brief(FULL, DOMAIN)
        self.assertEqual(sorted(brief['fields']), sorted(power.FIELDS))
        self.assertEqual(brief['fields']['current_ma']['value'], -412)
        self.assertEqual(brief['fields']['current_ma']['unit'], 'mA')
        self.assertEqual(brief['fields']['current_ma']['key'], 'InstantAmperage')
        self.assertEqual(brief['fields']['voltage_mv']['value'], 4013)
        self.assertEqual(brief['fields']['voltage_mv']['unit'], 'mV')
        self.assertEqual(brief['fields']['cycle_count']['value'], 214)
        self.assertEqual(brief['fields']['temperature_c']['value'], 30.12)
        self.assertEqual(brief['missing_fields'], [])

    def test_the_chargers_numbers_travel_with_the_reading_and_say_they_are_the_chargers(self):
        with_adapter = dict(FULL)
        with_adapter['values'] = dict(FULL['values'], adapter_watts=20, adapter_current_ma=3000,
                                      adapter_voltage_mv=9000, adapter_family=2147483648)
        adapter = power.brief(with_adapter, DOMAIN)['adapter']
        self.assertTrue(adapter['present'])
        self.assertEqual(adapter['watts'], 20)
        self.assertEqual(adapter['current_ma'], 3000)
        self.assertEqual(adapter['voltage_mv'], 9000)
        self.assertEqual(adapter['source'], 'AdapterDetails')
        # The phone's own numbers are untouched by the charger's.
        self.assertEqual(power.brief(with_adapter, DOMAIN)['fields']['voltage_mv']['value'], 4013)

    def test_no_charger_is_a_state_and_not_a_missing_number(self):
        adapter = power.brief(FULL, DOMAIN)['adapter']
        self.assertFalse(adapter['present'])
        self.assertIsNone(adapter['watts'])
        self.assertEqual(adapter['source'], '')

    def test_the_card_keeps_the_names_the_battery_card_already_reads(self):
        brief = power.brief(FULL, DOMAIN)
        for name in ('cycle_count', 'design_capacity', 'full_charge_capacity', 'capacity_ratio',
                     'temperature', 'temperature_celsius', 'voltage', 'amperage', 'missing'):
            self.assertIn(name, brief)

    def test_the_reading_carries_the_mode_and_the_moment_it_was_taken(self):
        brief = power.brief(FULL, DOMAIN, mode='booted', at='2026-12-30T09:41:12')
        self.assertEqual(brief['mode'], 'booted')
        self.assertEqual(brief['at'], '2026-12-30T09:41:12')


class NothingIsSubstituted(unittest.TestCase):
    def test_a_missing_current_is_named_with_the_key_that_was_asked_for(self):
        answer = {'state': 'reported', 'values': dict(FULL['values'])}
        answer['values'].pop('amperage')
        brief = power.brief(answer, DOMAIN)
        self.assertNotIn('current_ma', brief['fields'])
        missing = {item['name']: item for item in brief['missing_fields']}
        self.assertEqual(missing['current_ma']['reason'], power.NOT_IN_ENTRY)
        self.assertEqual(missing['current_ma']['key'], 'InstantAmperage')
        self.assertIsNone(brief['direction'] or None)

    def test_no_field_is_computed_out_of_another(self):
        # A phone that answered with only a cycle count: nothing else may appear, and in
        # particular no current, no voltage and no temperature invented from it.
        answer = {'state': 'reported', 'values': {'cycle_count': 709, 'keys': {'cycle_count': 'CycleCount'},
                                                 'sources': {'cycle_count': 'entry:AppleSmartBattery'}}}
        brief = power.brief(answer, {})
        self.assertEqual(list(brief['fields']), ['cycle_count'])
        self.assertEqual(len(brief['missing_fields']), 3)

    def test_a_temperature_without_a_stated_unit_stays_raw(self):
        values = dict(FULL['values'])
        values['temperature_unit'] = 'unstated'
        values['temperature_source'] = 'domain:GasGauge'
        brief = power.brief({'state': 'reported', 'values': values}, DOMAIN)
        self.assertNotIn('temperature_c', brief['fields'])
        self.assertEqual(brief['fields']['temperature_raw']['value'], 3012)
        missing = {item['name']: item for item in brief['missing_fields']}
        self.assertEqual(missing['temperature_c']['reason'], power.UNIT_UNSTATED)
        self.assertIsNone(brief['temperature_celsius'])

    def test_a_phone_that_answered_nothing_names_that_reason(self):
        brief = power.brief({'state': 'empty', 'values': {}}, {})
        self.assertEqual(brief['state'], 'empty')
        self.assertEqual(brief['fields'], {})
        self.assertEqual({item['name'] for item in brief['missing_fields']},
                         {'current_ma', 'voltage_mv', 'temperature_c', 'cycle_count'})
        self.assertEqual({item['reason'] for item in brief['missing_fields']}, {power.NO_ANSWER})


class Direction(unittest.TestCase):
    def test_the_phones_own_flag_decides_the_word(self):
        brief = power.brief(FULL, {'BatteryIsCharging': 'true', 'ExternalConnected': 'true'})
        self.assertEqual(brief['direction'], 'charging')
        self.assertTrue(brief['charging'])
        self.assertTrue(brief['external'])

    def test_with_no_flag_the_sign_the_matrix_documents_decides(self):
        brief = power.brief(FULL, {})
        self.assertIsNone(brief['charging'])
        self.assertEqual(brief['direction'], 'discharging')

    def test_a_positive_current_without_a_flag_is_not_called_charging(self):
        values = dict(FULL['values'], amperage=412)
        brief = power.brief({'state': 'reported', 'values': values}, {})
        self.assertEqual(brief['direction'], '')

    def test_zero_current_is_idle_not_discharging(self):
        values = dict(FULL['values'], amperage=0)
        brief = power.brief({'state': 'reported', 'values': values}, {})
        self.assertEqual(brief['direction'], 'idle')

    def test_the_charge_level_comes_from_the_domain_when_it_answers(self):
        self.assertEqual(power.brief(FULL, DOMAIN)['charge_percent'], 87)


class ReadIsTheTwoPaths(unittest.TestCase):
    def test_read_asks_the_entry_and_the_domain_and_never_raises(self):
        asked = {}
        original_gauge, original_domain = gauge.read, power._domain

        def fake_gauge(root):
            asked['gauge'] = root
            return FULL

        def fake_domain(root):
            asked['domain'] = root
            return DOMAIN

        gauge.read, power._domain = fake_gauge, fake_domain
        try:
            brief = power.read('/engine', mode='booted', at='2026-12-30T09:41:12')
        finally:
            gauge.read, power._domain = original_gauge, original_domain
        self.assertEqual(asked, {'gauge': '/engine', 'domain': '/engine'})
        self.assertEqual(brief['fields']['current_ma']['value'], -412)

    def test_a_gauge_that_raises_becomes_an_empty_reading_with_its_reason(self):
        original_gauge, original_domain = gauge.read, power._domain
        gauge.read = lambda root: (_ for _ in ()).throw(OSError('no engine'))
        power._domain = lambda root: {}
        try:
            brief = power.read('/engine')
        finally:
            gauge.read, power._domain = original_gauge, original_domain
        self.assertEqual(brief['state'], 'empty')
        self.assertIn('no engine', brief['reason'])


class TheLiveReadout(unittest.TestCase):
    """The sampler behind the card: it reads while the card is open and the phone is booted.

    Nothing here spawns a tool: power.read is replaced, so what is being checked is the wiring -
    that the thread starts on the page's switch, reads in Normal, does not read in DFU, and
    writes the snapshot the page paints from.
    """

    def _run(self, mode):
        import time
        import app as A
        calls = []
        original = power.read

        def fake(root, mode='booted', at=None):
            calls.append(mode)
            return {'state': 'reported', 'mode': mode, 'at': '2026-12-30T09:41:12', 'fields': {}}

        power.read = fake
        try:
            studio = A.Studio()
            studio._watch = {'mode': mode}
            studio._watch_last_state = time.time()
            studio.POWER_FIRST_SECONDS = 0.02
            studio.POWER_SECONDS = 0.02
            studio.power_watch(True)
            deadline = time.time() + 3.0
            while time.time() < deadline and not calls:
                time.sleep(0.02)
            studio.power_watch(False)
            time.sleep(0.05)
        finally:
            power.read = original
        return studio, calls

    def test_a_booted_phone_is_read_and_the_snapshot_reaches_the_page(self):
        studio, calls = self._run('booted')
        self.assertTrue(calls, 'the sampler never read a booted phone')
        self.assertEqual(calls[0], 'booted')
        self.assertEqual(studio.state()['power']['mode'], 'booted')

    def test_a_phone_in_dfu_is_not_read_because_the_relay_is_not_there(self):
        studio, calls = self._run('dfu')
        self.assertEqual(calls, [])
        self.assertIsNone(studio.state()['power'])


if __name__ == '__main__':
    unittest.main()
