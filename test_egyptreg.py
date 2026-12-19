"""What the registration card says, and what it refuses to say.

The card has one job the program can prove by itself: the IMEI in the phone is not the IMEI
in the record, which is what a board replacement leaves behind. Everything else on it is an
answer a technician typed, and these tests hold that line: a record with no answer never
reads as «registered», a status is never invented, and the date beside it is the date he
pressed the button.
"""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import core as c
import egyptreg
import i18n


def phone(serial='F17ABCDEFGHI', imei='353045111597868', imei2='353045111599999'):
    out = {'serial': serial, 'product': 'iPhone13,2', 'name': 'iPhone'}
    if imei:
        out['imei'] = imei
    if imei2:
        out['imei2'] = imei2
    return out


def row(card, key):
    for item in card['rows']:
        if item['key'] == key:
            return item
    raise AssertionError('no row %r in %r' % (key, [item['key'] for item in card['rows']]))


class Store(unittest.TestCase):
    def setUp(self):
        i18n.set_language('ru')
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / egyptreg.FILENAME
        self.now = datetime(2026, 12, 19, 22, 40, tzinfo=datetime.now().astimezone().tzinfo)

    def tearDown(self):
        self.tmp.cleanup()

    def card(self, fields=None, action=None, now=None):
        return egyptreg.card(fields=fields if fields is not None else phone(),
                             model='iPhone 12', path=self.path, action=action,
                             now=now or self.now)

    def stored(self):
        return json.loads(self.path.read_text(encoding='utf-8'))


class FirstVisit(Store):
    def test_the_first_read_writes_the_baseline_and_no_status(self):
        card = self.card()
        self.assertEqual(row(card, 'imei1')['value'], '353045111597868')
        self.assertEqual(row(card, 'imei2')['value'], '353045111599999')
        self.assertEqual(row(card, 'status')['state'], 'refused')
        self.assertEqual(row(card, 'status')['reason'], 'no_status')
        self.assertTrue(card['first'])
        entry = self.stored()['F17ABCDEFGHI']
        self.assertEqual(entry['imei1'], '353045111597868')
        self.assertEqual(entry['status'], '')
        self.assertIsNone(entry['change'])

    def test_a_record_with_no_answer_never_reads_as_registered(self):
        """The card must not fill the gap: no status typed is no status, in every language."""
        card = self.card()
        self.assertEqual(card['status'], '')
        for language in ('ru', 'en', 'ar', 'zh', 'es', 'pt', 'vi'):
            i18n.set_language(language)
            shown = i18n.catalog().t(card['reasons'][row(card, 'status')['reason']], language)
            self.assertTrue(shown.strip())
            self.assertNotEqual(shown, i18n.catalog().t(egyptreg.STATUS_LABELS['registered'], language))
        i18n.set_language('ru')

    def test_the_card_prints_where_the_record_is_kept(self):
        card = self.card()
        self.assertEqual(row(card, 'store')['value'], str(self.path))
        self.assertEqual(card['store'], str(self.path))
        self.assertTrue(self.path.exists(), 'the card names a file it did not write')

    def test_no_serial_means_nothing_is_written_and_the_row_says_why(self):
        card = self.card(fields={'product': 'iPhone13,2'})
        self.assertEqual(row(card, 'serial')['reason'], 'no_serial')
        self.assertEqual(row(card, 'imei1')['reason'], 'no_imei1')
        self.assertFalse(card['can_write'])
        self.assertFalse(self.path.exists(), 'a phone with no serial still wrote a record')

    def test_a_phone_without_a_second_imei_keeps_the_row_and_states_the_reason(self):
        card = self.card(fields=phone(imei2=''))
        self.assertEqual(row(card, 'imei2')['state'], 'refused')
        self.assertEqual(row(card, 'imei2')['reason'], 'no_imei2')


