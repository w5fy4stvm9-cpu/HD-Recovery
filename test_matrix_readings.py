"""Which approved rows a read fills, and that a row is never filled from another row's source."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app as A
import core as c
import diagnostics_matrix as dm
import gauge
import matrix_readings as r

SMART_BATTERY = '''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CycleCount</key><integer>412</integer>
  <key>Voltage</key><integer>4021</integer>
  <key>InstantAmperage</key><integer>-412</integer>
  <key>Temperature</key><integer>3012</integer>
  <key>Serial</key><string>F5D1234567ABCDEF</string>
  <key>TrustedBatteryEnabled</key><integer>0</integer>
  <key>BatteryData</key><dict>
    <key>DesignCapacity</key><integer>3279</integer>
    <key>FullChargeCapacity</key><integer>3080</integer>
    <key>NominalChargeCapacity</key><integer>3120</integer>
  </dict>
</dict></plist>
'''

DOMAIN = '''BatteryCurrentCapacity: 87
BatteryIsCharging: true
ExternalConnected: true
FullyCharged: false
ExternalChargeCapable: true
'''

DISK = '''TotalDataCapacity: 127788924928
TotalDataAvailable: 44238192640
TotalSystemCapacity: 130000000000
'''

FIELDS = {'chip_id': '0x8110', 'board_id': '0x0C', 'hardware_platform': 't8101',
          'cpu': 'arm64e', 'hardware': 'D63AP', 'version': '18.3.1', 'build': '22D82',
          'product': 'iPhone14,2'}


def gauge_answer(text=SMART_BATTERY):
    # The gauge's own parse is the answer shape the app hands the matrix: the values, and the
    # path each one was found at under `keys`. No second contract to keep in step.
    values = gauge.parse(text)
    values['sources'] = {name: 'entry:AppleSmartBattery' for name in (values.get('keys') or {})}
    values['temperature_unit'] = gauge.HUNDREDTHS
    return {'state': 'reported', 'values': values}


class TestBattery(unittest.TestCase):
    def test_every_battery_row_a_read_can_fill_is_filled(self):
        readings = r.battery_from_gauge(gauge_answer())
        self.assertEqual(readings[(r.BATTERY, 1)]['value']['text'], '3279 mAh')
        self.assertEqual(readings[(r.BATTERY, 2)]['value']['text'], '3080 mAh')
        self.assertEqual(readings[(r.BATTERY, 3)]['value']['text'], '3120 mAh')
        self.assertEqual(readings[(r.BATTERY, 5)]['value']['text'], '412')
        self.assertEqual(readings[(r.BATTERY, 6)]['value']['text'], '-412 mA')
        self.assertEqual(readings[(r.BATTERY, 7)]['value']['text'], '4021 mV')
        self.assertEqual(readings[(r.BATTERY, 11)]['value']['text'], 'F5D1234567ABCDEF')
        self.assertEqual(readings[(r.BATTERY, 12)]['value']['text'], 'TrustedBatteryEnabled = 0')

    def test_health_is_computed_from_the_matrix_formula_and_labelled_computed(self):
        readings = r.battery_from_gauge(gauge_answer())
        health = readings[(r.BATTERY, 4)]
        self.assertEqual(health['value']['text'], '96%')       # ceil(3120 / 3279 * 100)
        self.assertEqual(health['note']['params'], {'nominal': '3120', 'design': '3279'})

    def test_a_nominal_capacity_never_answers_for_the_full_charge_row(self):
        text = SMART_BATTERY.replace('<key>FullChargeCapacity</key><integer>3080</integer>', '')
        readings = r.battery_from_gauge(gauge_answer(text))
        self.assertNotIn((r.BATTERY, 2), readings)
        self.assertEqual(readings[(r.BATTERY, 3)]['value']['text'], '3120 mAh')

    def test_a_missing_design_capacity_leaves_both_of_its_rows_out(self):
        text = SMART_BATTERY.replace('<key>DesignCapacity</key><integer>3279</integer>', '')
        readings = r.battery_from_gauge(gauge_answer(text))
        self.assertNotIn((r.BATTERY, 1), readings)
        self.assertNotIn((r.BATTERY, 4), readings)

    def test_the_temperature_is_shown_raw_with_both_readings_of_its_unit_named(self):
        temperature = r.battery_from_gauge(gauge_answer())[(r.BATTERY, 8)]
        self.assertEqual(temperature['value']['text'], '3012')
        self.assertTrue(temperature['caveat'])
        self.assertIn('pymobiledevice3', temperature['note']['key'])

    def test_charging_state_and_level_come_from_the_battery_domain(self):
        readings = r.battery_from_domain(DOMAIN)
        self.assertIn('ExternalConnected=true', readings[(r.BATTERY, 9)]['note']['text'])
        self.assertEqual(readings[(r.BATTERY, 10)]['value']['text'], '87%')

    def test_a_level_that_is_not_a_percentage_is_not_shown_as_one(self):
        readings = r.battery_from_domain(DOMAIN.replace('BatteryCurrentCapacity: 87', 'BatteryCurrentCapacity: 4300'))
        self.assertNotIn((r.BATTERY, 10), readings)

    def test_an_unplugged_phone_says_so_instead_of_showing_a_charge_state(self):
        readings = r.battery_from_domain(DOMAIN.replace('ExternalConnected: true', 'ExternalConnected: false')
                                         .replace('BatteryIsCharging: true', 'BatteryIsCharging: false'))
        self.assertEqual(len(readings[(r.BATTERY, 9)]['value']['parts']), 1)


class TestStorageAndSoc(unittest.TestCase):
    def test_storage_shows_free_and_total_from_the_disk_usage_domain(self):
        readings = r.storage_from_domain(DISK)
        text = readings[(r.STORAGE, 1)]['value']
        self.assertEqual(text['params'], {'free': '\u206641.2 GB\u2069', 'total': '\u2066119.0 GB\u2069'})
        self.assertIn('{free}', text['key'])

    def test_storage_without_the_free_figure_is_not_filled(self):
        self.assertEqual(r.storage_from_domain('TotalDataCapacity: 127788924928\n'), {})

    def test_the_soc_row_carries_the_phones_own_chip_and_board(self):
        readings = r.soc_from_fields(FIELDS)
        self.assertEqual(readings[(r.SOC, 1)]['value']['text'], 'ChipID 0x8110 · BoardId 0x0C')
        self.assertIn('t8101', readings[(r.SOC, 1)]['note']['parts'][1]['text'])

    def test_the_build_row_carries_the_version_and_the_build(self):
        self.assertEqual(r.soc_from_fields(FIELDS)[(r.SOC, 2)]['value']['text'], '18.3.1 (22D82)')

    def test_a_row_whose_source_is_empty_is_left_out(self):
        self.assertEqual(r.soc_from_fields({}), {})


class TestBuild(unittest.TestCase):
    def test_a_full_read_fills_fifteen_rows_and_leaves_the_rest_unread(self):
        readings = r.build(FIELDS, DISK, DOMAIN, gauge_answer())
        self.assertEqual(len(readings), 15)
        self.assertEqual(sorted(readings), sorted([
            (r.BATTERY, n) for n in range(1, 13)] + [(r.STORAGE, 1), (r.SOC, 1), (r.SOC, 2)]))

    def test_nothing_read_fills_nothing(self):
        self.assertEqual(r.build(), {})


class TestScreen(unittest.TestCase):
    def test_a_row_with_a_reading_shows_it_and_takes_the_evidence_class(self):
        readings = {(r.BATTERY, 1): {'value': {'text': '3279 mAh'}, 'note': {}, 'caveat': False},
                    (r.BATTERY, 5): {'value': {'text': '412'}, 'note': {}, 'caveat': False}}
        view = dm.view('U', readings=readings)
        rows = {(card['card'], row['n']): row for card in view['cards'] for row in card['rows']}
        self.assertEqual(rows[(r.BATTERY, 1)]['state'], 'measured')   # evidence V C X
        self.assertEqual(rows[(r.BATTERY, 1)]['value']['text'], '3279 mAh')
        self.assertEqual(rows[(r.BATTERY, 5)]['state'], 'caveat')     # evidence C X
        self.assertEqual(rows[(r.BATTERY, 5)]['value']['text'], '412')

    def test_an_unread_row_keeps_saying_it_is_unread(self):
        view = dm.view('U', readings={(r.BATTERY, 1): {'value': {'text': '3279 mAh'}}})
        rows = {(card['card'], row['n']): row for card in view['cards'] for row in card['rows']}
        self.assertEqual(rows[(r.BATTERY, 2)]['state'], 'unread')
        self.assertEqual(rows[(r.BATTERY, 2)]['value'], {})
        self.assertEqual(rows[(r.SOC, 5)]['state'], 'not-measurable')

    def test_a_caveat_this_module_could_not_settle_keeps_a_vendor_row_amber(self):
        view = dm.view('U', readings={(r.BATTERY, 8): {'value': {'text': '3012'}, 'caveat': True}})
        rows = {(card['card'], row['n']): row for card in view['cards'] for row in card['rows']}
        self.assertEqual(rows[(r.BATTERY, 8)]['state'], 'caveat')

    def test_a_recovery_phone_is_not_treated_as_a_matrix_mode(self):
        self.assertEqual(dm.mode_class('booted'), 'U')
        self.assertEqual(dm.mode_class('recovery'), 'recovery')
        row = {'card': r.BATTERY, 'n': 1, 'mode': 'U', 'evidence': 'V'}
        self.assertEqual(dm.state_for(row, dm.mode_class('recovery')), 'cannot')
        self.assertEqual(dm.state_for(row, dm.mode_class('')), 'unknown-mode')


class TestTheStudio(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        c.DATA = Path(self.tmp.name)
        self.studio = A.Studio()
        self.studio._device_details = {'state': 'ok', 'fields': dict(FIELDS)}

    def view(self, mode='booted'):
        with patch.object(c, 'attached_state', lambda root, timeout=20: (mode, '')), \
                patch.object(r, 'read', lambda root: {'disk': DISK, 'battery': DOMAIN, 'problems': []}), \
                patch.object(gauge, 'read', lambda root: gauge_answer()):
            return self.studio.diagnostics_matrix_view()

    def test_a_booted_phone_fills_the_rows_from_the_reads(self):
        view = self.view()
        rows = {(card['card'], row['n']): row for card in view['cards'] for row in card['rows']}
        self.assertEqual(view['mode'], 'U')
        self.assertEqual(view['mode_label'], 'booted')
        self.assertEqual(rows[(r.BATTERY, 1)]['value']['text'], '3279 mAh')
        self.assertEqual(rows[(r.STORAGE, 1)]['state'], 'measured')
        self.assertEqual(rows[(r.SOC, 1)]['value']['text'], 'ChipID 0x8110 · BoardId 0x0C')

    def test_a_phone_in_recovery_is_read_no_further_and_says_why(self):
        view = self.view('recovery')
        rows = {(card['card'], row['n']): row for card in view['cards'] for row in card['rows']}
        self.assertEqual(view['mode'], 'recovery')
        self.assertEqual(rows[(r.BATTERY, 1)]['state'], 'cannot')
        self.assertEqual(rows[(r.BATTERY, 1)]['value'], {})

    def test_nothing_read_means_every_row_still_says_so(self):
        with patch.object(c, 'attached_state', lambda root, timeout=20: ('noengine', '')):
            view = self.studio.diagnostics_matrix_view()
        self.assertEqual(view['mode'], '')
        self.assertEqual(view['mode_label'], 'noengine')
        rows = [(card['card'], row['n'], row['state']) for card in view['cards'] for row in card['rows']]
        self.assertTrue(all(state in ('unknown-mode', 'not-measurable') for _c, _n, state in rows))


if __name__ == '__main__':
    unittest.main()
