"""The sensors and buttons card: two presence reads, three rows that say why they cannot be read."""
import unittest
from unittest import mock

import iornodes
import sensorsrecord as s


def entry(state='reported', node='', values=None, reason=''):
    return {'state': state, 'node': node, 'values': values or {}, 'reason': reason, 'tried': []}


class Base(unittest.TestCase):
    def read(self, answers=None):
        answers = answers or {}

        def fake_entry(root, node):
            if node in answers:
                return answers[node]
            return entry('absent', node, reason='no_entry')

        with mock.patch.object(iornodes, 'entry', fake_entry):
            return s.record('/engine')

    def fields(self, record):
        return {field['key']: field for field in record['fields']}


class TestTheRows(Base):
    def test_the_five_rows_are_in_the_matrix_order_with_its_modes(self):
        rows = [(f['n'], f['key'], f['mode']) for f in self.read()['fields']]
        self.assertEqual(rows, [(1, 'sensor_values', '-'), (2, 'button_test', '-'),
                                (3, 'faceid_presence', 'U'), (4, 'touchid_presence', 'U'),
                                (5, 'faceid_test', 'M')])

    def test_sensor_values_say_a_device_app_is_the_only_route(self):
        field = self.fields(self.read())['sensor_values']
        self.assertEqual('not-measurable', field['state'])
        self.assertEqual('needs-device-app', field['reason'])
        self.assertEqual('sensor-app-on-device', field['extra']['instead'])
        self.assertEqual('', field['value'])

    def test_the_button_row_offers_a_checklist_instead_of_a_test(self):
        field = self.fields(self.read())['button_test']
        self.assertEqual('not-measurable', field['state'])
        self.assertEqual('no-host-path', field['reason'])
        self.assertEqual('button-checklist-on-device', field['extra']['instead'])

    def test_face_id_presence_reports_the_node_that_answered(self):
        field = self.fields(self.read({'AppleH13PearlCam': entry('reported', 'AppleH13PearlCam',
                                                                {'PearlSerial': 'X'})}))[
            'faceid_presence']
        self.assertEqual('read', field['state'])
        self.assertEqual('AppleH13PearlCam', field['value'])
        self.assertEqual('AppleH13PearlCam', field['source'])
        self.assertEqual('presence-only', field['extra']['note'])
        self.assertIn('PearlSerial', field['extra']['published'])

    def test_touch_id_presence_reports_the_node_that_answered(self):
        field = self.fields(self.read({'AppleSandDollar': entry('reported', 'AppleSandDollar')}))[
            'touchid_presence']
        self.assertEqual('read', field['state'])
        self.assertEqual('AppleSandDollar', field['value'])

    def test_a_model_without_the_stack_names_every_node_it_tried_and_does_not_call_it_a_fault(self):
        fields = self.fields(self.read())
        for key, tried in (('faceid_presence', list(s.FACEID_NODES)),
                           ('touchid_presence', list(s.TOUCHID_NODES))):
            field = fields[key]
            self.assertEqual('no-node', field['state'])
            self.assertEqual('no-node-answered', field['reason'])
            self.assertEqual(tried, field['extra']['tried'])
            self.assertEqual('not-this-model', field['extra']['note'])
            self.assertEqual('', field['value'])

    def test_the_face_id_test_runs_on_the_phone_and_carries_the_device_step(self):
        field = self.fields(self.read())['faceid_test']
        self.assertEqual('on-device', field['state'])
        self.assertEqual('mode-M', field['reason'])
        self.assertEqual('faceid-test-on-device', field['extra']['instead'])
        self.assertEqual('', field['value'])

    def test_presence_never_becomes_a_verdict(self):
        record = self.read({'ApplePearlSEPDriver': entry('reported', 'ApplePearlSEPDriver')})
        text = str(record).lower()
        for word in ('unlock', 'recognis', 'recogniz', 'original', 'genuine'):
            self.assertNotIn(word, text, word)


class TestReadOnly(unittest.TestCase):
    def test_the_module_has_no_write_path(self):
        with open(s.__file__.replace('.pyc', '.py'), encoding='utf-8') as handle:
            source = handle.read()
        for word in ('WriteFile', 'write(', 'open(', 'send', 'erase'):
            self.assertNotIn(word, source, word)


if __name__ == '__main__':
    unittest.main()
