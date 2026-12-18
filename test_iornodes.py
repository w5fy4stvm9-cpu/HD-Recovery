import plistlib
import unittest
from unittest.mock import patch

import iornodes


def entry_plist(mapping):
    return plistlib.dumps(mapping).decode('utf-8')


CAMERA = entry_plist({'BackCameraStreaming': False,
                      'BackSuperWideCameraExpected': True,
                      'BackSuperWideCameraModuleSerialNumString': 'DNL3375372Z1V6P4V',
                      'BackCameraModuleSerialNumString': 'R9Z8K1L2',
                      'FrontCameraModuleSerialNumString': 'F1A2B3C4'})


class OneEntry(unittest.TestCase):
    def test_the_strings_are_read_by_key_name(self):
        values = iornodes.parse(CAMERA)
        self.assertEqual(values['BackCameraModuleSerialNumString'], 'R9Z8K1L2')
        self.assertNotIn('BackCameraStreaming', values)

    def test_output_that_is_not_a_plist_is_no_entry(self):
        self.assertEqual(iornodes.parse('ERROR: Unable to retrieve IORegistry from device.'), {})

    def test_a_node_that_answers_ends_the_search(self):
        with patch.object(iornodes, 'entry', side_effect=lambda root, node: (
                {'state': 'absent', 'node': node, 'values': {}, 'reason': 'exit 1'} if node != 'AppleH13CamIn'
                else {'state': 'reported', 'node': node, 'values': iornodes.parse(CAMERA), 'reason': ''})):
            result = iornodes.cameras('/engine')
        self.assertEqual(result['state'], 'reported')
        self.assertEqual(result['node'], 'AppleH13CamIn')
        self.assertEqual(result['values']['Front'], 'F1A2B3C4')
        self.assertEqual(result['values']['Back'], 'R9Z8K1L2')
        self.assertEqual(result['values']['BackSuperWide'], 'DNL3375372Z1V6P4V')

    def test_no_camera_node_answering_is_absent_and_says_what_was_asked(self):
        with patch.object(iornodes, 'entry', return_value={'state': 'absent', 'node': '', 'values': {}, 'reason': 'exit 1'}):
            result = iornodes.cameras('/engine')
        self.assertEqual(result['state'], 'absent')
        self.assertEqual(len(result['tried']), len(iornodes.CAMERA_NODES))
        self.assertEqual(result['tried'][0], 'AppleH20CamIn')

    def test_the_panel_value_is_taken_from_the_display_node(self):
        values = {'Panel_ID': 'J5VHKU005C8000L4C+A+A19457', 'PanelSerialNumber': 'OTHER'}
        with patch.object(iornodes, 'entry', return_value={'state': 'reported', 'node': 'AppleCLCD2',
                                                           'values': values, 'reason': ''}):
            result = iornodes.display('/engine')
        self.assertEqual(result['state'], 'reported')
        self.assertEqual(result['values']['panel'], 'J5VHKU005C8000L4C+A+A19457')


if __name__ == '__main__':
    unittest.main()
