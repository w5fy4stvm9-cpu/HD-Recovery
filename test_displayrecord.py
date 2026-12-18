"""The display record: every field carries its value, its node and its key, or says why not."""
import unittest
from unittest import mock

import displayrecord as d
import iornodes


def entry(state='reported', node='', values=None, reason=''):
    return {'state': state, 'node': node, 'values': values or {}, 'reason': reason, 'tried': []}


class TestTheRecord(unittest.TestCase):
    def read(self, display=None, auth=None, touch=None):
        def fake_entry(root, node):
            if node in d.AUTH_NODES:
                if auth is not None and auth.get('node') == node:
                    return auth
                return entry('absent', node, reason='no_entry')
            if node in d.TOUCH_NODES:
                if touch is not None and touch.get('node') == node:
                    return touch
                return entry('absent', node, reason='no_entry')
            return entry('absent', node, reason='no_entry')

        with mock.patch.object(iornodes, 'display', lambda root: display or entry('absent', '', reason='no_entry')), \
                mock.patch.object(iornodes, 'entry', fake_entry):
            return d.record('/engine')

    def test_a_full_phone_fills_all_four_fields_with_their_sources(self):
        record = self.read(
            display=entry('reported', 'AppleCLCD2', {'Panel_ID': 'G9Q1234ABCD', 'LCDString': 'LPTSN123'}),
            auth=entry('reported', 'roswell', {'auth-passed': '1'}),
            touch=entry('reported', 'AppleMultitouchDevice', {'Product': 'T8020', 'Serial': 'MT123'}))
        fields = {field['key']: field for field in record['fields']}
        self.assertEqual(fields['module_serial']['value'], 'G9Q1234ABCD')
        self.assertEqual(fields['module_serial']['source'], 'AppleCLCD2/Panel_ID')
        self.assertEqual(fields['display_ic']['value'], '1')
        self.assertEqual(fields['display_ic']['source'], 'roswell/auth-passed')
        self.assertEqual(fields['lcd_string']['value'], 'LPTSN123')
        self.assertEqual(fields['lcd_string']['source'], 'AppleCLCD2/LCDString')
        self.assertEqual(fields['touch_ic']['source'], 'AppleMultitouchDevice')
        self.assertEqual(fields['touch_ic']['state'], 'not-reported')
        self.assertEqual(fields['touch_ic']['reason'], 'key-not-named-by-any-source')
        self.assertIn('Product=T8020', fields['touch_ic']['extra']['published'])

    def test_the_auth_node_that_answers_is_printed_as_the_evidence(self):
        record = self.read(auth=entry('reported', 'mogul-display', {'AuthPassed': '0'}))
        self.assertEqual(record['nodes']['auth']['node'], 'mogul-display')
        self.assertEqual(record['nodes']['auth']['tried'], ['mogul-display'])
        field = [f for f in record['fields'] if f['key'] == 'display_ic'][0]
        self.assertEqual(field['value'], '0')
        self.assertEqual(field['source'], 'mogul-display/AuthPassed')

    def test_a_generation_with_no_auth_node_says_not_reported_and_names_every_node_it_tried(self):
        record = self.read(display=entry('reported', 'AppleCLCD2', {'Panel_ID': 'X'}))
        field = [f for f in record['fields'] if f['key'] == 'display_ic'][0]
        self.assertEqual(field['state'], 'no-node')
        self.assertEqual(field['extra']['tried'], list(d.AUTH_NODES))

    def test_a_display_node_that_answers_without_a_serial_lists_the_keys_it_did_publish(self):
        record = self.read(display=entry('reported', 'AppleDCP', {'Something': 'else'}))
        field = [f for f in record['fields'] if f['key'] == 'module_serial'][0]
        self.assertEqual(field['state'], 'not-reported')
        self.assertEqual(field['reason'], 'no-serial-key')
        self.assertEqual(field['extra']['keys'], ['Something'])

    def test_no_display_node_at_all_is_a_different_sentence_from_a_missing_key(self):
        record = self.read()
        for key in ('module_serial', 'lcd_string'):
            field = [f for f in record['fields'] if f['key'] == key][0]
            self.assertEqual(field['state'], 'no-node')
            self.assertEqual(field['extra']['tried'], list(iornodes.DISPLAY_NODES))

    def test_nothing_in_the_record_claims_a_payload_exists(self):
        record = self.read()
        self.assertEqual(record['payloads']['models'], [])
        self.assertEqual(record['payloads']['reason'], 'no-list-in-this-build')
        self.assertEqual(record['payloads']['state'], 'no-node')
        self.assertEqual(record['payloads']['node'], '')

    def test_a_phone_with_an_auth_node_says_that_and_not_that_a_payload_exists(self):
        record = self.read(auth=entry('reported', 'roswell', {'auth-passed': '1'}))
        self.assertEqual(record['payloads']['state'], 'node-exposed')
        self.assertEqual(record['payloads']['node'], 'roswell')
        self.assertEqual(record['payloads']['models'], [])

    def test_the_touch_node_names_are_asked_in_order_and_the_spi_name_is_among_them(self):
        record = self.read(touch=entry('reported', 'AppleMultitouchSPI', {'ConfigID': 'B388'}))
        self.assertEqual(record['nodes']['touch']['node'], 'AppleMultitouchSPI')
        self.assertEqual(record['nodes']['touch']['tried'],
                         ['AppleMultitouchDevice', 'AppleMultitouchSPI'])

    def test_the_four_candidate_keys_are_surfaced_as_candidates_only(self):
        record = self.read(touch=entry('reported', 'AppleMultitouchSPI',
                                       {'ConfigID': 'B388', 'FirmwareVersion': 'G3P-01',
                                        'ProductID': '0x8020', 'ChipID': 'C1', 'Other': 'zzz'}))
        field = [f for f in record['fields'] if f['key'] == 'touch_ic'][0]
        self.assertEqual(field['state'], 'not-reported')
        candidates = {c['key']: c for c in field['extra']['candidates']}
        self.assertEqual(sorted(candidates), ['ChipID', 'ConfigID', 'FirmwareVersion', 'ProductID'])
        self.assertTrue(candidates['ConfigID']['chip_shaped'])
        self.assertTrue(candidates['ChipID']['chip_shaped'])
        self.assertFalse(candidates['FirmwareVersion']['chip_shaped'])
        self.assertFalse(candidates['ProductID']['chip_shaped'])
        # The raw strings stay the primary evidence, whatever the shape test says.
        self.assertIn('ConfigID=B388', field['extra']['published'])
        self.assertIn('Other=zzz', field['extra']['published'])
        self.assertEqual(field['value'], '')


