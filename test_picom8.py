"""The picom8 section: what it names, what it refuses, and what it does not ship."""
import tempfile
import unittest
from pathlib import Path

import arduino_a5
import picom8


class TestTheSection(unittest.TestCase):
    def test_the_board_entry_is_shaped_like_the_usbliter8_boards_beside_it(self):
        board, = picom8.boards()
        self.assertEqual({'key', 'label', 'chip', 'image', 'note'}, set(board))
        self.assertEqual('picom8', board['key'])
        self.assertEqual('RP2040', board['chip'])

    def test_the_five_models_come_from_the_same_table_the_arduino_path_uses(self):
        self.assertEqual([m['key'] for m in arduino_a5.MODELS], [m['key'] for m in picom8.models()])

    def test_every_model_names_an_image_that_exists_in_the_firmware_set(self):
        for model in picom8.models():
            self.assertIn(model['image'], ('8940.uf2', '8942.uf2', '8945.uf2'), model)
            self.assertEqual(model['image'], picom8.CPID_IMAGE[model['cpid']])

    def test_a_plan_for_a_model_carries_its_image_the_place_and_the_led(self):
        plan = picom8.plan('ipad3')
        self.assertEqual('8945.uf2', plan['image'])
        self.assertEqual(picom8.WHERE, plan['where'])
        self.assertEqual([led['key'] for led in picom8.LED], [led['key'] for led in plan['led']])

    def test_a_model_that_is_not_one_of_the_five_gets_no_plan(self):
        self.assertIsNone(picom8.plan('ipad9'))
        self.assertIsNone(picom8.plan(''))

    def test_the_page_payload_carries_the_models_the_led_and_the_place(self):
        info = picom8.info()
        self.assertEqual({'key', 'where', 'models', 'led'}, set(info))
        self.assertEqual(5, len(info['models']))
        self.assertEqual(4, len(info['led']))

    def test_the_led_legend_matches_what_the_firmware_shows(self):
        self.assertEqual(['waiting', 'working', 'done', 'not-dfu'], [led['key'] for led in picom8.LED])
        self.assertEqual(['1s', 'fast', '0.5s', 'double'], [led['blink'] for led in picom8.LED])


class TestWhatShips(unittest.TestCase):
    def test_no_uf2_is_carried_in_the_tree(self):
        root = Path(__file__).parent
        found = [str(p) for p in root.rglob('*.uf2')]
        self.assertEqual([], found)

    def test_the_module_holds_no_image_bytes_and_no_path_to_one(self):
        text = Path(picom8.__file__).read_text(encoding='utf-8')
        for name in ('8940.uf2', '8942.uf2', '8945.uf2'):
            self.assertIn(name, text)
        self.assertNotIn('base64', text)
        self.assertNotIn('/downloads', text)


class TestTheStudio(unittest.TestCase):
    def setUp(self):
        import core as c
        import app as A
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        c.DATA = Path(self.tmp.name)
        self.studio = A.Studio()

    def test_the_rig_starts_with_no_port_at_all(self):
        answer = self.studio.arduino_start('', 'ipad3', 'picom8', 'a5')
        self.assertTrue(answer['ok'], answer)
        state = self.studio.arduino_state()
        self.assertEqual('armed', state['state'])
        self.assertEqual('', state['port'])
        self.assertEqual('8945.uf2', state['plan']['image'])

    def test_a_chip_this_firmware_cannot_pwn_is_refused_before_anything_is_armed(self):
        answer = self.studio.arduino_start('', 'ipad3', 'picom8', 'a12')
        self.assertFalse(answer['ok'])
        self.assertIn('A5', answer['error'])
        self.assertEqual('idle', self.studio.arduino_state()['state'])

    def test_a_model_that_is_not_one_of_the_five_is_refused(self):
        self.assertFalse(self.studio.arduino_start('', 'ipad9', 'picom8', 'a5')['ok'])

    def test_stopping_an_armed_rig_clears_it_because_nothing_is_running(self):
        self.studio.arduino_start('', 'ipad3', 'picom8', 'a5')
        self.studio.arduino_cancel()
        self.assertEqual('idle', self.studio.arduino_state()['state'])

    def test_the_arduino_path_still_refuses_a_missing_port(self):
        self.assertFalse(self.studio.arduino_start('', 'ipad3', 'arduino', 'a5')['ok'])

    def test_the_ports_payload_carries_the_picom8_section(self):
        payload = self.studio.arduino_ports()
        self.assertIn('picom8', payload)
        self.assertIn('picom8', [b['key'] for b in payload['boards']])


if __name__ == '__main__':
    unittest.main()
