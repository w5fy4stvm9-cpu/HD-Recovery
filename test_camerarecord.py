"""The camera record: serials by position, the phone's own flags, and no verdict of its own."""
import plistlib
import unittest
from unittest import mock

import camerarecord as c
import iornodes


def plist(values):
    return plistlib.dumps(values).decode('utf-8')


FULL = {
    'FrontCameraModuleSerialNumString': 'F7Q1234ABCD',
    'FrontIRCameraModuleSerialNumString': 'F7Q9876ZYXW',
    'BackCameraModuleSerialNumString': 'B9K5678EFGH',
    'BackSuperWideCameraModuleSerialNumString': 'S1M9012IJKL',
    'BackDepthCameraModuleSerialNumString': 'D3N3456MNOP',
    'FrontCameraExpected': True,
    'BackCameraActive': 1,
    'BackCameraValidationStatus': 0,
}


class TestTheRecord(unittest.TestCase):
    def read(self, node='AppleH20CamIn', values=None, state='reported', reason=''):
        answer = {'state': state, 'node': node if state == 'reported' else '', 'values': {},
                  'raw': '', 'reason': reason, 'tried': []}
        if state == 'reported':
            text = plist(values if values is not None else FULL)
            answer['values'] = iornodes.parse(text)
            answer['raw'] = text

        def fake_entry(root, name):
            if name == node and state == 'reported':
                return answer
            return {'state': 'absent', 'node': name, 'values': {}, 'raw': '', 'reason': 'no_entry',
                    'tried': []}

        with mock.patch.object(iornodes, 'entry', fake_entry):
            return c.record('/engine')

    def field(self, record, key):
        return [f for f in record['fields'] if f['key'] == key][0]

    def test_every_position_the_phone_publishes_is_listed_with_its_source(self):
        record = self.read()
        serials = self.field(record, 'module_serials')
        positions = {item['position']: item for item in serials['extra']['positions']}
        self.assertEqual(sorted(positions), ['Back', 'BackDepth', 'BackSuperWide', 'Front', 'FrontIR'])
        self.assertEqual(positions['Front']['serial'], 'F7Q1234ABCD')
        self.assertEqual(positions['Front']['source'], 'AppleH20CamIn/FrontCameraModuleSerialNumString')

    def test_the_depth_serials_are_grouped_by_position_name(self):
        record = self.read()
        depth = self.field(record, 'depth_serials')['extra']['depth']
        self.assertEqual(depth['truedepth']['serial'], 'F7Q9876ZYXW',
                         'TrueDepth is the front IR module, which publishes its own serial')
        self.assertEqual(depth['lidar']['serial'], 'D3N3456MNOP')

    def test_the_front_camera_serial_is_never_reported_as_the_depth_camera(self):
        """One reading dressed as two.

        The page printed the front camera's serial under a TrueDepth heading with the front
        camera's own source beside it, so a technician saw two parts where the phone had one.
        """
        record = self.read()
        depth = self.field(record, 'depth_serials')['extra']['depth']
        self.assertNotEqual(depth['truedepth']['serial'], 'F7Q1234ABCD')
        self.assertNotIn('FrontCameraModuleSerialNumString', depth['truedepth']['source'])

    def test_a_phone_with_no_ir_serial_does_not_borrow_the_front_one(self):
        values = {key: value for key, value in FULL.items()
                  if key != 'FrontIRCameraModuleSerialNumString'}
        record = self.read(values=values)
        depth = self.field(record, 'depth_serials')
        self.assertNotIn('truedepth', depth['extra'].get('depth', {}),
                         "no IR serial means no TrueDepth reading, never the front camera's")

    def test_a_model_without_a_depth_camera_says_which_positions_it_did_publish(self):
        values = {key: value for key, value in FULL.items()
                  if 'Depth' not in key and not key.startswith('Front')}
        record = self.read(values=values)
        depth = self.field(record, 'depth_serials')
        self.assertEqual(depth['state'], 'not-reported')
        self.assertEqual(depth['reason'], 'no-depth-serial')
        self.assertEqual(depth['extra']['positions'], ['Back', 'BackSuperWide'])

    def test_the_flags_are_the_phones_own_keys_and_values(self):
        record = self.read()
        flags = self.field(record, 'flags')
        self.assertEqual(flags['state'], 'read')
        self.assertIn('FrontCameraExpected=True', flags['extra']['published'])
        self.assertIn('BackCameraActive=1', flags['extra']['published'])

    def test_validation_is_shown_raw_and_never_as_a_verdict(self):
        record = self.read()
        validation = self.field(record, 'validation')
        self.assertEqual(validation['extra']['published'], ['BackCameraValidationStatus=0'])
        self.assertEqual(validation['value'], '')
        self.assertEqual(validation['state'], 'read')

    def test_image_quality_is_named_as_the_on_device_judgement_it_is(self):
        record = self.read()
        quality = self.field(record, 'image_quality')
        self.assertEqual(quality['state'], 'not-measurable')
        self.assertEqual(quality['reason'], 'human-judged')

    def test_no_camera_node_answering_names_every_node_it_tried(self):
        record = self.read(state='absent', reason='no_entry')
        serials = self.field(record, 'module_serials')
        self.assertEqual(serials['state'], 'no-node')
        self.assertEqual(serials['extra']['tried'], list(iornodes.CAMERA_NODES))

    def test_a_node_that_answers_without_a_serial_lists_the_keys_it_did_publish(self):
        record = self.read(values={'SomethingElse': 'x'})
        serials = self.field(record, 'module_serials')
        self.assertEqual(serials['state'], 'not-reported')
        self.assertEqual(serials['extra']['keys'], ['SomethingElse'])


class TestReadOnly(unittest.TestCase):
    def test_the_module_has_no_write_path(self):
        with open(c.__file__.replace('.pyc', '.py'), encoding='utf-8') as handle:
            source = handle.read()
        for word in ('WriteFile', 'open(', 'send', 'payload ='):
            self.assertNotIn(word, source, word)


if __name__ == '__main__':
    unittest.main()
