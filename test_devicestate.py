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


class TheEcidCrossCheck(unittest.TestCase):
    """Both ECIDs on one card, each named for the read that printed it.

    The same phone printed 0x000C51441A40001E in Normal mode and 0x000E51441A40001E in Recovery.
    Which of them is the chip's own is a question this card does not answer; it shows both and
    where each came from, so the answer is visible instead of being guessed at.
    """

    def rows(self, **state):
        base = {'ok': True, 'state': 'present', 'mode': 'recovery', 'mode_word': 'Recovery',
                'serial': 'C39Q1234N72J', 'cpid': '0x8010', 'bdid': '0x0C',
                'ecid': '0x000E51441A40001E', 'product': 'iPhone9,3', 'pwned': False,
                'pwned_marker': ''}
        base.update(state)
        return {row['label']: row for row in devicestate.rows(base)}

    def test_both_values_and_both_sources_are_on_the_card(self):
        found = self.rows(booted_ecid='3467052660555806', booted_ecid_source='ideviceinfo',
                          ecid_source='irecovery')
        row = found['Сверка ECID']
        # Both numbers in the one form the whole app prints, each with the read that gave it.
        self.assertIn('0x000C51441A40001E', row['value'])
        self.assertIn('ideviceinfo', row['value'])
        self.assertIn('0x000E51441A40001E', row['value'])
        self.assertIn('irecovery', row['value'])
        # The readings themselves are kept in decimal, for the tooltip that carries them.
        self.assertEqual(row['ecid_raw'], ['3467052660555806', '0x000E51441A40001E'])

    def test_with_no_normal_mode_read_there_is_nothing_to_cross(self):
        self.assertNotIn('Сверка ECID', self.rows())

    def test_the_card_still_carries_the_ecid_row_itself(self):
        found = self.rows(booted_ecid='3467052660555806', booted_ecid_source='ideviceinfo',
                          ecid_source='irecovery')
        self.assertEqual(found['ECID']['value'], '0x000E51441A40001E')
        self.assertEqual(found['ECID']['ecid_raw'], ['0x000E51441A40001E'])
