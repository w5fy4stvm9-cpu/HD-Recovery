"""What the entry probe reads, and what it refuses to read out of a key that only looks right."""
import plistlib
import unittest
from unittest.mock import patch

import iornodes
import nodefields


def answer(node, data):
    """The shape iornodes.entry returns for an entry the phone published."""
    text = plistlib.dumps(data).decode('utf-8')
    return {'state': 'reported', 'node': node, 'values': iornodes.parse(text),
            'reason': '', 'raw': text}


def missing(node):
    return {'state': 'absent', 'node': node, 'values': {}, 'reason': 'no_entry',
            'detail': '', 'raw': ''}


class Storage(unittest.TestCase):
    def test_the_cell_width_is_read_and_names_its_entry(self):
        with patch.object(nodefields.iornodes, 'entry',
                          lambda root, node: answer(node, {'default-bits-per-cell': 3})):
            got = nodefields.read('/engine')['storage_type']
        self.assertEqual(got['state'], 'read')
        self.assertEqual(got['value'], 'TLC')
        self.assertEqual(got['source'], 'ASPStorage/default-bits-per-cell')

    def test_a_width_the_table_does_not_name_is_printed_as_the_number(self):
        with patch.object(nodefields.iornodes, 'entry',
                          lambda root, node: answer(node, {'default-bits-per-cell': 5})):
            got = nodefields.read('/engine')['storage_type']
        self.assertEqual(got['value'], '5')

    def test_an_entry_that_answers_without_the_key_is_not_called_nand_data(self):
        with patch.object(nodefields.iornodes, 'entry',
                          lambda root, node: answer(node, {'SomeOtherKey': 'x'})):
            got = nodefields.read('/engine')['storage_type']
        self.assertEqual(got['state'], 'absent')
        self.assertEqual(got['reason'], 'not_in_nodes')
        self.assertEqual(got['tried'], ['ASPStorage/default-bits-per-cell'])

    def test_an_entry_that_never_answered_says_where_the_value_lives(self):
        with patch.object(nodefields.iornodes, 'entry', lambda root, node: missing(node)), \
             patch.object(nodefields.iornodes, 'cameras',
                          lambda root: {'state': 'absent', 'node': '', 'values': {},
                                        'tried': ['AppleH13CamIn'], 'reason': 'no_entry',
                                        'raw': ''}):
            got = nodefields.read('/engine')['storage_type']
        self.assertEqual(got['reason'], 'nand_syscfg')


class Serials(unittest.TestCase):
    """A serial is taken only from a key that ends the way the phone ends a serial key."""

    CAMERA = {'FrontIRCameraModuleSerialNumString': 'DNM027736ZDN9671E',
              'FrontIRStructuredLightProjectorModuleSerialNumString': 'DN803132DRMN283QW',
              'BackSuperWideCameraModuleSerialNumString': 'D4T1234567ABCDEF',
              'BackSuperWideCameraModuleSerialNumStringExpected': True,
              'CoverglassSerialNumString': 'GHC03941H1DPFFK9G'}

    def read(self, camera=None):
        camera = camera or self.CAMERA
        with patch.object(nodefields.iornodes, 'cameras',
                          lambda root: {'state': 'reported', 'node': 'AppleH13CamIn',
                                        'values': {}, 'tried': ['AppleH13CamIn'], 'reason': '',
                                        'raw': plistlib.dumps(camera).decode('utf-8')}), \
             patch.object(nodefields.iornodes, 'entry', lambda root, node: missing(node)):
            return nodefields.read('/engine')

    def test_the_projector_and_the_ir_camera_do_not_swap_serials(self):
        got = self.read()
        self.assertEqual(got['dot_matrix']['value'], 'DN803132DRMN283QW')
        self.assertEqual(got['dot_matrix']['source'],
                         'AppleH13CamIn/FrontIRStructuredLightProjectorModuleSerialNumString')
        self.assertEqual(got['front_ir']['value'], 'DNM027736ZDN9671E')
        self.assertEqual(got['front_ir']['source'],
                         'AppleH13CamIn/FrontIRCameraModuleSerialNumString')

    def test_the_boolean_beside_a_serial_is_not_a_serial(self):
        got = self.read()
        self.assertEqual(got['dot_matrix']['value'], 'DN803132DRMN283QW')
        self.assertNotIn('Expected', got['dot_matrix']['source'])

    def test_the_cover_code_comes_from_its_own_key(self):
        self.assertEqual(self.read()['cover']['value'], 'GHC03941H1DPFFK9G')

    def test_a_serial_no_node_named_names_the_nodes_it_asked(self):
        got = self.read()
        self.assertEqual(got['ambient']['state'], 'absent')
        self.assertEqual(got['ambient']['reason'], 'not_in_nodes')
        self.assertIn('AppleH13CamIn', got['ambient']['tried'])

    def test_the_wifi_serial_is_not_claimed_by_a_node_that_never_had_it(self):
        got = self.read()
        self.assertEqual(got['wifi_serial']['reason'], 'nand_syscfg')

    def test_the_wifi_module_prints_the_key_it_came_from(self):
        def entry(root, node):
            if node == 'AppleBCMWLANCore':
                return answer(node, {'ModuleInfo': 'Low Temp WiFi (US)'})
            return missing(node)
        with patch.object(nodefields.iornodes, 'entry', entry), \
             patch.object(nodefields.iornodes, 'cameras', lambda root: missing('')):
            got = nodefields.read('/engine')['wifi_module']
        self.assertEqual(got['value'], 'Low Temp WiFi (US)')
        self.assertEqual(got['source'], 'AppleBCMWLANCore/ModuleInfo')

    def test_each_entry_is_asked_once(self):
        asked = []

        def entry(root, node):
            asked.append(node)
            return missing(node)
        with patch.object(nodefields.iornodes, 'entry', entry), \
             patch.object(nodefields.iornodes, 'cameras', lambda root: missing('')):
            nodefields.read('/engine')
        self.assertEqual(len(asked), len(set(asked)), asked)
        self.assertEqual(set(asked), set(nodefields.NODES))
