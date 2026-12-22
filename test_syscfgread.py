"""Reading SysCfg from the Diags console: what a value is, and what is not a value.

The rules here are the ones that cost a technician a phone if they are wrong: a key the device
does not answer is not a zero and not a dash that looks like a reading, "not found" is the
device saying it has no such key, and the client can only ever send the read commands.
"""
import unittest

import syscfgread as sr


class FakeConsole:
    """A console that answers from a dict, the way a phone in Diags does."""

    def __init__(self, answers, listed=''):
        self.answers = answers
        self.listed = listed
        self.sent = []
        self.opened = False
        self.closed = False

    def open(self):
        self.opened = True
        return self

    def close(self):
        self.closed = True

    def ask(self, command):
        self.sent.append(command)
        if command == 'syscfg list':
            return self.listed
        return self.answers.get(command.split()[-1], 'not found')


class Parsing(unittest.TestCase):
    def test_a_list_line_yields_the_keys_it_names(self):
        self.assertEqual(sr.parse_list('SrNm MLB# Batt WMac'), ['SrNm', 'MLB#', 'Batt', 'WMac'])

    def test_a_value_is_the_value(self):
        self.assertEqual(sr.parse_print('> DNPDD2620F00'), 'DNPDD2620F00')

    def test_a_labelled_answer_gives_the_label_s_value(self):
        self.assertEqual(sr.parse_print('Serial: DNPDD2620F00'), 'DNPDD2620F00')

    def test_not_found_is_not_a_value(self):
        for answer in ('not found', 'SrNm: not found', '', None, 'ERROR: unknown key'):
            self.assertIsNone(sr.parse_print(answer), answer)

    def test_the_echo_and_the_prompt_are_stripped(self):
        self.assertEqual(sr.clean('syscfg print SrNm\r\n> DNPDD2620F00\r\n>', 'syscfg print SrNm'),
                         'DNPDD2620F00')


class Reading(unittest.TestCase):
    def test_what_answered_is_a_value_and_what_did_not_is_missing(self):
        console = FakeConsole({'SrNm': '> DNPDD2620F00', 'Batt': 'not found'},
                              listed='SrNm MLB# Batt')
        result = sr.read_all('COM7', ['SrNm', 'MLB#', 'Batt'], open_port=lambda name: console)
        self.assertEqual(result['status'], 'ok')
        self.assertEqual(result['values'], {'SrNm': 'DNPDD2620F00'})
        self.assertEqual(sorted(result['missing']), ['Batt', 'MLB#'])
        self.assertTrue(console.opened and console.closed)

    def test_a_key_the_phone_does_not_list_is_not_asked_for(self):
        console = FakeConsole({'SrNm': '> ABC'}, listed='SrNm')
        sr.read_all('COM7', ['SrNm', 'NvSn'], open_port=lambda name: console)
        self.assertNotIn('syscfg print NvSn', console.sent)

    def test_only_read_commands_are_sent(self):
        console = FakeConsole({'SrNm': '> ABC'}, listed='SrNm')
        sr.read_all('COM7', ['SrNm'], open_port=lambda name: console)
        for command in console.sent:
            self.assertTrue(command == 'syscfg list' or command.startswith('syscfg print '), command)

    def test_a_write_command_is_refused_by_the_console_itself(self):
        # The guard is in Console.ask, not only in the caller: no path in this build writes.
        console = sr.Console('COM7')
        with self.assertRaises(sr.ConsoleError):
            console.ask('syscfg add SrNm DNPDD2620F00')


class Backup(unittest.TestCase):
    RESULT = {'port': 'COM7', 'listed': ['SrNm', 'Batt'],
              'values': {'SrNm': 'DNPDD2620F00'}, 'missing': ['Batt'],
              'raw': 'SrNm Batt'}

    def test_the_backup_names_the_port_the_time_and_every_key(self):
        text = sr.backup_text(self.RESULT)
        self.assertIn('COM7', text)
        self.assertIn('DNPDD2620F00', text)
        self.assertIn('Batt', text)
        self.assertIn('(not answered)', text)

    def test_a_second_backup_never_overwrites_the_first(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            first = sr.backup_path(folder, when=0)
            first.write_text('x', encoding='utf-8')
            second = sr.backup_path(folder, when=0)
            self.assertNotEqual(first, second)
            self.assertTrue(Path(second).name.startswith('syscfg-'))


if __name__ == '__main__':
    unittest.main()
