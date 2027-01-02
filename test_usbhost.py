# -*- coding: utf-8 -*-
"""The host's own view of the USB tree: what it establishes, and what it says it cannot.

The PowerShell answers below are written to the shape the script asks for. They are not captures
from a machine: the field names are the ones Get-PnpDevice and Get-PnpDeviceProperty return, and
the values are made up for the test.
"""
import json
import subprocess
import unittest

import usbhost


def answer(rows, code=0, stderr=''):
    return type('Done', (), {'returncode': code, 'stdout': json.dumps(rows), 'stderr': stderr})()


def reading(rows, **kwargs):
    return usbhost.read(runner=lambda *a, **k: answer(rows, **kwargs))


PHONE = {'instance': 'USB\\VID_05AC&PID_1281\\ABC123', 'name': 'Apple Mobile Device (DFU Mode)',
         'status': 'OK', 'problem': 'CM_PROB_NONE', 'class': 'USB',
         'properties': [{'key': 'DEVPKEY_Device_LocationInfo', 'value': 'Port_#0001.Hub_#0003'}]}
BROKEN = {'instance': 'USB\\VID_0000&PID_0002\\5&2A3B', 'name': 'Unknown USB Device (Device Descriptor Request Failed)',
          'status': 'Error', 'problem': 'CM_PROB_FAILED_START', 'class': 'USB', 'properties': []}


class WhatIsMeasured(unittest.TestCase):
    def test_the_hosts_devices_are_read_as_the_host_named_them(self):
        result = reading([PHONE])
        self.assertEqual(result['state'], 'ok')
        self.assertEqual(result['devices'][0]['instance'], PHONE['instance'])
        self.assertEqual(result['devices'][0]['name'], PHONE['name'])

    def test_a_node_windows_could_not_read_descriptors_from_is_a_descriptor_failure(self):
        result = reading([PHONE, BROKEN])
        self.assertEqual([item['instance'] for item in result['descriptor_failures']],
                         [BROKEN['instance']])
        self.assertEqual(result['descriptor_failures'][0]['problem'], 'CM_PROB_FAILED_START')

    def test_a_node_with_a_problem_code_is_reported_even_when_its_name_looks_healthy(self):
        stalled = dict(PHONE, problem='CM_PROB_FAILED_START')
        self.assertEqual(len(reading([stalled])['descriptor_failures']), 1)

    def test_a_speed_property_the_host_answers_is_reported_with_its_own_key_name(self):
        fast = dict(PHONE, properties=[{'key': 'DEVPKEY_Device_UsbSpeed', 'value': '480'}])
        result = reading([fast])
        self.assertEqual(result['speeds'], [{'instance': PHONE['instance'],
                                             'key': 'DEVPKEY_Device_UsbSpeed', 'value': '480'}])
        self.assertIn('link speed', result['measured'])

    def test_when_the_host_answers_no_speed_the_panel_is_told_it_was_not_read(self):
        result = reading([PHONE])
        self.assertEqual(result['speeds'], [])
        self.assertIn('link speed', result['not_measured'])
        self.assertNotIn('link speed', result['measured'])

    def test_no_number_is_invented_for_a_device_with_no_speed_property(self):
        # The instance id carries a product id; nothing here turns that into a speed.
        result = reading([PHONE])
        self.assertEqual(result['devices'][0]['instance'], PHONE['instance'])
        self.assertEqual([item['value'] for item in result['speeds']], [])


class WhatIsNotRead(unittest.TestCase):
    def test_a_host_with_no_powershell_is_a_state_not_a_crash(self):
        def boom(*a, **k):
            raise OSError('powershell not found')
        result = usbhost.read(runner=boom)
        self.assertEqual(result['state'], 'unavailable')
        self.assertIn('powershell', result['reason'])

    def test_a_failed_query_says_so_with_the_hosts_own_words(self):
        result = reading([], code=1, stderr='Access is denied')
        self.assertEqual(result['state'], 'failed')
        self.assertIn('Access is denied', result['reason'])

    def test_an_answer_in_another_shape_is_not_guessed_at(self):
        done = type('Done', (), {'returncode': 0, 'stdout': 'not json', 'stderr': ''})()
        result = usbhost.read(runner=lambda *a, **k: done)
        self.assertEqual(result['state'], 'unreadable')
        self.assertEqual(result['devices'], [])

    def test_the_script_carries_no_value_from_outside_it(self):
        # The command is one fixed string plus the tool's own arguments: nothing is interpolated.
        self.assertIn('Get-PnpDevice', usbhost.SCRIPT)
        self.assertNotIn('%s', usbhost.SCRIPT)
        self.assertNotIn('{0}', usbhost.SCRIPT)


if __name__ == '__main__':
    unittest.main()