class Status(Store):
    def test_the_status_and_the_moment_it_was_typed_are_stored(self):
        card = self.card(action='registered')
        self.assertEqual(card['status'], 'registered')
        self.assertEqual(row(card, 'status')['value'], 'Зарегистрирован')
        self.assertTrue(row(card, 'status')['translate'])
        self.assertEqual(row(card, 'status_at')['value'], '2026-12-19 22:40')
        self.assertEqual(self.stored()['F17ABCDEFGHI']['status'], 'registered')

    def test_the_note_says_he_typed_it_and_the_program_did_not_check(self):
        card = self.card(action='unregistered')
        self.assertEqual(row(card, 'status')['note'],
                         'Ты поставил этот статус сам. Программа его не проверяла.')
        self.assertEqual(row(card, 'status_at')['value'], '2026-12-19 22:40')

    def test_an_unknown_status_is_refused_rather_than_stored(self):
        with self.assertRaises(ValueError):
            egyptreg.set_status({}, 'F17ABCDEFGHI', 'maybe')
        self.assertFalse(self.path.exists())

    def test_clearing_it_back_to_not_checked_keeps_the_baseline(self):
        self.card(action='registered')
        card = self.card(action='unchecked')
        self.assertEqual(card['status'], 'unchecked')
        self.assertEqual(row(card, 'status')['value'], 'Не проверялся')
        self.assertEqual(self.stored()['F17ABCDEFGHI']['imei1'], '353045111597868')

    def test_the_same_phone_read_again_changes_nothing(self):
        self.card(action='registered')
        card = self.card()
        self.assertIsNone(card['change'])
        self.assertEqual(card['status'], 'registered')
        self.assertFalse(card['first'])


class BoardSwap(Store):
    def swapped(self):
        self.card(action='registered')
        later = self.now + timedelta(days=30)
        return self.card(fields=phone(imei='353045119999991', imei2='353045119999992'), now=later)

    def test_the_new_imei_is_named_as_a_change(self):
        card = self.swapped()
        self.assertIsNotNone(card['change'])
        self.assertEqual(card['change']['from']['imei1'], '353045111597868')
        self.assertEqual(card['change']['to']['imei1'], '353045119999991')

    def test_the_old_status_is_not_shown_as_the_new_numbers_status(self):
        card = self.swapped()
        self.assertEqual(row(card, 'status')['state'], 'refused')
        self.assertEqual(row(card, 'status')['reason'], 'old_status')
        self.assertEqual(row(card, 'status_at')['value'], '2026-12-19 22:40')

    def test_the_status_cannot_be_set_until_the_new_number_is_accepted(self):
        card = self.swapped()
        self.assertFalse(card['can_write'])
        again = self.card(fields=phone(imei='353045119999991', imei2='353045119999992'),
                          action='registered')
        self.assertIsNotNone(again['change'], 'a status press erased the warning')
        self.assertEqual(self.stored()['F17ABCDEFGHI']['status'], 'registered')

    def test_reading_again_does_not_erase_the_warning(self):
        self.swapped()
        again = self.card(fields=phone(imei='353045119999991', imei2='353045119999992'))
        self.assertIsNotNone(again['change'])

    def test_accepting_the_new_number_moves_the_baseline_and_clears_the_old_answer(self):
        self.swapped()
        card = self.card(fields=phone(imei='353045119999991', imei2='353045119999992'),
                         action='acknowledge')
        self.assertIsNone(card['change'])
        self.assertEqual(card['status'], '')
        self.assertEqual(row(card, 'status')['reason'], 'no_status')
        entry = self.stored()['F17ABCDEFGHI']
        self.assertEqual(entry['imei1'], '353045119999991')
        self.assertEqual(len(entry['history']), 1)
        self.assertEqual(entry['history'][0]['from']['imei1'], '353045111597868')
        self.assertTrue(entry['history'][0]['acknowledged'].startswith('2026-12-19T22:40'))

    def test_the_two_numbers_are_labelled_rows_and_never_one_line_with_an_arrow(self):
        """An arrow between two numbers is read from whichever end the reader starts at, so
        the pair is two labelled rows, each carrying a number that can be copied on its own."""
        card = self.swapped()
        self.assertEqual(len(card['change_rows']), 2)
        first = card['change_rows'][0]
        self.assertEqual(first['slot'], 'IMEI 1')
        self.assertEqual([row['label'] for row in first['rows']], ['Прежний номер', 'Новый номер'])
        self.assertEqual([row['value'] for row in first['rows']],
                         ['353045111597868', '353045119999991'])
        for block in card['change_rows']:
            for row in block['rows']:
                self.assertTrue(row['copy'], 'a number he has to type out by hand')
                self.assertNotIn('→', row['value'])

    def test_the_warning_carries_the_page_that_states_the_rule(self):
        card = self.swapped()
        self.assertEqual(card['apple'], 'https://support.apple.com/en-us/124645')
        self.assertEqual(card['url'], 'https://telephony.gov.eg/')

    def test_one_imei_appearing_is_not_a_change(self):
        self.card(fields=phone(imei2=''))
        card = self.card()
        self.assertIsNone(card['change'])
        self.assertEqual(self.stored()['F17ABCDEFGHI']['imei2'], '353045111599999')


