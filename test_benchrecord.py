"""What the bench card says, and what it refuses to say.

The card has one job it can prove by itself: which of the two routes this phone takes, from
the chip it reports. Everything else on it is an answer a technician typed, and these tests
hold that line: a row with no answer never reads as a pass, a status that is not one of the
three is never stored, and the score counts an unanswered row apart from a passed one.
"""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import benchrecord
import i18n


def phone(serial='F17ABCDEFGHI', chip='A14 Bionic'):
    out = {'product': 'iPhone13,2', 'name': 'iPhone'}
    if serial:
        out['serial'] = serial
    if chip:
        out['chip'] = chip
    return out


def row(card, key):
    for item in card['rows']:
        if item['key'] == key:
            return item
    raise AssertionError('no row %r' % key)


class Route(unittest.TestCase):
    def test_the_chip_decides_the_route(self):
        self.assertEqual(benchrecord.route('A9'), 'diags')
        self.assertEqual(benchrecord.route('A13 Bionic'), 'diags')
        self.assertEqual(benchrecord.route('A14 Bionic'), 'apple')
        self.assertEqual(benchrecord.route('A18 Pro'), 'apple')

    def test_a_chip_that_was_not_read_chooses_nothing(self):
        for chip in ('', None, 't8030', 'unknown'):
            self.assertEqual(benchrecord.route(chip), 'unknown')
            self.assertEqual(benchrecord.generation(chip), None)

    def test_the_boundary_is_apple_at_fourteen(self):
        self.assertEqual(benchrecord.generation('A13'), 13)
        self.assertEqual(benchrecord.generation('A14'), 14)
        self.assertEqual(benchrecord.APPLE_FROM, 14)


