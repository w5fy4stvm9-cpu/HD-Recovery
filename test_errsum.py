"""ERR_SUM: the bits the datasheet defines, and the sentence that keeps us off the part."""
import unittest

import errsum


class TestTheBits(unittest.TestCase):
    def test_a_clean_register_says_nothing_happened(self):
        out = errsum.decode(0x00)
        self.assertEqual(out['reading'], 'clear')
        self.assertEqual(out['bits'], [])
        self.assertEqual(out['sentences'][0], errsum.LABELS['clear'])

    def test_every_bit_is_decoded_with_its_datasheet_wording(self):
        for bit, field, meaning, kind in errsum.BITS:
            out = errsum.decode(1 << bit)
            self.assertEqual(len(out['bits']), 1)
            self.assertEqual(out['bits'][0]['field'], field)
            self.assertEqual(out['bits'][0]['meaning'], meaning)

    def test_parity_bits_are_read_as_the_line_not_the_part(self):
        for bit in (6, 4, 3):
            self.assertEqual(errsum.decode(1 << bit)['reading'], 'signal', bit)

    def test_command_bits_are_read_as_the_reader_not_the_part(self):
        for bit in (5, 2, 1, 0):
            self.assertEqual(errsum.decode(1 << bit)['reading'], 'command', bit)

    def test_both_kinds_together(self):
        out = errsum.decode(0x48)  # bit 6 parity and bit 3 parity and... 0x48 = 0100 1000 -> 6 and 3
        self.assertEqual(out['reading'], 'signal')
        out = errsum.decode(0x40 | 0x20)  # parity + command length
        self.assertEqual(out['reading'], 'both')

    def test_a_reserved_bit_is_not_interpreted(self):
        out = errsum.decode(0x80)
        self.assertTrue(out['reserved'])
        self.assertIn(errsum.LABELS['reserved'], out['sentences'])

    def test_it_accepts_the_string_a_register_read_returns(self):
        self.assertEqual(errsum.decode('0x40')['value'], '0x40')
        self.assertEqual(errsum.decode('40')['value'], '0x40')

    def test_a_value_that_is_not_a_byte_is_refused(self):
        self.assertFalse(errsum.decode(0x100)['ok'])
        self.assertFalse(errsum.decode('zz')['ok'])


class TestWhatItRefusesToClaim(unittest.TestCase):
    def test_no_sentence_calls_the_part_faulty(self):
        # The words may appear, but only inside a negation: «это не признак неисправной детали»
        # is the sentence doing its job. What may not appear is a sentence that asserts a fault.
        negations = ('не ', 'ни ', 'нет ', 'not ', 'never ')
        for key, sentence in errsum.LABELS.items():
            low = sentence.lower()
            for word in ('неисправ', 'брак', 'годен', 'faulty', 'pass', 'fail'):
                if word in low:
                    self.assertTrue(any(n in low for n in negations),
                                    f'{key} uses {word} without a negation: {sentence}')

    def test_every_decode_carries_the_limit(self):
        for value in (0x00, 0x40, 0x20, 0x80, 0x68):
            self.assertIn(errsum.LABELS['limits'], errsum.decode(value)['sentences'])

    def test_the_register_is_named(self):
        out = errsum.decode(0x40)
        self.assertEqual((out['register'], out['name']), ('0x24', 'ERR_SUM'))


if __name__ == '__main__':
    unittest.main()
