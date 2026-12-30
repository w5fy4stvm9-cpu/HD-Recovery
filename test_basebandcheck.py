# -*- coding: utf-8 -*-
"""The baseband check before a restore: what it says, and what it refuses to say."""
import re
import unittest
from pathlib import Path

import basebandcheck as B


def a_record(published=(), sim=(), keys_answered=True):
    return {'fields': [
        {'key': 'baseband', 'state': 'read' if keys_answered else 'not-reported',
         'extra': {'published': list(published)}},
        {'key': 'sim_state', 'state': 'read' if sim else 'not-reported',
         'extra': {'published': list(sim)}},
    ], 'nodes': {}}


class TheReadings(unittest.TestCase):
    def test_every_key_gets_a_line_with_its_own_name(self):
        rows = B.readings(a_record(['baseband_version=4.06.02', 'baseband_status=Ready']))
        keys = [row['key'] for row in rows]
        self.assertEqual(keys, [key for key, _field in B.KEYS])
        got = {row['key']: row for row in rows}
        self.assertEqual(got['BasebandVersion']['value'], '4.06.02')
        self.assertEqual(got['BasebandVersion']['source'], 'lockdown/BasebandVersion')

    def test_a_key_that_did_not_answer_is_not_a_fault(self):
        """The rule radiosrecord keeps, carried here: an absent key is this iOS not printing
        it, never a missing part. The line says the key did not answer and names it."""
        rows = B.readings(a_record(['baseband_version=4.06.02']))
        quiet = {row['key']: row for row in rows}['BasebandStatus']
        self.assertEqual(quiet['state'], 'did-not-answer')
        self.assertEqual(quiet['value'], '')
        for row in rows:
            self.assertIn(row['state'], ('read', 'did-not-answer'))
            self.assertNotIn('fault', row['state'])
            self.assertNotIn('missing', row['state'])

    def test_the_sim_keys_are_read_too(self):
        rows = {row['key']: row for row in
                B.readings(a_record(['baseband_version=4.06.02'],
                                    ['sim_status=kCTSIMSupportSIMStatusReady']))}
        self.assertEqual(rows['SIMStatus']['state'], 'read')

    def test_no_phone_means_no_lines_and_no_verdict(self):
        self.assertEqual(B.readings(None), [])
        self.assertEqual(B.readings({'fields': []}), [])
        # A card with no phone still shows no fault: the readings are simply absent, and the
        # page says so in its own line rather than drawing an empty verdict.
        self.assertEqual(B.card(None, mode='normal')['readings'], [])


class TheMode(unittest.TestCase):
    def test_in_recovery_the_keys_are_not_available_and_that_is_what_it_says(self):
        card = B.card(None, mode='recovery',
                      previous=[{'key': 'BasebandVersion', 'value': '4.06.02',
                                 'state': 'read', 'source': 'lockdown/BasebandVersion'}],
                      taken_at='10:12')
        self.assertEqual(card['readings'], [])
        self.assertEqual(card['mode_note'], 'keys-not-available-in-this-mode')
        self.assertEqual(card['last']['taken_at'], '10:12')
        self.assertEqual(card['last']['readings'][0]['value'], '4.06.02')

    def test_in_dfu_the_same(self):
        self.assertEqual(B.card(None, mode='dfu')['mode_note'],
                         'keys-not-available-in-this-mode')

    def test_in_normal_mode_the_keys_are_read_and_no_note_is_shown(self):
        card = B.card(a_record(['baseband_version=4.06.02']), mode='normal')
        self.assertEqual(card['mode_note'], '')
        self.assertTrue(card['readings'])
        self.assertIsNone(card['last'])

    def test_a_reading_from_earlier_is_never_shown_without_its_time(self):
        card = B.card(None, mode='recovery', previous=[{'key': 'X', 'value': '1'}])
        self.assertEqual(card['last']['taken_at'], '')


class TheRanges(unittest.TestCase):
    def test_before_a_restore_there_is_no_alert_and_no_range(self):
        card = B.card(a_record(['baseband_version=4.06.02']), mode='normal')
        self.assertEqual(card['ranges'], [])
        self.assertIsNone(card['alert'])

    def test_a_stop_on_minus_one_shows_both_codes_and_every_range(self):
        """His rule: 4013 and -1 together, every possibility side by side, none chosen."""
        card = B.card(a_record(['baseband_version=4.06.02']), mode='normal', stopped='-1')
        self.assertEqual([entry['code'] for entry in card['ranges']], ['-1', '4013'])
        self.assertEqual(card['alert']['code'], '-1')
        three = next(entry for entry in card['ranges'] if entry['code'] == '4013')
        self.assertEqual(len(three['domains']), 3)
        names = [domain['name'] for domain in three['domains']]
        self.assertEqual(len(names), 3)
        for domain in three['domains']:
            self.assertTrue(domain['name'])
            self.assertTrue(domain['do_not'], domain['name'])

    def test_a_stop_on_4013_shows_the_same_two(self):
        card = B.card(None, mode='normal', stopped='4013')
        self.assertEqual([entry['code'] for entry in card['ranges']], ['-1', '4013'])
        self.assertEqual(card['alert']['code'], '4013')

    def test_another_code_brings_no_range_and_no_alert(self):
        card = B.card(None, mode='normal', stopped='4014')
        self.assertEqual(card['ranges'], [])
        self.assertIsNone(card['alert'])

    def test_every_range_carries_its_own_confidence_and_its_do_not(self):
        for entry in B.ranges():
            self.assertTrue(entry['domains'])
            for domain in entry['domains']:
                self.assertTrue(domain['name'])
                self.assertIn('do_not', domain)


class ItDoesNotTouchTheRestore(unittest.TestCase):
    def test_the_module_cannot_start_stop_or_signal_anything(self):
        """The page reads; the technician acts. Nothing in this file runs a command."""
        source = Path(B.__file__).read_text(encoding='utf-8')
        code = '\n'.join(line for line in source.splitlines()
                         if not line.strip().startswith('#'))
        for forbidden in ('subprocess', 'os.system', 'popen', 'kill', 'terminate',
                          'commands.', 'core.command'):
            self.assertIsNone(re.search(forbidden, code), forbidden)


if __name__ == '__main__':
    unittest.main()