class TestTheMatrixRows(unittest.TestCase):
    """The card is the matrix's seven rows, in its order, each with the mode the matrix gives it."""

    read = TestTheRecord.read

    def fields(self, record):
        return {field['key']: field for field in record['fields']}

    def test_the_seven_rows_are_printed_in_the_matrix_order_with_its_numbers_and_modes(self):
        record = self.read()
        rows = [(f['n'], f['key'], f['mode']) for f in record['fields'] if f['n']]
        self.assertEqual(rows, [(1, 'module_serial', 'U'), (2, 'display_ic', 'U'),
                                (3, 'driver_presence', 'U'), (4, 'touch_presence', 'U'),
                                (5, 'pixel_test', 'M'), (6, 'multitouch_test', 'M'),
                                (7, 'screen_capture', 'D')])

    def test_the_two_extra_readings_are_not_dressed_up_as_matrix_rows(self):
        record = self.read()
        extra = [f for f in record['fields'] if not f['n']]
        self.assertEqual([f['key'] for f in extra], ['touch_ic', 'lcd_string'])
        for field in extra:
            self.assertEqual(0, field['n'])

    def test_driver_presence_reads_the_node_that_answered_and_calls_itself_weak_evidence(self):
        field = self.fields(self.read(display=entry('reported', 'AppleDCP', {'Panel_ID': 'X'})))[
            'driver_presence']
        self.assertEqual('read', field['state'])
        self.assertEqual('AppleDCP', field['value'])
        self.assertEqual('AppleDCP', field['source'])
        self.assertEqual('weak-evidence', field['extra']['note'])

    def test_no_driver_node_is_a_no_node_and_names_what_was_tried(self):
        field = self.fields(self.read())['driver_presence']
        self.assertEqual('no-node', field['state'])
        self.assertEqual(list(iornodes.DISPLAY_NODES), field['extra']['tried'])
        self.assertEqual('', field['value'])

    def test_touch_presence_says_presence_only_and_claims_no_touch_report(self):
        field = self.fields(self.read(touch=entry('reported', 'AppleMultitouchDevice',
                                                  {'Product': 'T8020'})))['touch_presence']
        self.assertEqual('read', field['state'])
        self.assertEqual('AppleMultitouchDevice', field['value'])
        self.assertEqual('presence-only', field['extra']['note'])

    def test_the_pixel_and_touch_tests_are_on_the_phone_and_carry_the_device_step(self):
        fields = self.fields(self.read())
        for key, instead in (('pixel_test', 'pixel-test-on-device'),
                             ('multitouch_test', 'multitouch-test-on-device')):
            field = fields[key]
            self.assertEqual('on-device', field['state'])
            self.assertEqual('mode-M', field['reason'])
            self.assertEqual(instead, field['extra']['instead'])
            self.assertEqual('', field['value'], 'a test that runs on the phone has no value here')

    def test_the_screen_capture_is_not_in_this_build_and_says_what_it_would_not_prove(self):
        field = self.fields(self.read())['screen_capture']
        self.assertEqual('not-in-this-build', field['state'])
        self.assertEqual('mode-D', field['reason'])
        self.assertEqual('capture-needs-developer-service', field['extra']['instead'])
        self.assertEqual('', field['value'])

    def test_a_phone_that_answers_everything_still_leaves_the_three_phone_rows_unfilled(self):
        record = self.read(
            display=entry('reported', 'AppleCLCD2', {'Panel_ID': 'G9Q1234ABCD', 'LCDString': 'L'}),
            auth=entry('reported', 'mogul-display', {'auth-passed': '1'}),
            touch=entry('reported', 'AppleMultitouchSPI', {'ConfigID': 'B388'}))
        fields = self.fields(record)
        for key in ('pixel_test', 'multitouch_test', 'screen_capture'):
            self.assertEqual('', fields[key]['value'])
            self.assertNotEqual('read', fields[key]['state'])


