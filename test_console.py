"""The console: the app's own verbs, and nothing that could reach the operating system."""
import json
import unittest
from unittest.mock import patch

import commands
import core as c
from app import Studio

EXPECTED = ['help', 'status', 'device', 'log', 'errors', 'plan', 'signing', 'backup', 'accounts', 'restore']


class TestParsing(unittest.TestCase):
    def test_a_command_with_an_argument_and_an_option(self):
        name, arguments, options = commands.parse('accounts "/tmp/my backup" --password "a b"')
        self.assertEqual(name, 'accounts')
        self.assertEqual(arguments, ['/tmp/my backup'])
        self.assertEqual(options, {'password': 'a b'})

    def test_the_confirm_switch(self):
        self.assertEqual(commands.parse('restore --confirm'), ('restore', [], {'confirm': True}))

    def test_an_option_without_a_value_is_refused(self):
        with self.assertRaises(ValueError):
            commands.parse('accounts /tmp/x --password')

    def test_an_unknown_option_is_refused(self):
        with self.assertRaises(ValueError):
            commands.parse('device --force')

    def test_an_empty_line_is_refused(self):
        with self.assertRaises(ValueError):
            commands.parse('   ')

    def test_quotes_keep_a_path_together(self):
        self.assertEqual(commands.parse('log "/tmp/a b/c.log"')[1], ['/tmp/a b/c.log'])


class TestRun(unittest.TestCase):
    def test_help_lists_every_command_with_its_parameters(self):
        answer = commands.run('help', {'help': lambda **k: commands.help_entries()})
        self.assertTrue(answer['ok'])
        names = [row['name'] for row in answer['result']]
        self.assertEqual(names, EXPECTED)
        for row in answer['result']:
            self.assertTrue(row['params'] is not None)
            self.assertTrue(row['summary'])

    def test_an_unknown_word_is_refused_and_the_list_is_offered(self):
        answer = commands.run('rm -rf /', {'help': lambda **k: []})
        self.assertFalse(answer['ok'])
        self.assertIn('rm', answer['error'])
        self.assertIn('help', answer['suggestion'])

    def test_a_handler_that_refuses_answers_instead_of_raising(self):
        def handler(*args, **kwargs):
            raise ValueError('Пароль копии не подошёл.')
        answer = commands.run('accounts /tmp/x', {'accounts': handler})
        self.assertFalse(answer['ok'])
        self.assertEqual(answer['error'], 'Пароль копии не подошёл.')

    def test_wrong_parameters_are_named_with_the_usage(self):
        answer = commands.run('accounts', {'accounts': lambda folder: {'ok': True}})
        self.assertFalse(answer['ok'])
        self.assertIn('accounts', answer['error'])
        self.assertEqual(answer['usage']['name'], 'accounts')

    def test_every_command_the_window_offers_has_a_handler(self):
        self.assertEqual(sorted(Studio()._console_handlers()), sorted(commands.names()))

    def test_the_answer_is_json_for_the_window(self):
        answer = Studio().console('help')
        json.dumps(answer)


class TestNoShell(unittest.TestCase):
    def test_the_module_starts_no_process(self):
        source = (c.BASE / 'commands.py').read_text(encoding='utf-8')
        for name in ('subprocess', 'os.system', 'popen', 'exec(', 'eval(', 'shell=True', '__import__'):
            self.assertNotIn(name, source, 'commands.py reaches %s' % name)

    def test_the_commands_are_a_fixed_list(self):
        self.assertEqual(commands.names(), EXPECTED)
        self.assertEqual(len(set(commands.names())), len(EXPECTED))

    def test_a_console_line_cannot_smuggle_an_option_into_a_path(self):
        name, arguments, options = commands.parse('log /tmp/x --password y')
        self.assertEqual(name, 'log')
        self.assertEqual(options, {'password': 'y'})

    def test_every_summary_is_english_and_never_a_catalogue_key(self):
        """The console is a technical surface and its verbs are English, so the summaries
        are English in every interface language. This fails if a Russian summary creeps
        back in, which is how the Arabic interface ended up listing Russian help text."""
        catalog = json.loads((c.BASE / 'translations.json').read_text(encoding='utf-8'))['strings']
        for row in commands.help_entries():
            summary = row['summary']
            self.assertTrue(summary.strip(), row['name'])
            self.assertNotRegex(summary, '[А-Яа-яЁё]', row['name'])
            self.assertNotIn(summary, catalog, row['name'])


class TestConsoleAnswers(unittest.TestCase):
    def test_the_scrollback_keeps_what_ran_and_what_came_back(self):
        studio = Studio()
        studio.console('help')
        studio.console('nonsense')
        rows = studio.state()['console']
        self.assertEqual(rows[0]['line'], 'help')
        self.assertTrue(rows[0]['ok'])
        self.assertIsInstance(rows[0]['answer'], list)
        self.assertFalse(rows[1]['ok'])
        self.assertTrue(rows[1]['error'])
        studio.console_clear()
        self.assertEqual(studio.state()['console'], [])

    def test_errors_runs_the_same_lookup_the_button_runs(self):
        studio = Studio()
        typed = studio.console('errors 4013')['result']
        clicked = studio.errors_lookup('4013')
        self.assertEqual([row['code'] for row in typed['codes']],
                         [row['code'] for row in clicked['codes']])

    def test_a_restore_from_the_console_needs_the_confirmation_the_button_needs(self):
        studio = Studio()
        refused = studio.console('restore')
        self.assertFalse(refused['ok'])
        self.assertIn('--confirm', refused['error'])
        self.assertFalse(refused['result']['ok'])
        with patch.object(studio, 'restore', return_value={'ok': False}) as restore:
            studio.console('restore --confirm')
            restore.assert_called_once()
            self.assertIs(restore.call_args.args[0], True)

    def test_the_console_cannot_unlock_a_restore_by_itself(self):
        studio = Studio()
        studio.console('restore --confirm')
        self.assertFalse(studio.state()['ready'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
