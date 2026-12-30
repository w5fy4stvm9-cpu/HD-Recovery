# -*- coding: utf-8 -*-
"""A JetsamEvent read in the three kinds: readings, a link only where the table has a row, and a
hypothesis only when the report shows a memory shortage."""
import json
import tempfile
import unittest
from pathlib import Path

from logintel import claim as C
from logintel import jetsam, links as L, render

HERE = Path(__file__).resolve().parent
SAMPLE = HERE / 'tests' / 'jetsam-ios12.3.ips'
PANIC = HERE / 'tests' / 'panic-full-ios11.ips'


def write(text, folder):
    path = Path(folder) / 'JetsamEvent-test.ips'
    path.write_text(text, encoding='utf-8')
    return path


def a_report(processes, pages=None, product='iPhone18,1', page_size=16384):
    head = json.dumps({'bug_type': '298', 'timestamp': '2026-12-30 10:00:00.00 +0200',
                       'os_version': 'iPhone OS 27.0 (24A5355q)', 'incident_id': 'X'})
    body = json.dumps({'product': product,
                       'memoryStatus': {'pageSize': page_size,
                                        'memoryPages': pages or {'free': 100, 'wired': 200}},
                       'largestProcess': 'backboardd',
                       'processes': processes})
    return head + '\n' + body


# tests/jetsam-ios12.3.ips is a real JetsamEvent report off a device: iOS 12.3 (16F156), iPod7,1,
# 149 processes. Source: https://gist.github.com/jun66j5/aa61e539139fcf2e65b9dcb25601aa0b (raw:
# https://gist.githubusercontent.com/jun66j5/aa61e539139fcf2e65b9dcb25601aa0b/raw). It is committed
# redacted: the incident id is replaced by TEST-INCIDENT-0000 and crashReporterKey by forty zeros.
# Nothing else changed - every field, every value and the exact structure are the report's own,
# because the structure is what these tests are for, and no test depends on either real value.
class TheRealReport(unittest.TestCase):
    """tests/jetsam-ios12.3.ips is a real report off a device: iOS 12.3, iPod7,1, 149 processes."""

    def setUp(self):
        self.claims, self.card = jetsam.claims(SAMPLE)

    def test_it_reads_the_header_and_the_body_separately(self):
        self.assertEqual(self.card['state'], 'ok')
        self.assertEqual(self.card['header']['os_version'], 'iPhone OS 12.3 (16F156)')
        self.assertEqual(self.card['body']['product'], 'iPod7,1')

    def test_every_count_is_a_reading_that_says_where_it_came_from(self):
        readings = [item for item in self.claims if item.kind == C.READING]
        self.assertEqual(len(readings), 5)
        for item in readings:
            self.assertTrue(item.where.startswith('body.'), item.where)
        values = {dict(item.values)['what']: dict(item.values)['value'] for item in readings}
        self.assertEqual(values[jetsam.WHAT_PROCESSES], '149')
        self.assertEqual(values[jetsam.WHAT_KILLED], '1')
        self.assertEqual(values[jetsam.WHAT_PAGE], '4096')
        self.assertEqual(values[jetsam.WHAT_FREE], '8127')

    def test_only_the_process_with_a_reason_is_killed(self):
        self.assertEqual([row['name'] for row in self.card['killed']], ['honyararamagic'])
        self.assertEqual(self.card['killed'][0]['reason'], 'per-process-limit')
        self.assertEqual(self.card['killed'][0]['mb'], 650.0)

    def test_no_link_is_invented_for_a_reason_the_table_does_not_carry(self):
        """A reason code is not a part. Until the table carries a row for it, the card makes no
        link line, and this test says so out loud rather than letting a guess in later."""
        self.assertNotIn('per-process-limit', {row['rule_id'] for row in L.table().rows})
        self.assertEqual([item for item in self.claims if item.kind == C.LINK], [])

    def test_a_per_process_limit_kill_carries_no_memory_pressure_hypothesis(self):
        self.assertEqual([item for item in self.claims if item.kind == C.HYPOTHESIS], [])

    def test_the_card_renders_in_every_language_without_a_hole(self):
        for code in ('ru', 'en', 'ar', 'zh', 'es', 'pt', 'vi'):
            for row in render.rows(self.claims, code):
                self.assertNotIn('{', row['text'], (code, row['text']))
                self.assertTrue(row['text'].strip(), code)


class TheEntryFilter(unittest.TestCase):
    def test_a_first_line_that_is_not_json_is_refused_with_that_sentence(self):
        with tempfile.TemporaryDirectory() as folder:
            card = jetsam.parse(write('Incident Identifier: 1\npanic', folder))
        self.assertEqual(card['state'], 'not-that-kind-of-report')

    def test_another_report_type_is_refused_and_named(self):
        card = jetsam.parse(PANIC)
        self.assertEqual(card['state'], 'not-that-kind-of-report')
        self.assertEqual(card['bug_type'], '210')

    def test_the_cpu_resource_limit_report_is_named_as_its_own_type(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write('{"bug_type":"288","timestamp":"x"}\n{}', folder)
            card = jetsam.parse(path)
        self.assertEqual(card['state'], 'cpu-resource-limit')
        self.assertEqual(card['bug_type'], '288')

    def test_a_body_that_is_not_json_is_refused_not_guessed(self):
        with tempfile.TemporaryDirectory() as folder:
            card = jetsam.parse(write('{"bug_type":"298"}\nnot json', folder))
        self.assertEqual(card['state'], 'unreadable-body')


class TheHypothesis(unittest.TestCase):
    def test_a_memory_shortage_kill_carries_one_with_confirm_and_kill(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write(a_report([{'name': 'x', 'pid': 1, 'reason': 'vm-pageshortage',
                                    'rpages': 100, 'lifetimeMax': 200}]), folder)
            claims, card = jetsam.claims(path)
        made = [item for item in claims if item.kind == C.HYPOTHESIS]
        self.assertEqual(len(made), 1)
        self.assertEqual(made[0].verification, jetsam.CONFIRMS)
        self.assertEqual(made[0].kills, jetsam.KILLS)
        self.assertTrue(made[0].rests_on)

    def test_a_large_process_kill_alone_carries_none(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write(a_report([{'name': 'x', 'reason': 'per-process-limit'}]), folder)
            claims, _card = jetsam.claims(path)
        self.assertEqual([item for item in claims if item.kind == C.HYPOTHESIS], [])


class TheNumbers(unittest.TestCase):
    def test_pages_become_megabytes_by_the_files_own_page_size(self):
        self.assertEqual(jetsam.megabytes(166400, 4096), 650.0)
        self.assertEqual(jetsam.megabytes(1024, 1024), 1.0)
        self.assertIsNone(jetsam.megabytes(100, None))
        self.assertIsNone(jetsam.megabytes(100, 0))


if __name__ == '__main__':
    unittest.main()