class TestTheAuthFlagMeaning(unittest.TestCase):
    """The matrix gives this flag a meaning, so the row states it, and only for 1 and 0."""

    read = TestTheRecord.read

    def note(self, value):
        record = self.read(auth=entry('reported', 'roswell', {'auth-passed': value}))
        field = [f for f in record['fields'] if f['key'] == 'display_ic'][0]
        return field['extra'].get('note')

    def test_one_says_the_panel_and_its_chip_answered(self):
        self.assertEqual('auth-passed', self.note('1'))

    def test_zero_says_they_did_not_and_names_the_ios_warning(self):
        self.assertEqual('auth-failed', self.note('0'))

    def test_a_third_reading_carries_no_note_the_matrix_does_not_support(self):
        self.assertIsNone(self.note('2'))

    def test_the_row_says_where_the_unknown_part_sentence_comes_from(self):
        record = self.read(auth=entry('reported', 'roswell', {'auth-passed': '0'}))
        field = [f for f in record['fields'] if f['key'] == 'display_ic'][0]
        self.assertEqual('auth-attribution', field['extra']['attribution'],
                         'the matrix sentence about the iOS warning must be attributed on the row')


class TestReadOnly(unittest.TestCase):
    def test_the_module_has_no_write_path(self):
        with open(d.__file__.replace('.pyc', '.py'), encoding='utf-8') as handle:
            source = handle.read()
        for word in ('WriteFile', 'write(', 'open(', 'payload =', 'send'):
            self.assertNotIn(word, source, word)


if __name__ == '__main__':
    unittest.main()
