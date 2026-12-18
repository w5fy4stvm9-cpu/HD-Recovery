"""The audio card: presence where it can be read, and an honest absence everywhere else."""
import unittest
from unittest import mock

import audiorecord as a
import iornodes


class TestTheRecord(unittest.TestCase):
    def read(self, node='AppleCS35L27Amp', values=None, state='reported', reason=''):
        answer = {'state': state, 'node': node if state == 'reported' else '',
                  'values': values or {}, 'reason': reason}

        def fake_entry(root, name):
            if state == 'reported' and name == node:
                return answer
            return {'state': 'absent', 'node': name, 'values': {}, 'reason': 'no_entry'}

        with mock.patch.object(iornodes, 'entry', fake_entry):
            return a.record('/engine')

    def field(self, record, key):
        return [f for f in record['fields'] if f['key'] == key][0]

    def test_the_amplifier_node_that_answers_is_the_evidence(self):
        record = self.read(values={'Product': 'CS35L27'})
        amp = self.field(record, 'amplifier')
        self.assertEqual(amp['state'], 'read')
        self.assertEqual(amp['source'], 'AppleCS35L27Amp')
        self.assertEqual(amp['extra']['published'], ['Product=CS35L27'])
        self.assertEqual(amp['extra']['note'], 'presence-only')

    def test_no_amplifier_node_names_both_it_tried(self):
        record = self.read(state='absent', reason='no_entry')
        amp = self.field(record, 'amplifier')
        self.assertEqual(amp['state'], 'no-node')
        self.assertEqual(amp['extra']['tried'], ['AppleCS35L27Amp', 'AppleCS35L26Amp'])

    def test_every_row_the_pc_cannot_measure_says_so_and_says_what_to_do_instead(self):
        record = self.read()
        expected = {
            'tone_from_pc': ('not-measurable', 'speaker-test-on-device'),
            'record_from_pc': ('not-measurable', 'mic-test-on-device'),
            'speaker_test': ('on-device', 'speaker-test-on-device'),
            'mic_test': ('on-device', 'mic-test-on-device'),
            'factory_loopback': ('not-reachable', 'needs-signed-diag-image'),
        }
        for key, (state, instead) in expected.items():
            field = self.field(record, key)
            self.assertEqual(field['state'], state, key)
            self.assertEqual(field['extra']['instead'], instead, key)

    def test_no_row_claims_a_measurement_it_did_not_take(self):
        record = self.read()
        for field in record['fields']:
            if field['key'] == 'amplifier':
                continue
            self.assertEqual(field['value'], '', field['key'])
            self.assertEqual(field['source'], '', field['key'])


if __name__ == '__main__':
    unittest.main()
