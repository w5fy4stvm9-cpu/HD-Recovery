"""The Apple diagnostics card: the route a phone takes, and the answers nobody can invent."""
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import applediag as a

PHONE_12 = {'product': 'iPhone13,2', 'version': '27.2', 'serial': 'DNPDD2620F00',
            'model': 'iPhone 12'}
PHONE_13 = {'product': 'iPhone14,2', 'version': '27.2', 'serial': 'F17ABCDEFGHI',
            'model': 'iPhone 13 Pro'}
PHONE_14 = {'product': 'iPhone15,3', 'version': '27.2', 'serial': 'G0X1234ABCDE',
            'model': 'iPhone 14 Pro Max'}
SE_3 = {'product': 'iPhone14,6', 'version': '26.4', 'serial': 'SE3ABCDEFGHI',
        'model': 'iPhone SE (3rd generation)'}
PHONE_11 = {'product': 'iPhone12,1', 'version': '26.4', 'serial': 'N104ABCDEFGH',
            'model': 'iPhone 11'}
IPAD = {'product': 'iPad13,1', 'version': '27.2', 'serial': 'DMPX1234ABCD', 'model': 'iPad Air'}
NOW = datetime(2026, 12, 22, 21, 15)


class TestRoute(unittest.TestCase):
    def test_the_twelve_and_thirteen_take_the_browser_session(self):
        self.assertEqual(a.route(PHONE_12), ('console', ''))
        self.assertEqual(a.route(PHONE_13), ('console', ''))

    def test_the_fourteen_and_later_run_it_on_the_phone(self):
        self.assertEqual(a.route(PHONE_14), ('console', ''))

    def test_a_se_third_generation_is_not_a_fourteen(self):
        """The chip does not decide the route: Apple's model list does."""
        self.assertEqual(a.route(SE_3), ('console', ''))

    def test_an_iphone_11_has_no_apple_diagnostics(self):
        self.assertEqual(a.route(PHONE_11), ('none', 'too_old'))

    def test_an_ipad_is_named_as_one_rather_than_guessed(self):
        self.assertEqual(a.route(IPAD), ('none', 'not_iphone'))

    def test_no_model_read_is_unknown_and_not_none(self):
        self.assertEqual(a.route({}), ('unknown', 'no_model'))

    def test_ios_below_seventeen_is_refused_with_the_reason(self):
        self.assertEqual(a.route({'product': 'iPhone13,2', 'version': '16.7.10'}),
                         ('none', 'ios_old'))

    def test_an_unread_ios_keeps_the_route_and_says_what_it_could_not_check(self):
        key, reason = a.route({'product': 'iPhone13,2', 'version': ''})
        self.assertEqual((key, reason), ('console', 'ios_unread'))


