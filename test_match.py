# -*- coding: utf-8 -*-
"""The offline fault matcher: patterns from the table, ranked by what matched, tied to cases."""
import tempfile
import unittest

import i18n
from logintel import claim as C
from logintel import links as L, match, render, workshop


class ABuilder(unittest.TestCase):
    def setUp(self):
        i18n.set_language('ru')
        self.table = L.table()
        self.patterns = match.build(self.table)

    def test_every_condition_is_a_row_of_the_table(self):
        ids = {row['rule_id'] for row in self.table.rows}
        for pattern in self.patterns:
            for condition in pattern['conditions']:
                self.assertIn(condition['rule'], ids)

    def test_a_pattern_groups_the_rows_that_name_one_target(self):
        for pattern in self.patterns:
            self.assertTrue(pattern['conditions'])
            for condition in pattern['conditions']:
                self.assertEqual(condition['target'], pattern['target'])

    def test_no_condition_is_written_by_hand(self):
        """A condition is the row's own match_pattern text, not a string typed here."""
        for pattern in self.patterns:
            for condition in pattern['conditions']:
                row = self.table.get(condition['rule'])
                self.assertEqual(condition['subject'], row['match_pattern']['text'])


class TheRanking(ABuilder):
    def test_a_pattern_says_how_many_conditions_matched_and_which_are_missing(self):
        matched = match.match(self.patterns, ['0x600000', '0x1503', '-1'])
        self.assertTrue(matched)
        for entry in matched:
            self.assertEqual(entry['matched'], len(entry['read']))
            self.assertEqual(entry['total'], len(entry['read']) + len(entry['missing']))
            self.assertEqual(entry['matched'] + len(entry['missing']), entry['total'])

    def test_it_is_ranked_by_conditions_matched_and_no_percentage_is_computed(self):
        matched = match.match(self.patterns, ['0x600000', '0x1503', '-1'])
        counts = [entry['matched'] for entry in matched]
        self.assertEqual(counts, sorted(counts, reverse=True))
        for entry in matched:
            self.assertNotIn('percent', entry)
            self.assertNotIn('score', entry)

    def test_a_signal_that_touches_nothing_brings_no_pattern(self):
        self.assertEqual(match.match(self.patterns, ['0xnothing']), [])


class TheCases(ABuilder):
    def test_a_pattern_with_no_recorded_case_says_zero(self):
        matched = match.with_cases(match.match(self.patterns, ['0x600000']), None)
        self.assertTrue(matched)
        for entry in matched:
            self.assertEqual(entry['cases'], 0)
            self.assertEqual(entry['cases_closed'], 0)

    def test_a_recorded_case_is_counted_and_its_outcome_shown(self):
        with tempfile.TemporaryDirectory() as folder:
            store = workshop.load(folder)
            workshop.open_case(store, '0x600000', serial='S1', product='iPhone18,1',
                               board='iPhone18,1', incident='I1')
            case_id = list(store['cases'].values())[0]['id']
            workshop.record_outcome(store, case_id, 'changed the tail flex')
            matched = match.with_cases(match.match(self.patterns, ['0x600000']), store)
        touched = [entry for entry in matched if entry['cases']]
        self.assertTrue(touched)
        entry = touched[0]
        self.assertEqual(entry['cases'], 1)
        self.assertEqual(entry['cases_closed'], 1)
        self.assertEqual(entry['outcomes'], ['changed the tail flex'])


class TheClaims(ABuilder):
    def test_the_counts_come_first_and_are_readings(self):
        matched = match.with_cases(match.match(self.patterns, ['0x600000']), None)
        made = match.claims(matched)
        self.assertEqual([item.kind for item in made[:3]], [C.READING, C.READING, C.READING])
        self.assertEqual(dict(made[0].values)['what'], match.WHAT_PATTERNS)

    def test_one_hypothesis_at_most_and_only_when_a_path_is_complete(self):
        matched = match.with_cases(match.match(self.patterns, ['0x600000']), None)
        made = match.claims(matched)
        made_hypotheses = [item for item in made if item.kind == C.HYPOTHESIS]
        self.assertLessEqual(len(made_hypotheses), 1)
        if any(not entry['missing'] for entry in matched):
            self.assertEqual(len(made_hypotheses), 1)
        else:
            self.assertEqual(made_hypotheses, [])

    def test_the_same_part_spelled_two_ways_is_one_path(self):
        targets = [pattern['target'] for pattern in self.patterns]
        folded = [' '.join(target.split()).casefold() for target in targets]
        self.assertEqual(len(folded), len(set(folded)))

    def test_a_hypothesis_carries_what_confirms_and_what_kills(self):
        with tempfile.TemporaryDirectory() as folder:
            store = workshop.load(folder)
            matched = match.with_cases(match.match(self.patterns, ['0x600000']), store)
        made = match.claims(matched, store)
        for item in made:
            if item.kind == C.HYPOTHESIS:
                self.assertEqual(item.verification, match.CONFIRMS)
                self.assertEqual(item.kills, match.KILLS)

    def test_every_sentence_renders_in_every_language(self):
        with tempfile.TemporaryDirectory() as folder:
            store = workshop.load(folder)
            workshop.open_case(store, '0x600000', serial='S1', incident='I1')
            case_id = list(store['cases'].values())[0]['id']
            workshop.record_outcome(store, case_id, 'changed the tail flex')
            matched = match.with_cases(match.match(self.patterns, ['0x600000']), store)
        made = match.claims(matched, store)
        for code in ('ru', 'en', 'ar', 'zh', 'es', 'pt', 'vi'):
            for row in render.rows(made, code):
                self.assertNotIn('{', row['text'], (code, row['text']))


if __name__ == '__main__':
    unittest.main()
