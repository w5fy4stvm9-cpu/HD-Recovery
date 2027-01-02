# -*- coding: utf-8 -*-
"""A panic followed from its lines to the parts the link table names."""
import unittest
from pathlib import Path

import i18n
from logintel import claim as C
from logintel import panicpath, render

HERE = Path(__file__).resolve().parent
REAL = HERE / 'tests' / 'panic-full-ios11.ips'

# A panic text in the shape iOS writes, carrying a code from his own reference. The text is a
# fixture; the code and the row it links to are real.
FIXTURE = ('panic(cpu 0 caller 0xfffffff0): iBoot panic 0x600000\n'
           'Debugger message: panic\n')


class TheRealPanic(unittest.TestCase):
    """The repo's real panic sample: a WDT timeout, and nothing in the table names it."""

    def setUp(self):
        self.text = REAL.read_text(encoding='utf-8')
        self.claims, self.summary = panicpath.claims(self.text)

    def test_the_message_line_is_a_reading_with_its_line_number(self):
        readings = [item for item in self.claims if item.kind == C.READING]
        self.assertTrue(readings)
        self.assertTrue(readings[0].where.isdigit())
        self.assertTrue(readings[0].quote)

    def test_the_codes_it_carries_are_counted_and_none_of_them_links(self):
        self.assertGreater(self.summary['codes'], 0)
        self.assertEqual(self.summary['linked'], 0)
        self.assertEqual(len(self.summary['unlinked']), self.summary['codes'])

    def test_no_link_and_no_hypothesis_without_a_row(self):
        self.assertEqual([item for item in self.claims if item.kind == C.LINK], [])
        self.assertEqual([item for item in self.claims if item.kind == C.HYPOTHESIS], [])


class TheFixture(unittest.TestCase):
    def setUp(self):
        i18n.set_language('ru')
        self.claims, self.summary = panicpath.claims(FIXTURE, board='iPhone18,1')

    def test_a_code_the_table_names_becomes_one_link(self):
        links = [item for item in self.claims if item.kind == C.LINK]
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0].rule.startswith('PANIC-0x600000'), True)
        self.assertTrue(links[0].source_label)

    def test_two_sources_naming_the_same_part_are_shown_once(self):
        """The panic reference and the sensor table both name 0x600000 -> Tail Flex Cable, and
        one of them writes the part in another case. The card shows the mapping once and counts
        the repeats instead of printing the same line four times."""
        self.assertEqual(self.summary['linked'], 1)
        self.assertGreaterEqual(self.summary.get('repeated', 0), 1)

    def test_a_code_with_no_row_is_counted_as_unlinked(self):
        self.assertIn('0xfffffff0', self.summary['unlinked'])

    def test_a_row_whose_model_range_is_unknown_is_not_used_for_this_board(self):
        self.assertGreater(self.summary['unresolved'], 0)

    def test_the_hypothesis_carries_what_confirms_and_what_kills(self):
        made = [item for item in self.claims if item.kind == C.HYPOTHESIS]
        self.assertTrue(made)
        # The statement about the linked part, and one more for each wordless row that matched
        # this code and whose source gave a step. A wordless row never becomes a link; it can
        # only stand as a hypothesis, and each one carries its own confirm and kill.
        stated = [item for item in made if item.verification == panicpath.CONFIRMS]
        self.assertEqual(len(stated), 1)
        self.assertEqual(stated[0].kills, panicpath.KILLS)
        for item in made:
            self.assertTrue(item.verification)
            self.assertTrue(item.kills)
        self.assertEqual(len(made), 1 + len(self.summary['hypotheses']))

    def test_every_sentence_renders_in_every_language_without_a_hole(self):
        for code in ('ru', 'en', 'ar', 'zh', 'es', 'pt', 'vi'):
            for row in render.rows(self.claims, code):
                self.assertNotIn('{', row['text'], (code, row['text']))
                self.assertNotIn('..', row['text'], (code, row['text']))


class TheCodes(unittest.TestCase):
    def test_codes_are_found_once_each_with_their_line(self):
        found = panicpath.codes('a 0x10 b\nc 0x10 d\n0x20')
        self.assertEqual(found, [('0x10', 1), ('0x20', 3)])


if __name__ == '__main__':
    unittest.main()