class Damaged(Store):
    def test_an_unreadable_store_is_not_read_as_a_first_visit_with_a_status(self):
        self.path.write_text('{not json', encoding='utf-8')
        card = self.card()
        self.assertEqual(card['status'], '')
        self.assertEqual(row(card, 'status')['reason'], 'no_status')
        self.assertTrue(self.stored()['F17ABCDEFGHI'])

    def test_a_store_that_cannot_be_written_says_so_instead_of_crashing(self):
        blocked = Path(self.tmp.name) / 'readonly'
        blocked.mkdir()
        path = blocked / egyptreg.FILENAME
        with patch.object(egyptreg, 'save', side_effect=OSError('denied')):
            card = egyptreg.card(fields=phone(), model='', path=path, now=self.now)
        self.assertFalse(card['saved'])
        self.assertIn('denied', card['error'])


class Bridge(unittest.TestCase):
    """The card the window asks for, through the object the page actually calls."""

    def setUp(self):
        i18n.set_language('ru')

    def test_the_card_comes_from_the_device_read_and_the_local_file(self):
        import app as A
        read = {'fields': phone(), 'udid': 'a' * 40, 'closed': {}}
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(c, 'DATA', Path(tmp)), \
                patch.object(egyptreg, 'FILENAME', egyptreg.FILENAME):
            studio = A.Studio()
            studio._paths['engine'] = tmp
            with patch('extensions.device_details', return_value=read):
                card = studio.egypt_card()
            self.assertEqual(card['serial'], 'F17ABCDEFGHI')
            self.assertTrue((Path(tmp) / egyptreg.FILENAME).exists())
            self.assertEqual(card['store'], str(Path(tmp) / egyptreg.FILENAME))

    def test_pressing_a_status_returns_the_card_with_it(self):
        import app as A
        read = {'fields': phone(), 'udid': 'a' * 40, 'closed': {}}
        with tempfile.TemporaryDirectory() as tmp, patch.object(c, 'DATA', Path(tmp)):
            studio = A.Studio()
            studio._paths['engine'] = tmp
            with patch('extensions.device_details', return_value=read):
                card = studio.egypt_set_status('unregistered')
            self.assertEqual(card['status'], 'unregistered')

    def test_opening_the_page_opens_the_service_and_never_queries_it(self):
        import app as A
        studio = A.Studio()
        with patch('webbrowser.open', return_value=True) as opened:
            answer = studio.egypt_open_telephony()
        opened.assert_called_once_with('https://telephony.gov.eg/')
        self.assertTrue(answer['ok'])
        self.assertEqual(answer['url'], 'https://telephony.gov.eg/')


if __name__ == '__main__':
    unittest.main(verbosity=2)