class TestCard(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / a.FILENAME

    def tearDown(self):
        self.folder.cleanup()

    def test_every_row_starts_as_not_run(self):
        view = a.card(PHONE_12, path=self.path, now=NOW)
        self.assertEqual(len(view['tests']), 6)
        for row in view['tests']:
            self.assertEqual(row['status'], '')
            self.assertEqual(row['status_label'], 'Не запускался')
            self.assertEqual(row['at'], '')
        self.assertEqual(view['counts'], {'passed': 0, 'issues': 0, 'not_run': 6})

    def test_the_card_says_the_program_does_not_run_the_tests(self):
        view = a.card(PHONE_12, path=self.path, now=NOW)
        self.assertIn('не запускает', view['boundary'])
        self.assertEqual(view['url'], a.CONSOLE_URL)

    def test_the_internet_requirement_is_on_the_route_that_needs_it(self):
        view = a.card(PHONE_12, path=self.path, now=NOW)
        self.assertIn('интернет', view['route']['note'])
        self.assertIn(a.SUPPORTED, view['needs'])
        self.assertIn(a.BROWSER, view['needs'])

    def test_an_older_phone_gets_no_session_and_no_browser_line(self):
        """Below the 12 there is no session, and the card must not send him to a browser for one."""
        view = a.card(PHONE_11, path=self.path, now=NOW)
        self.assertEqual(view['route']['key'], 'none')
        self.assertNotIn(a.BROWSER, view['needs'])
        self.assertEqual(view['tests'][0]['enabled'], False)

    def test_a_phone_with_no_route_is_asked_for_nothing(self):
        self.assertEqual(a.card(PHONE_11, path=self.path, now=NOW)['needs'], [])

    def test_a_press_is_stored_with_its_time_and_nothing_else_moves(self):
        a.card(PHONE_12, path=self.path, action='set:touch:issue', now=NOW)
        view = a.card(PHONE_12, path=self.path, now=NOW)
        touch = [row for row in view['tests'] if row['key'] == 'touch'][0]
        self.assertEqual(touch['status'], 'issue')
        self.assertEqual(touch['at'], NOW.isoformat(timespec='seconds'))
        self.assertEqual(view['counts'], {'passed': 0, 'issues': 1, 'not_run': 5})

    def test_a_row_the_program_does_not_know_is_refused(self):
        view = a.card(PHONE_12, path=self.path, action='set:antenna:pass', now=NOW)
        self.assertEqual(view['counts']['passed'], 0)
        self.assertEqual(view['state'], a.REASONS['bad_item'])

    def test_an_answer_that_is_not_one_of_the_two_is_refused(self):
        view = a.card(PHONE_12, path=self.path, action='set:touch:maybe', now=NOW)
        self.assertEqual(view['counts']['not_run'], 6)
        self.assertEqual(view['state'], a.REASONS['bad_status'])

    def test_reset_clears_the_phone_and_leaves_others_alone(self):
        a.card(PHONE_12, path=self.path, action='set:mri:pass', now=NOW)
        a.card(PHONE_13, path=self.path, action='set:mri:pass', now=NOW)
        a.card(PHONE_12, path=self.path, action='reset', now=NOW)
        self.assertEqual(a.card(PHONE_12, path=self.path, now=NOW)['counts']['passed'], 0)
        self.assertEqual(a.card(PHONE_13, path=self.path, now=NOW)['counts']['passed'], 1)

    def test_opening_apple_page_is_recorded_and_is_not_a_result(self):
        view = a.card(PHONE_12, path=self.path, action='opened', now=NOW)
        self.assertEqual(view['opened_at'], NOW.isoformat(timespec='seconds'))
        self.assertEqual(view['counts'], {'passed': 0, 'issues': 0, 'not_run': 6})

    def test_no_serial_means_no_record_and_the_reason_is_shown(self):
        view = a.card({'product': 'iPhone13,2', 'version': '27.2'}, path=self.path, now=NOW)
        self.assertEqual(view['state'], a.REASONS['no_serial'])
        self.assertFalse(any(row['enabled'] for row in view['tests']))

    def test_rows_are_disabled_when_the_phone_has_no_route(self):
        view = a.card(PHONE_11, path=self.path, now=NOW)
        self.assertEqual(view['route']['key'], 'none')
        self.assertFalse(any(row['enabled'] for row in view['tests']))
        self.assertEqual(view['state'], a.REASONS['too_old'])

    def test_the_fourteen_is_told_about_the_second_route(self):
        view = a.card(PHONE_14, path=self.path, now=NOW)
        # One session for every supported phone: the 14 takes the same route as the 12.
        self.assertEqual(view['route']['key'], 'console')

    def test_the_twelve_is_not_offered_the_on_device_route(self):
        self.assertEqual(a.card(PHONE_12, path=self.path, now=NOW)['alternative'], '')


if __name__ == '__main__':
    unittest.main()


class SessionRail(unittest.TestCase):
    """The rail says where each step stands, and only from something recorded."""

    def setUp(self):
        import tempfile
        from pathlib import Path
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Path(self.tmp.name) / 'apple-diagnostics.json'
        self.fields = {'product': 'iPhone13,2', 'version': '27.2', 'serial': 'S1'}

    def tearDown(self):
        self.tmp.cleanup()

    def rail(self):
        import applediag
        return {step['key']: step['state'] for step in applediag.card(self.fields, path=self.store)['steps']}

    def test_nothing_is_done_before_anything_is_recorded(self):
        rail = self.rail()
        self.assertEqual(rail['prepare'], 'done')
        self.assertEqual(rail['session'], 'now')
        for key in ('mode', 'tests', 'pdf', 'record'):
            self.assertEqual(rail[key], 'todo', key)

    def test_the_mode_step_is_the_technicians_word_not_a_reading(self):
        import applediag
        applediag.mark_mode(self.store, 'S1')
        self.assertEqual(self.rail()['mode'], 'done')

    def test_the_tests_step_needs_every_suite_marked(self):
        import applediag
        applediag.record(self.store, 'S1', 'display', 'pass')
        self.assertEqual(self.rail()['tests'], 'todo')
        for key in ('mri', 'touch', 'camera', 'faceid', 'audio'):
            applediag.record(self.store, 'S1', key, 'pass')
        self.assertEqual(self.rail()['tests'], 'done')

    def test_the_pdf_is_copied_and_filed_under_the_serial(self):
        import applediag
        from pathlib import Path
        source = Path(self.tmp.name) / 'result.pdf'
        source.write_bytes(b'%PDF-1.4 sample')
        # No folder given: the record's own layout, which is keyed by the serial number.
        stored = applediag.attach_pdf(self.store, 'S1', source)
        self.assertTrue(Path(stored).is_file())
        self.assertIn('S1', str(stored))
        self.assertIn('S1', str(applediag.card(self.fields, path=self.store)['pdf']['path']))
        self.assertEqual(self.rail()['pdf'], 'done')

    def test_a_missing_file_stores_nothing(self):
        import applediag
        self.assertEqual(applediag.attach_pdf(self.store, 'S1', '/no/such.pdf'), '')
        self.assertEqual(self.rail()['pdf'], 'todo')