class Card(unittest.TestCase):
    def setUp(self):
        i18n.set_language('ru')
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / benchrecord.FILENAME

    def tearDown(self):
        self.tmp.cleanup()

    def test_all_six_rows_are_always_drawn(self):
        card = benchrecord.card(fields=phone(), path=self.path)
        self.assertEqual([r['key'] for r in card['rows']],
                         [key for key, _ in benchrecord.ITEMS])
        self.assertEqual(len(card['rows']), 6)

    def test_a_fresh_card_claims_no_result(self):
        card = benchrecord.card(fields=phone(), path=self.path)
        self.assertEqual([r['status'] for r in card['rows']], [''] * 6)
        self.assertEqual(card['score']['answered'], 0)
        self.assertEqual(card['score']['unchecked'], 6)
        self.assertEqual(card['score']['passed'], 0)
        self.assertEqual(card['score']['answered'], 0)

    def test_the_answer_is_the_technicians_and_carries_his_time(self):
        when = datetime(2026, 12, 21, 9, 30, tzinfo=timezone.utc)
        card = benchrecord.card(fields=phone(), path=self.path,
                                action='set:display:pass', now=when)
        item = row(card, 'display')
        self.assertEqual(item['status'], 'pass')
        self.assertEqual(item['at'], when.isoformat(timespec='seconds'))
        self.assertEqual(card['score']['passed'], 1)
        self.assertEqual(card['score']['answered'], 1)
        self.assertEqual(card['score']['unchecked'], 5)

    def test_a_status_outside_the_three_is_not_stored(self):
        card = benchrecord.card(fields=phone(), path=self.path, action='set:display:ok')
        self.assertEqual(row(card, 'display')['status'], '')
        self.assertEqual(card['state'], benchrecord.REASONS['bad_status'])

    def test_an_item_outside_the_list_is_not_stored(self):
        card = benchrecord.card(fields=phone(), path=self.path, action='set:gps:pass')
        self.assertEqual(card['state'], benchrecord.REASONS['bad_item'])
        self.assertEqual(len(card['rows']), 6)

    def test_without_a_serial_nothing_is_written(self):
        card = benchrecord.card(fields=phone(serial=''), path=self.path,
                                action='set:display:pass')
        self.assertEqual(card['state'], benchrecord.REASONS['no_serial'])
        self.assertFalse(self.path.exists())
        self.assertTrue(all(not r['enabled'] for r in card['rows']))

    def test_the_record_is_keyed_by_serial(self):
        benchrecord.card(fields=phone(serial='AAA'), path=self.path, action='set:display:pass')
        other = benchrecord.card(fields=phone(serial='BBB'), path=self.path)
        self.assertEqual(row(other, 'display')['status'], '')
        again = benchrecord.card(fields=phone(serial='AAA'), path=self.path)
        self.assertEqual(row(again, 'display')['status'], 'pass')

    def test_the_score_separates_skipped_from_failed(self):
        for action in ('set:display:pass', 'set:touch:fail', 'set:camera:skip'):
            benchrecord.card(fields=phone(), path=self.path, action=action)
        card = benchrecord.card(fields=phone(), path=self.path)
        self.assertEqual(card['score']['passed'], 1)
        self.assertEqual(card['score']['failed'], 1)
        self.assertEqual(card['score']['skipped'], 1)
        self.assertEqual(card['score']['answered'], 2)
        # The score travels as a template and its counts: a finished sentence would be
        # Russian in every language.
        self.assertEqual(card['score']['line'], 'Пройдено {passed} из {answered}')
        self.assertEqual(card['score']['extras'], ['Пропущено {skipped}', 'Осталось {unchecked}'])

    def test_reset_clears_this_phone_only(self):
        benchrecord.card(fields=phone(serial='AAA'), path=self.path, action='set:display:pass')
        benchrecord.card(fields=phone(serial='BBB'), path=self.path, action='set:display:fail')
        card = benchrecord.card(fields=phone(serial='AAA'), path=self.path, action='reset')
        self.assertEqual(row(card, 'display')['status'], '')
        kept = benchrecord.card(fields=phone(serial='BBB'), path=self.path)
        self.assertEqual(row(kept, 'display')['status'], 'fail')

    def test_the_route_travels_with_the_card(self):
        diags = benchrecord.card(fields=phone(chip='A11'), path=self.path)
        self.assertEqual(diags['path']['key'], 'diags')
        self.assertEqual(row(diags, 'faceid')['note'],
                         benchrecord.NOT_COVERED[('diags', 'faceid')])
        # Diags runs its own vibration test, so that row carries nothing.
        self.assertEqual(row(diags, 'vibration')['note'], '')
        apple = benchrecord.card(fields=phone(chip='A15'), path=self.path)
        self.assertEqual(apple['path']['key'], 'apple')
        # Vibration is not a step on the Apple route: it is the note under the steps.
        self.assertEqual(apple['path']['note'], benchrecord.PATHS['apple']['note'])
        self.assertEqual(row(apple, 'vibration')['note'], '')
        self.assertEqual(row(apple, 'faceid')['note'],
                         benchrecord.NOT_COVERED[('apple', 'faceid')])

    def test_an_unread_chip_says_so_and_still_lists_both_routes(self):
        card = benchrecord.card(fields=phone(chip=''), path=self.path)
        self.assertEqual(card['path']['key'], 'unknown')
        self.assertEqual(card['state'], benchrecord.REASONS['no_chip'])
        self.assertIn('Diags', card['path']['note'])
        self.assertIn('A14', card['path']['note'])

    def test_a_step_is_an_instruction_and_never_an_exception(self):
        # «Вибрацию она не проверяет» in the numbered list read as a fourth thing to do. What
        # a suite leaves out is a note, not a step, on every route.
        for key in ('diags', 'apple', 'unknown'):
            for step in benchrecord.PATHS[key]['steps']:
                self.assertNotIn('мастер', step.lower(), key)
                self.assertNotIn('не проверяет', step.lower(), key)

    def test_a_zero_count_is_not_named(self):
        card = benchrecord.card(fields=phone(), path=self.path, action='set:display:pass')
        self.assertEqual(card['score']['skipped'], 0)
        self.assertEqual(card['score']['extras'], ['Осталось {unchecked}'])

    def test_the_card_is_not_a_customer_report(self):
        card = benchrecord.card(fields=phone(), path=self.path)
        self.assertFalse(card['customer_report'])
        # Nothing here is for the customer: no printable report, no export, no file for him.
        for banned in ('report', 'export', 'pdf', 'print'):
            self.assertNotIn(banned, [key.lower() for key in card])

    def test_the_file_is_readable_json_and_holds_no_path_of_ours(self):
        benchrecord.card(fields=phone(), path=self.path, action='set:display:pass')
        data = json.loads(self.path.read_text(encoding='utf-8'))
        self.assertEqual(list(data), ['F17ABCDEFGHI'])
        self.assertEqual(data['F17ABCDEFGHI']['display']['status'], 'pass')


if __name__ == '__main__':
    unittest.main()
