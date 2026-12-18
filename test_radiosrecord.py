"""The radios card: five rows read from the phone, two that no PC can measure, and no guesses."""
import unittest
from unittest import mock

import radiosrecord as r

# What ideviceinfo prints, cut to the keys this card reads. A cellular phone with a SIM in it.
CELLULAR = """DeviceName: bench phone
ProductType: iPhone14,2
SerialNumber: F17ABCDEFGHI
WiFiAddress: 3c:2e:ff:11:22:33
BluetoothAddress: 3c:2e:ff:11:22:34
BasebandVersion: 3.60.02
BasebandStatus: BBInfoAvailable
BasebandSerialNumber: 1234567890
BasebandChipID: 50736
SIMStatus: kCTSIMSupportSIMStatusReady
IntegratedCircuitCardIdentity: 8921012345678901234
InternationalMobileEquipmentIdentity: 356789012345678
"""

# A Wi-Fi-only device: it says so instead of carrying a baseband section.
WIFI_ONLY = """DeviceName: bench pad
ProductType: iPhone14,4
WiFiAddress: 3c:2e:ff:aa:bb:cc
NoTelephonyCapabilty: true
"""

WIFI_PLIST = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Interface</key><dict><key>SSID</key><string>bench-net</string>
<key>RSSI</key><integer>-52</integer></dict></dict></plist>
"""


def fake_info(text, rc=0):
    return lambda root: {'rc': rc, 'text': text}


def fake_wifi(text):
    return lambda root: {'rc': 0, 'text': text}


class Base(unittest.TestCase):
    def read(self, info_text=CELLULAR, wifi_text=WIFI_PLIST, info_rc=0):
        with mock.patch.object(r, 'info', fake_info(info_text, info_rc)), \
                mock.patch.object(r, 'wifi_group', fake_wifi(wifi_text)):
            return r.record('/engine')

    def fields(self, record):
        return {field['key']: field for field in record['fields']}


class TestTheRows(Base):
    def test_the_seven_rows_are_printed_in_the_matrix_order_with_its_numbers_and_modes(self):
        rows = [(f['n'], f['key'], f['mode']) for f in self.read()['fields']]
        self.assertEqual(rows, [(1, 'wifi_address', 'U'), (2, 'bluetooth_address', 'U'),
                                (3, 'wifi_interface', 'U'), (4, 'baseband', 'U'),
                                (5, 'sim_state', 'U'), (6, 'cellular_test', '-'),
                                (7, 'gps_fix', '-')])

    def test_the_addresses_are_read_with_the_lockdown_key_they_came_from(self):
        fields = self.fields(self.read())
        self.assertEqual('read', fields['wifi_address']['state'])
        self.assertEqual('3c:2e:ff:11:22:33', fields['wifi_address']['value'])
        self.assertEqual('lockdown/WiFiAddress', fields['wifi_address']['source'])
        self.assertEqual('lockdown/BluetoothAddress', fields['bluetooth_address']['source'])

    def test_a_key_that_does_not_come_back_is_this_ios_not_reporting_it(self):
        fields = self.fields(self.read(info_text='ProductType: iPhone14,2\n'))
        for key, source_key in (('wifi_address', 'WiFiAddress'),
                                ('bluetooth_address', 'BluetoothAddress')):
            self.assertEqual('not-reported', fields[key]['state'])
            self.assertEqual('key-not-returned', fields[key]['reason'])
            self.assertEqual(source_key, fields[key]['extra']['key'],
                             'the row prints the key that did not answer')
            self.assertEqual('absent-is-not-missing', fields[key]['extra']['note'])
            self.assertNotIn('failed', str(fields[key]))

    def test_the_wifi_group_is_shown_as_raw_pairs_and_never_scored(self):
        field = self.fields(self.read())['wifi_interface']
        self.assertEqual('read', field['state'])
        self.assertEqual('', field['value'], 'raw pairs, not one invented summary value')
        self.assertIn('Interface/SSID=bench-net', field['extra']['published'])
        self.assertEqual('raw-evidence', field['extra']['note'])

    def test_a_silent_wifi_group_is_an_absence_with_its_reason(self):
        field = self.fields(self.read(wifi_text=''))['wifi_interface']
        self.assertEqual('not-reported', field['state'])
        self.assertEqual('no-answer', field['reason'])
        self.assertEqual('WiFi', field['extra']['group'])

    def test_the_baseband_section_is_published_key_by_key(self):
        field = self.fields(self.read())['baseband']
        self.assertEqual('read', field['state'])
        self.assertEqual('3.60.02', field['value'])
        self.assertEqual('lockdown/BasebandVersion', field['source'])
        self.assertIn('baseband_status=BBInfoAvailable', field['extra']['published'])
        self.assertEqual('baseband-caveat', field['extra']['note'])

    def test_a_wifi_only_device_is_not_applicable_rather_than_a_dead_modem(self):
        field = self.fields(self.read(info_text=WIFI_ONLY))['baseband']
        self.assertEqual('not-applicable', field['state'])
        self.assertEqual('no-telephony', field['reason'])
        self.assertEqual('wifi-only', field['extra']['note'])

    def test_a_cellular_phone_with_no_baseband_section_says_so_and_names_the_keys(self):
        text = 'ProductType: iPhone14,2\nWiFiAddress: 3c:2e:ff:11:22:33\n'
        field = self.fields(self.read(info_text=text))['baseband']
        self.assertEqual('not-reported', field['state'])
        self.assertEqual('no-baseband-section', field['reason'])
        self.assertIn('baseband_version', field['extra']['keys'])
        self.assertNotIn('failed', str(field))

    def test_the_sim_row_carries_its_caveat_and_claims_nothing_about_the_carrier(self):
        field = self.fields(self.read())['sim_state']
        self.assertEqual('read', field['state'])
        self.assertEqual('kCTSIMSupportSIMStatusReady', field['value'])
        self.assertEqual('lockdown/SIMStatus', field['source'])
        self.assertIn('sim_iccid=8921012345678901234', field['extra']['published'])
        self.assertEqual('sim-caveat', field['extra']['note'])

    def test_the_two_rows_with_no_host_path_say_that_and_give_the_device_step(self):
        fields = self.fields(self.read())
        for key, instead in (('cellular_test', 'field-test-on-device'),
                             ('gps_fix', 'gps-on-device')):
            field = fields[key]
            self.assertEqual('not-measurable', field['state'])
            self.assertEqual('no-pc-path', field['reason'])
            self.assertEqual('', field['value'])
            self.assertEqual(instead, field['extra']['instead'])

    def test_a_phone_that_answers_everything_still_leaves_the_two_unmeasurable_rows_empty(self):
        fields = self.fields(self.read())
        for key in ('cellular_test', 'gps_fix'):
            self.assertEqual('', fields[key]['value'])
            self.assertNotEqual('read', fields[key]['state'])

    def test_a_refused_read_does_not_turn_into_reported_values(self):
        fields = self.fields(self.read(info_text='', info_rc=1))
        for key in ('wifi_address', 'bluetooth_address', 'baseband', 'sim_state'):
            self.assertNotEqual('read', fields[key]['state'])
            self.assertEqual('', fields[key]['value'])


class TestTheParser(unittest.TestCase):
    def test_only_key_value_lines_become_values(self):
        parsed = r.lines('WiFiAddress: 3c:2e:ff:11:22:33\nno colon here\nSIMStatus:   \n'
                         'BasebandStatus: BBInfoAvailable\n')
        self.assertEqual({'WiFiAddress': '3c:2e:ff:11:22:33',
                          'BasebandStatus': 'BBInfoAvailable'}, parsed)

    def test_unreadable_plist_is_no_answer_not_a_crash(self):
        self.assertEqual([], r._wifi_pairs('not a plist'))


class TestReadOnly(unittest.TestCase):
    def test_the_module_has_no_write_path(self):
        with open(r.__file__.replace('.pyc', '.py'), encoding='utf-8') as handle:
            source = handle.read()
        for word in ('WriteFile', 'write(', 'open(', 'send', 'erase'):
            self.assertNotIn(word, source, word)


if __name__ == '__main__':
    unittest.main()
