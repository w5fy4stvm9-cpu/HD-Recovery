"""The swap table: two pairs, one mechanism, and the sentences that refuse to overclaim."""
import unittest

import usid


class TestPairs(unittest.TestCase):
    def test_both_pairs_are_read_from_the_table_in_both_directions(self):
        self.assertEqual(usid.partner(0x0B), 0x09)
        self.assertEqual(usid.partner(0x09), 0x0B)
        self.assertEqual(usid.partner(0x0A), 0x08)
        self.assertEqual(usid.partner(0x08), 0x0A)

    def test_a_usid_outside_the_table_has_no_partner(self):
        for other in (0x00, 0x05, 0x0C, 0x0F):
            self.assertIsNone(usid.partner(other))
            self.assertEqual(usid.pair_of(other), ())

    def test_a_decimal_is_not_read_as_hex(self):
        self.assertIsNone(usid.parse_usid('11'))
        self.assertEqual(usid.parse_usid(11), 0x0B)
        self.assertEqual(usid.parse_usid('0x08'), 0x08)
        self.assertEqual(usid.parse_usid('0x0B'), 0x0B)
        self.assertEqual(usid.parse_usid('0b'), 0x0B)
        self.assertEqual(usid.parse_usid('0B'), 0x0B)


class TestJudge(unittest.TestCase):
    def test_the_expected_usid_is_a_match(self):
        out = usid.judge('0x0B', '0x0B')
        self.assertTrue(out['ok'])
        self.assertEqual(out['kind'], 'match')

    def test_the_swap_partner_is_named_as_the_swap_and_not_as_another_part(self):
        out = usid.judge('0x0B', '0x09')
        self.assertEqual(out['kind'], 'swapped')
        self.assertEqual(out['partner'], '0x09')
        self.assertEqual(out['pair'], ['0x0B', '0x09'])
        text = ' '.join(out['sentences'])
        self.assertIn('SCLK', text)
        self.assertIn('партнёр по перестановке', text)
        self.assertIn('не другая деталь', text)

    def test_the_other_pair_is_also_recognised(self):
        self.assertEqual(usid.judge('0x0A', '0x08')['kind'], 'swapped')
        self.assertEqual(usid.judge('0x08', '0x0A')['kind'], 'swapped')

    def test_a_usid_the_table_does_not_cover_gets_no_cause(self):
        out = usid.judge('0x0B', '0x08')
        self.assertEqual(out['kind'], 'other')
        text = ' '.join(out['sentences'])
        self.assertIn('причину мы не называем', text)
        self.assertNotIn('SCLK', out['sentences'][0])

    def test_every_verdict_carries_the_limits_of_its_evidence(self):
        for expected, read in (('0x0B', '0x0B'), ('0x0B', '0x09'), ('0x0B', '0x08')):
            out = usid.judge(expected, read)
            self.assertIn('а не измерение вашей платы', out['sentences'][-1])

    def test_something_that_is_not_a_usid_is_refused_rather_than_judged(self):
        for bad in ('0x1B', '', None, 'zz', '0x0g'):
            out = usid.judge('0x0B', bad)
            self.assertFalse(out['ok'])
            self.assertEqual(out['error'], 'not-a-usid')
        # 0x00 is a real four-bit value the table simply does not pair, so it is judged, not refused
        self.assertEqual(usid.judge('0x0B', '0x00')['kind'], 'other')

    def test_the_source_names_the_table_and_the_mechanism(self):
        out = usid.judge('0x0B', '0x09')
        self.assertIn('Table 9', out['source'])
        self.assertIn('TR1273', out['source'])


if __name__ == '__main__':
    unittest.main()
