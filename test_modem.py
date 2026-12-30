# -*- coding: utf-8 -*-
"""A modem crash file: the header and the baseband lines, and never a verdict on the baseband."""
import tempfile
import unittest
from pathlib import Path

import i18n
from logintel import claim as C
from logintel import modem, render

HERE = Path(__file__).resolve().parent
REAL = HERE / 'tests' / 'panic-full-ios11.ips'

SAMPLE = ('{"bug_type":"298","timestamp":"2026-12-20 10:00:00.00 +0200",'
          '"os_version":"iPhone OS 18.3","incident_id":"M1"}\n'
          'baseband: BasebandVersion = 4.06.02\n'
          'baseband: BasebandStatus = Ready\n'
          'modem: no answer from the modem port\n')


def write(text, folder):
    path = Path(folder) / 'baseband-crash.ips'
    path.write_text(text, encoding='utf-8')
    return path


class TheShape(unittest.TestCase):
    def setUp(self):
        i18n.set_language('ru')
        self.folder = tempfile.TemporaryDirectory()
        self.path = write(SAMPLE, self.folder.name)
        self.claims, self.summary = modem.claims(self.path)

    def tearDown(self):
        self.folder.cleanup()

    def test_the_header_is_read_for_the_four_keys_and_no_more(self):
        card = modem.read(self.path)
        self.assertEqual(card['state'], 'ok')
        self.assertEqual(card['carried'],
                         ['bug_type', 'timestamp', 'os_version', 'incident_id'])

    def test_every_baseband_line_is_a_reading_with_its_line_number(self):
        readings = [item for item in self.claims if item.kind == C.READING and item.where.isdigit()]
        self.assertEqual([item.where for item in readings], ['2', '3', '4'])
        self.assertIn('BasebandVersion', readings[0].quote)

    def test_nothing_is_said_about_the_baseband_being_at_fault(self):
        for item in self.claims:
            if item.kind == C.HYPOTHESIS:
                self.assertNotIn('failing', item.verification)
                self.assertTrue(item.kills)

    def test_no_link_where_the_table_has_no_row(self):
        self.assertEqual([item for item in self.claims if item.kind == C.LINK], [])
        self.assertEqual(self.summary['linked'], 0)

    def test_the_counts_say_what_the_file_carried(self):
        values = {dict(item.values)['what']: dict(item.values)['value']
                  for item in self.claims if item.kind == C.READING and not item.where.isdigit()}
        self.assertEqual(values[modem.WHAT_LINES], '3')
        self.assertEqual(values[modem.WHAT_HEADER], '4')


class OnlyCheckpoints(unittest.TestCase):
    """His rule for this module: the baseband lines link to checkpoints already in the table."""

    def test_a_checkpoint_named_in_a_baseband_line_becomes_a_link(self):
        text = ('{"bug_type":"298","timestamp":"2026-12-20 10:00:00.00 +0200",'
                '"os_version":"iPhone OS 18.3","incident_id":"M2"}\n'
                'baseband: Checkpoint FAILURE id: 0x1503 result=-1: update_rose_postseal\n')
        with tempfile.TemporaryDirectory() as folder:
            claims, summary = modem.claims(write(text, folder), board='iPhone13,2')
        rules = [item.rule for item in claims if item.kind == C.LINK]
        self.assertTrue(rules, 'the checkpoint row should have linked')
        self.assertTrue(all(rule.startswith('CP-') for rule in rules), rules)

    def test_an_error_code_alone_does_not_become_a_link(self):
        text = ('{"bug_type":"298","timestamp":"2026-12-20 10:00:00.00 +0200",'
                '"os_version":"iPhone OS 18.3","incident_id":"M3"}\n'
                'baseband: device did not accept BasebandData result=-1\n')
        with tempfile.TemporaryDirectory() as folder:
            claims, summary = modem.claims(write(text, folder))
        self.assertEqual([item for item in claims if item.kind == C.LINK], [])


class WhatItRefuses(unittest.TestCase):
    def test_a_file_whose_first_line_is_not_json_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            card = modem.read(write('Incident Identifier: 1\npanic\n', folder))
        self.assertEqual(card['state'], 'not-that-kind-of-report')

    def test_a_missing_file_says_so(self):
        self.assertEqual(modem.read(HERE / 'tests' / 'nope.ips')['state'], 'unreadable')

    def test_the_real_panic_sample_carries_no_baseband_line_and_says_so(self):
        card = modem.read(REAL)
        self.assertEqual(card['state'], 'ok')
        self.assertEqual(card['lines'], [])
        claims, summary = modem.claims(REAL)
        self.assertEqual(summary['lines'], 0)
        self.assertEqual([item for item in claims if item.kind == C.HYPOTHESIS], [])


class TheWords(unittest.TestCase):
    def test_the_card_renders_in_every_language(self):
        with tempfile.TemporaryDirectory() as folder:
            claims, _summary = modem.claims(write(SAMPLE, folder))
        for code in ('ru', 'en', 'ar', 'zh', 'es', 'pt', 'vi'):
            for row in render.rows(claims, code):
                self.assertNotIn('{', row['text'], (code, row['text']))
                self.assertTrue(row['text'].strip(), code)


if __name__ == '__main__':
    unittest.main()
