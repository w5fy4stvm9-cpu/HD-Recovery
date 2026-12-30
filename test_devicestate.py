"""The state reader: what the device said, and what it did not."""
import unittest

import devicestate

RECOVERY = """CPID: 0x8010
CPRV: 0x11
BDID: 0x0C
ECID: 0x1234567890ABCDEF
CPFM: 0x03
SCEP: 0x01
IBFL: 0x32
SRTG: iBoot-3859.0.59.101.3
SRNM: C39Q1234N72J
MODE: Recovery
PRODUCT: iPhone9,3
MODEL: d101ap
"""

PWND = RECOVERY.replace('MODE: Recovery', 'MODE: DFU') + 'PWND:[checkm8]\n'


class TestRead(unittest.TestCase):
    def test_a_recovery_device_is_reported_as_the_word_it_printed(self):
        state = devicestate.read(RECOVERY)
        self.assertTrue(state['ok'])
        self.assertEqual(state['state'], 'present')
        self.assertEqual(state['mode'], 'recovery')
        self.assertEqual(state['mode_word'], 'Recovery')
        self.assertEqual(state['serial'], 'C39Q1234N72J')
        self.assertEqual(state['cpid'], '0x8010')

    def test_a_pwned_marker_is_reported_with_the_word_the_device_printed(self):
        state = devicestate.read(PWND)
        self.assertEqual(state['mode'], 'dfu')
        self.assertTrue(state['pwned'])
        self.assertEqual(state['pwned_marker'], 'checkm8')

    def test_a_device_that_says_nothing_about_pwned_is_not_called_unpwned(self):
        state = devicestate.read(RECOVERY)
        self.assertFalse(state['pwned'])
        self.assertIn('молчит', state['pwned_note'])

    def test_no_device_is_its_own_state_and_pwned_is_not_a_false_answer(self):
        state = devicestate.read('')
        self.assertEqual(state['state'], 'absent')
        self.assertEqual(state['mode'], 'absent')
        self.assertIsNone(state['pwned'])

    def test_a_field_the_device_did_not_print_is_unknown_not_empty(self):
        state = devicestate.read('MODE: Recovery\n')
        values = {row['label']: row.get('value') for row in devicestate.rows(state)}
        self.assertEqual(values[devicestate.LABELS['serial']], devicestate.LABELS['unknown'])
        self.assertEqual(values[devicestate.LABELS['ecid']], devicestate.LABELS['unknown'])

    def test_a_usb_pid_is_reported_as_read_and_never_used_to_name_the_mode(self):
        state = devicestate.read(RECOVERY, pid='0x1281')
        self.assertEqual(state['pid'], '0x1281')
        self.assertEqual(state['mode'], 'recovery')
        unnamed = devicestate.read('PID: 0x1227\n')
        self.assertEqual(unnamed['mode'], 'absent')

    def test_a_row_is_a_literal_or_a_key_never_a_sentence_built_in_python(self):
        rows = devicestate.rows(devicestate.read(RECOVERY))
        self.assertTrue(all(('value' in row) != ('key' in row) for row in rows))
        pwned = [row for row in rows if row['label'] == devicestate.LABELS['pwned']][0]
        self.assertEqual(pwned['key'], devicestate.LABELS['pwned-no'])
        self.assertNotIn('{marker}', pwned['key'])

    def test_a_read_error_is_reported_as_its_own_state(self):
        state = devicestate.read('', error='irecovery is not there')
        self.assertFalse(state['ok'])
        self.assertEqual(state['state'], 'read-failed')

    def mode_row(self, word):
        state = devicestate.from_reading(word)
        return [row for row in devicestate.rows(state)
                if row['label'] == devicestate.LABELS['mode']][0]

    def test_the_three_words_a_phone_answers_with_are_three_different_labels(self):
        """The card said "Mode: Unknown" over a phone the row beneath it called booted.

        The app reads the bootloader's word and its own name through one function, so every name
        core.MODE_NAMES carries has to come back as itself. These are the three a technician sees.
        """
        booted, recovery, dfu = (self.mode_row(word) for word in ('Booted', 'Recovery', 'DFU'))
        keys = [booted['key'], recovery['key'], dfu['key']]
        self.assertEqual(keys, ['Обычный', 'Recovery', 'DFU'])
        self.assertEqual(len(set(keys)), 3, keys)

    def test_the_apps_own_name_for_a_booted_phone_is_normal_and_not_unknown(self):
        # core.attached_state hands 'booted' back rather than the bootloader's word.
        self.assertEqual(self.mode_row('booted')['key'], 'Обычный')

    def test_a_word_the_reader_cannot_name_keeps_unknown_with_the_word_beside_it(self):
        row = self.mode_row('Something New')
        self.assertEqual(row['key'], 'Неизвестно: {marker}')
        self.assertEqual(row['marker'], 'Something New')

    def test_an_unrecognised_mode_word_is_unknown_rather_than_a_guess(self):
        state = devicestate.read('MODE: Something New\n')
        self.assertEqual(state['mode'], 'unknown')
        self.assertEqual(state['mode_word'], 'Something New')


if __name__ == '__main__':
    unittest.main()
