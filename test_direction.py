# -*- coding: utf-8 -*-
"""The direction of a phone's crashes: the whole folder, this phone only, one per incident."""
import json
import os
from datetime import datetime
import shutil
import tempfile
import unittest
from pathlib import Path

from logintel import claim as C
from logintel import direction, render

HERE = Path(__file__).resolve().parent
# the same real report, committed redacted; its source and what was replaced are in test_jetsam.py
JETSAM = HERE / 'tests' / 'jetsam-ios12.3.ips'
PANIC = HERE / 'tests' / 'panic-full-ios11.ips'


def jetsam_like(reason, incident, product='iPhone18,1', when='2026-12-20 10:00:00.00 +0200'):
    head = json.dumps({'bug_type': '298', 'timestamp': when, 'os_version': 'iPhone OS 27.0',
                       'incident_id': incident})
    body = json.dumps({'product': product, 'memoryStatus': {'pageSize': 16384},
                       'largestProcess': 'x',
                       'processes': [{'name': 'y', 'pid': 2, 'reason': reason}]})
    return head + '\n' + body


class AFolder(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def put(self, name, text, mtime=None):
        path = self.root / name
        path.write_text(text, encoding='utf-8')
        if mtime is not None:
            os.utime(path, (mtime, mtime))
        return path

    def card(self, **kwargs):
        return direction.claims(self.root, **kwargs)


class TheSameIncidentCountsOnce(AFolder):
    def test_a_report_pulled_twice_is_one_incident(self):
        shutil.copy(JETSAM, self.root / 'JetsamEvent-a.ips')
        shutil.copy(JETSAM, self.root / 'JetsamEvent-b.ips')
        claims, summary = self.card()
        self.assertEqual(len(summary['reports']), 1)
        values = {dict(item.values)['what']: dict(item.values)['value']
                  for item in claims if item.kind == C.READING}
        self.assertEqual(values[direction.WHAT_IN_FOLDER], '1')
        self.assertNotIn(direction.WHAT_REPORTS, values)


class ThisPhoneOnly(AFolder):
    def test_a_report_from_another_phone_is_set_aside_not_counted(self):
        shutil.copy(JETSAM, self.root / 'JetsamEvent-ipod.ips')          # iPod7,1
        self.put('JetsamEvent-other.ips', jetsam_like('vm-pageshortage', 'X1', product='iPhone18,1'))
        claims, summary = self.card(product='iPod7,1')
        self.assertEqual([report['product'] for report in summary['reports']], ['iPod7,1'])
        self.assertEqual(summary['set_aside'], 1)
        said = [row['text'] for row in render.rows(claims, 'en')]
        self.assertTrue(any('set aside' in text for text in said), said)


class BothDates(AFolder):
    def test_the_event_date_comes_from_inside_the_file_and_the_pull_date_from_the_file(self):
        path = self.put('JetsamEvent-old.ips', jetsam_like('vm-pageshortage', 'X2',
                                                           when='2026-12-01 09:30:00.00 +0200'),
                        mtime=datetime(2026, 12, 31, 0, 0).timestamp())
        reports, _set_aside = direction.scan(self.root)
        self.assertEqual(reports[0]['event_at'], '2026-12-01 09:30')
        self.assertEqual(reports[0]['pulled_at'], '2026-12-31 00:00')


class NoPhoneNoAttribution(AFolder):
    def test_without_a_connected_phone_the_count_is_the_folders_and_not_a_phones(self):
        """A report belongs to the phone that wrote it. With nothing connected the card cannot
        say whose reports these are, so it counts the folder and says so, and it sets nothing
        aside, because nothing was compared."""
        shutil.copy(JETSAM, self.root / 'JetsamEvent-a.ips')
        shutil.copy(PANIC, self.root / 'panic-full-b.ips')
        claims, summary = self.card()
        values = {dict(item.values)['what']: dict(item.values)['value']
                  for item in claims if item.kind == C.READING}
        self.assertEqual(values[direction.WHAT_IN_FOLDER], '2')
        self.assertNotIn(direction.WHAT_REPORTS, values)
        self.assertNotIn(direction.WHAT_SET_ASIDE, values)
        self.assertEqual(summary['set_aside'], 0)

    def test_with_a_phone_the_other_devices_reports_are_set_aside(self):
        shutil.copy(JETSAM, self.root / 'JetsamEvent-ipod.ips')          # iPod7,1
        shutil.copy(PANIC, self.root / 'panic-full-iphone.ips')          # iPhone9,2
        claims, summary = self.card(product='iPod7,1')
        values = {dict(item.values)['what']: dict(item.values)['value']
                  for item in claims if item.kind == C.READING}
        self.assertEqual(values[direction.WHAT_REPORTS], '1')
        self.assertEqual(values[direction.WHAT_SET_ASIDE], '1')
        self.assertEqual(summary['set_aside'], 1)


class TheFamilies(AFolder):
    def test_each_report_is_named_by_its_own_family(self):
        shutil.copy(JETSAM, self.root / 'JetsamEvent-a.ips')
        shutil.copy(PANIC, self.root / 'panic-full-b.ips')
        self.put('CPUResourceLimit-c.ips', '{"bug_type":"288","timestamp":"2026-12-20 10:00:00.00 +0200"}\n{}')
        self.put('App-d.ips', '{"bug_type":"109","timestamp":"2026-12-20 10:00:00.00 +0200"}\n{}')
        reports, _ = direction.scan(self.root)
        self.assertEqual(sorted(report['family'] for report in reports),
                         ['app', 'cpu', 'jetsam', 'panic'])

    def test_the_counts_are_readings_with_the_span_of_dates(self):
        shutil.copy(JETSAM, self.root / 'JetsamEvent-a.ips')
        shutil.copy(PANIC, self.root / 'panic-full-b.ips')
        claims, summary = self.card()
        self.assertEqual(summary['counts']['panic'], 1)
        self.assertEqual(summary['counts']['jetsam'], 1)
        values = {dict(item.values)['what']: dict(item.values)['value']
                  for item in claims if item.kind == C.READING}
        self.assertEqual(values[direction.WHAT_IN_FOLDER], '2')
        self.assertEqual(values[direction.WHAT_PANICS], '1')
        self.assertEqual(values[direction.WHAT_JETSAM], '1')
        self.assertIn('→', values[direction.WHAT_PERIOD])

    def test_nothing_in_the_folder_says_nothing_rather_than_zero_of_everything(self):
        claims, summary = self.card()
        self.assertEqual(summary['reports'], [])
        self.assertEqual([item.kind for item in claims], [C.READING])
        self.assertEqual(dict(claims[0].values)['value'], '0')


class TheHypothesis(AFolder):
    def test_a_memory_shortage_across_reports_carries_one_with_confirm_and_kill(self):
        self.put('JetsamEvent-a.ips', jetsam_like('vm-pageshortage', 'X3'))
        claims, _summary = self.card()
        made = [item for item in claims if item.kind == C.HYPOTHESIS]
        self.assertEqual(len(made), 1)
        self.assertEqual(made[0].verification, direction.CONFIRMS)
        self.assertEqual(made[0].kills, direction.KILLS)

    def test_a_per_process_limit_report_carries_none(self):
        shutil.copy(JETSAM, self.root / 'JetsamEvent-a.ips')
        claims, _summary = self.card()
        self.assertEqual([item for item in claims if item.kind == C.HYPOTHESIS], [])

    def test_no_link_is_made_for_a_reason_the_table_does_not_carry(self):
        self.put('JetsamEvent-a.ips', jetsam_like('vm-pageshortage', 'X4'))
        claims, _summary = self.card()
        self.assertEqual([item for item in claims if item.kind == C.LINK], [])


class TheWords(unittest.TestCase):
    def test_every_family_names_the_question_it_answers(self):
        for name in ('panic', 'jetsam', 'cpu', 'app', 'other'):
            self.assertTrue(direction.FAMILY_QUESTION[name].startswith('вопрос семейства'))

    def test_the_card_renders_in_every_language(self):
        with tempfile.TemporaryDirectory() as folder:
            shutil.copy(JETSAM, Path(folder) / 'JetsamEvent-a.ips')
            claims, _summary = direction.claims(folder)
        for code in ('ru', 'en', 'ar', 'zh', 'es', 'pt', 'vi'):
            for row in render.rows(claims, code):
                self.assertNotIn('{', row['text'], (code, row['text']))


if __name__ == '__main__':
    unittest.main()
