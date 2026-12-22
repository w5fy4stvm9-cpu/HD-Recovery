"""The mode history: one entry per change, the program's own clock, and never a guess."""
import unittest
from app import Studio


class ModeHistory(unittest.TestCase):
    def setUp(self):
        self.s = Studio()

    def test_one_entry_per_change_not_one_per_probe(self):
        for _ in range(5):
            self.s._note_mode({'mode': 'booted', 'pwnd': ''})
        self.assertEqual(len(self.s._mode_history), 1)
        self.s._note_mode({'mode': 'recovery', 'pwnd': ''})
        self.assertEqual([row['mode'] for row in self.s._mode_history], ['booted', 'recovery'])

    def test_a_new_pwnd_marker_is_a_new_state(self):
        self.s._note_mode({'mode': 'dfu', 'pwnd': ''})
        self.s._note_mode({'mode': 'dfu', 'pwnd': 'checkm8'})
        self.assertEqual([row['pwnd'] for row in self.s._mode_history], ['', 'checkm8'])

    def test_every_entry_carries_the_moment_it_was_seen(self):
        self.s._note_mode({'mode': 'booted', 'pwnd': ''})
        stamp = self.s._mode_history[0]['at']
        self.assertRegex(stamp, r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$')

    def test_a_reading_with_no_mode_writes_nothing(self):
        self.s._note_mode({})
        self.s._note_mode(None)
        self.assertEqual(self.s._mode_history, [])

    def test_the_list_is_bounded(self):
        for i in range(80):
            self.s._note_mode({'mode': 'm%d' % i, 'pwnd': ''})
        self.assertEqual(len(self.s._mode_history), 60)
        self.assertEqual(self.s._mode_history[-1]['mode'], 'm79')

    def test_the_page_is_given_the_list(self):
        self.s._note_mode({'mode': 'booted', 'pwnd': ''})
        self.assertEqual(self.s.state()['mode_history'][0]['mode'], 'booted')


if __name__ == '__main__':
    unittest.main()
