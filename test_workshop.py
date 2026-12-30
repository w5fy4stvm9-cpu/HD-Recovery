# -*- coding: utf-8 -*-
"""The workshop's memory: the codes that linked to nothing, kept as cases a technician closes."""
import tempfile
import unittest
from pathlib import Path

import i18n
from logintel import claim as C
from logintel import render, workshop

UNKNOWN = 'panic(cpu 0 caller 0xfffffff0): iBoot panic 0x777777\nDebugger message: panic\n'
KNOWN = 'panic(cpu 0 caller 0xfffffff0): iBoot panic 0x600000\nDebugger message: panic\n'
BACKTRACE = ('panic(cpu 0 caller 0xfffffff0): iBoot panic 0x777777\n'
             'Debugger message: panic\n'
             'backtrace:\n 0x5c2a59e6 0x000dcc08 0x1205f\n')


class AWorkshop(unittest.TestCase):
    def setUp(self):
        i18n.set_language('ru')
        self.folder = tempfile.TemporaryDirectory()
        self.store = workshop.load(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def open(self, text=UNKNOWN, **kwargs):
        fields = {'serial': 'DNPDD2620F00', 'ecid': '1234', 'product': 'iPhone9,2',
                  'board': 'd201ap', 'incident': 'INC1', 'event_at': '2026-12-20 09:12'}
        fields.update(kwargs)
        return workshop.from_panic(self.store, text, **fields)


class WhatACaseCarries(AWorkshop):
    def test_a_case_carries_the_phone_the_board_the_code_and_the_report(self):
        self.open()
        record = list(self.store['cases'].values())[0]
        self.assertEqual(record['code'], '0x777777')
        self.assertEqual(record['serial'], 'DNPDD2620F00')
        self.assertEqual(record['ecid'], '1234')
        self.assertEqual(record['board'], 'd201ap')
        self.assertEqual(record['product'], 'iPhone9,2')
        self.assertEqual(record['occurrences'][0]['incident'], 'INC1')
        self.assertEqual(record['occurrences'][0]['event_at'], '2026-12-20 09:12')

    def test_a_case_carries_no_cause_and_no_part(self):
        """Nothing is inferred into a case: no target, no cause, no guess at the code."""
        self.open()
        record = list(self.store['cases'].values())[0]
        self.assertNotIn('target', record)
        self.assertNotIn('cause', record)
        self.assertEqual(record['status'], 'open')
        self.assertIsNone(record['outcome'])

    def test_a_code_the_table_names_opens_no_case(self):
        result = self.open(text=KNOWN, board='iPhone18,1')
        self.assertEqual(result['opened'], [])
        self.assertEqual(result['known'], ['0x600000'])
        self.assertEqual(workshop.counts(self.store)['total'], 0)

    def test_the_caller_address_is_not_a_code(self):
        self.open(text='panic(cpu 0 caller 0xfffffff0): iBoot panic 0x777777\n')
        codes = [record['code'] for record in self.store['cases'].values()]
        self.assertEqual(codes, ['0x777777'])

    def test_an_address_in_a_backtrace_never_becomes_a_case(self):
        self.open(text=BACKTRACE)
        codes = [record['code'] for record in self.store['cases'].values()]
        self.assertEqual(codes, ['0x777777'])


class WhenTwoPanicsAreOneCase(AWorkshop):
    def test_the_same_code_on_the_same_phone_adds_an_occurrence(self):
        self.open()
        self.open(incident='INC2', event_at='2026-12-21 10:00')
        self.assertEqual(workshop.counts(self.store)['total'], 1)
        record = list(self.store['cases'].values())[0]
        self.assertEqual(len(record['occurrences']), 2)
        self.assertEqual([item['incident'] for item in record['occurrences']], ['INC1', 'INC2'])

    def test_another_phone_is_another_case(self):
        self.open()
        self.open(serial='OTHER123', ecid='9999')
        self.assertEqual(workshop.counts(self.store)['total'], 2)


class Closing(AWorkshop):
    def test_a_case_without_an_outcome_stays_open_and_says_so(self):
        self.open()
        summary = workshop.counts(self.store)
        self.assertEqual(summary['open'], 1)
        self.assertEqual(summary['without_outcome'], 1)

    def test_only_the_technicians_words_close_it(self):
        self.open()
        case_id = list(self.store['cases'].values())[0]['id']
        with self.assertRaises(ValueError):
            workshop.record_outcome(self.store, case_id, '   ')
        self.assertEqual(workshop.counts(self.store)['open'], 1)

    def test_an_outcome_is_kept_with_its_moment_and_says_what_it_is(self):
        self.open()
        case_id = list(self.store['cases'].values())[0]['id']
        workshop.record_outcome(self.store, case_id, 'changed the screen flex, phone works',
                                when='2026-12-30 11:00')
        record = list(self.store['cases'].values())[0]
        self.assertEqual(record['status'], 'closed')
        self.assertEqual(record['outcome']['text'], 'changed the screen flex, phone works')
        self.assertEqual(record['outcome']['at'], '2026-12-30 11:00')
        claims, summary = workshop.claims(self.store)
        self.assertEqual(summary['closed'], 1)
        said = [item for item in claims if dict(item.values)['what'] == workshop.WHAT_OUTCOME]
        self.assertEqual(len(said), 1)
        self.assertIn('changed the screen flex', dict(said[0].values)['value'])

    def test_nothing_closes_a_case_but_an_outcome(self):
        """A later panic, a later table row or the passage of time must not close a case: only
        the technician does."""
        self.open()
        self.open(incident='INC3')
        self.assertEqual(workshop.counts(self.store)['closed'], 0)


class WhenTheTableLearns(AWorkshop):
    """A row appearing in the table later is news, not an answer: the case stays open."""

    def test_a_new_row_is_noted_and_the_case_stays_open(self):
        # One case for an unknown code, then a table that can name it.
        self.open()
        record = list(self.store['cases'].values())[0]

        class ATable:
            def find(self, domain, text, board=None):
                return {'matched': [{'row': {'rule_id': 'PANIC-0x777777-1',
                                             'mapped_target': {'name': 'Tail Flex Cable'}}}]}

        noted = workshop.note_table(self.store, table=ATable())
        self.assertEqual(noted, [record['id']])
        self.assertEqual(record['table_note']['target'], 'Tail Flex Cable')
        self.assertEqual(record['status'], 'open')
        self.assertEqual(workshop.counts(self.store)['closed'], 0)

    def test_a_case_the_table_still_cannot_name_gets_no_note(self):
        self.open()
        self.assertEqual(workshop.note_table(self.store), [])
        self.assertNotIn('table_note', list(self.store['cases'].values())[0])


class TheStore(AWorkshop):
    def test_the_cases_survive_a_save_and_a_load(self):
        self.open()
        workshop.save(self.store, self.folder.name)
        again = workshop.load(self.folder.name)
        self.assertEqual(workshop.counts(again)['total'], 1)
        self.assertEqual(list(again['cases'].values())[0]['code'], '0x777777')

    def test_a_missing_file_is_an_empty_workshop(self):
        empty = workshop.load(str(Path(self.folder.name) / 'nothing'))
        self.assertEqual(empty['cases'], {})


class TheWords(unittest.TestCase):
    def test_the_cases_render_in_every_language(self):
        with tempfile.TemporaryDirectory() as folder:
            store = workshop.load(folder)
            workshop.from_panic(store, UNKNOWN, serial='S', product='iPhone9,2', incident='I')
            case_id = list(store['cases'].values())[0]['id']
            workshop.record_outcome(store, case_id, 'done')
            claims, _summary = workshop.claims(store)
        for code in ('ru', 'en', 'ar', 'zh', 'es', 'pt', 'vi'):
            for row in render.rows(claims, code):
                self.assertNotIn('{', row['text'], (code, row['text']))
                self.assertTrue(row['text'].strip(), code)


if __name__ == '__main__':
    unittest.main()
