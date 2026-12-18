"""The matrix: 53 approved rows, and the honest state of each one in each mode."""
import unittest

import diagnostics_matrix as m


class TestRows(unittest.TestCase):
    def test_the_approved_set_is_all_there(self):
        cards = m.cards()
        self.assertEqual(len(cards), 8)
        self.assertEqual(sum(len(card['rows']) for card in cards), 53)

    def test_every_row_carries_its_source_and_its_meaning(self):
        for card in m.cards():
            for row in card['rows']:
                self.assertTrue(row['source'], row['capability'])
                self.assertTrue(row['meaning'], row['capability'])
                self.assertIn(row['mode'], ('U', 'U*', 'D', 'M', 'F', '-'))

    def test_every_row_is_named_in_arabic_with_its_english_term(self):
        for card in m.cards():
            self.assertTrue(card['card_ar'], card['card'])
            for row in card['rows']:
                self.assertTrue(row['capability_ar'], row['capability'])
                self.assertNotIn('(', row['capability_ar'], row['capability'])
                self.assertRegex(row['capability_ar'], r'[\u0600-\u06FF]', row['capability'])

    def test_the_arabic_names_do_not_glue_the_article_to_a_latin_word(self):
        for card in m.cards():
            for row in card['rows']:
                self.assertNotIn('الـ', row['capability_ar'], row['capability'])

    def test_the_six_unverified_items_travel_with_the_data(self):
        self.assertEqual(len(m.data()['unverified']), 6)
        self.assertIn('RAM size', ' '.join(m.data()['unverified']))

    def test_the_open_ios_27_disagreement_is_kept_rather_than_settled(self):
        self.assertIn('BatteryData', m.data()['open_disagreement'])


class TestState(unittest.TestCase):
    ROW = {'card': 'Battery and charging', 'n': 5, 'mode': 'U', 'evidence': 'C X'}

    def test_a_pc_unmeasurable_row_says_so_in_any_mode(self):
        row = {'card': 'Audio and microphone', 'n': 2, 'mode': '-', 'evidence': 'V C'}
        self.assertEqual(m.state_for(row, 'U'), 'not-measurable')

    def test_a_row_that_needs_another_mode_is_not_shown_as_a_reading(self):
        self.assertEqual(m.state_for(self.ROW, 'recovery'), 'cannot')

    def test_an_unread_mode_is_not_a_pass(self):
        self.assertEqual(m.state_for(self.ROW, ''), 'unknown-mode')

    def test_a_row_in_the_right_mode_with_no_reading_is_unread_not_a_cannot(self):
        self.assertEqual(m.state_for(self.ROW, 'U', measured=False), 'unread')
        self.assertNotEqual(m.LABELS['unread'], m.LABELS['cannot'])

    def test_a_reading_with_community_evidence_is_shown_with_its_caveat(self):
        self.assertEqual(m.state_for(self.ROW, 'U', measured=True), 'caveat')

    def test_a_reading_with_vendor_evidence_is_a_plain_measurement(self):
        row = dict(self.ROW, evidence='V C X')
        self.assertEqual(m.state_for(row, 'U', measured=True), 'measured')


class TestView(unittest.TestCase):
    def test_the_view_counts_what_each_card_can_say_right_now(self):
        view = m.view('U')
        self.assertEqual(view['total'], 53)
        battery = [card for card in view['cards'] if card['card'] == 'Battery and charging'][0]
        self.assertEqual(battery['counts'].get('unread'), 12)
        self.assertEqual(battery['counts'].get('cannot'), None)

    def test_one_measured_row_moves_only_itself(self):
        view = m.view('U', measured=[('Battery and charging', 5)])
        battery = [card for card in view['cards'] if card['card'] == 'Battery and charging'][0]
        row = [r for r in battery['rows'] if r['n'] == 5][0]
        self.assertEqual(row['state'], 'caveat')
        self.assertEqual(battery['counts'].get('unread'), 11)


if __name__ == '__main__':
    unittest.main()
