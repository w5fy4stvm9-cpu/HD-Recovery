"""The app asks the Diags console for `syscfg print` itself, and says what came back.

The point of these tests is the four states a read can end in. A console that says nothing, an
answer that stops mid-line, and an answer nothing parses out of are three different facts, and
none of them may reach the page as an empty list of keys: that would read as "this phone has no
codes", which is a claim the app has not earned.

No phone and no port is involved: the console is a fake whose `send` returns a canned reply, and
the tests check the exact command the app sends, what it made of the reply, and what it stored.
"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import core as c

PRINT = """SysCfg print
SrNm = F17ABCDEFGHI
MLB# = C0291234567
Mod# = MYAA2
Regn = LL/A
WMac = a4:83:e7:11:22:33
BMac = a4:83:e7:11:22:34
Batt = F5D1234567890
LCM# = DTP1234567890
BCMS = 7C1A2B3C4D
> """


class FakeConsole:
    """Stands in for the Diags console: one canned reply per call, and a record of what was sent."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.sent = []

    def send(self, line):
        self.sent.append(line)
        return self.answers.pop(0) if self.answers else ''


class ConsoleRead(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data = Path(self._tmp.name)
        self._patch = patch.object(c, 'DATA', self.data)
        self._patch.start()

    def tearDown(self):
        self._patch.stop()
        self._tmp.cleanup()

    def studio(self, answers):
        from app import Studio
        studio = Studio()
        studio._unbind_state['console'] = FakeConsole(answers)
        return studio

    def test_the_app_sends_print_itself_and_reads_the_twenty_keys(self):
        studio = self.studio([PRINT])
        with patch.object(type(studio), '_root', return_value=None):
            answer = studio.syscfg_pairing()
        self.assertEqual(answer['mode'], 'console')
        self.assertEqual(answer['read']['status'], 'ok')
        self.assertEqual(answer['read']['sent'], 'syscfg print')
        self.assertEqual(studio._unbind_state['console'].sent, ['syscfg print'])
        self.assertEqual(answer['serial'], 'F17ABCDEFGHI')
        rows = {row['key']: row for row in answer['rows']}
        self.assertEqual(rows['Batt']['code'], 'F5D1234567890')
        self.assertEqual(rows['Batt']['paired'], 'yes')
        # A key the console did not print is not paired and does not claim to be.
        self.assertEqual(rows['FCMS']['code'], '')
        self.assertEqual(rows['FCMS']['paired'], 'unknown')

    def test_the_reply_is_kept_verbatim_for_the_technician(self):
        studio = self.studio([PRINT])
        with patch.object(type(studio), '_root', return_value=None):
            answer = studio.syscfg_pairing()
        self.assertIn('Batt = F5D1234567890', answer['read']['raw'])
        self.assertEqual(answer['read']['bytes'], len(PRINT.encode('utf-8')))

    def test_a_console_that_says_nothing_is_a_timeout_not_an_empty_table(self):
        studio = self.studio([''])
        with patch.object(type(studio), '_root', return_value=None):
            answer = studio.syscfg_pairing()
        self.assertEqual(answer['read']['status'], 'timeout')
        self.assertEqual(answer['read']['bytes'], 0)
        self.assertTrue(answer['read']['missing'])
        self.assertTrue(all(row['state'] == 'not-in-backup' for row in answer['rows']))
        self.assertTrue(all(row['paired'] == 'unknown' for row in answer['rows']))

    def test_an_answer_cut_mid_line_says_it_was_cut(self):
        # The console stopped in the middle of the last value: no line end, no prompt.
        cut = PRINT.split('BCMS')[0] + 'BCMS = 7C1A'
        studio = self.studio([cut])
        with patch.object(type(studio), '_root', return_value=None):
            answer = studio.syscfg_pairing()
        self.assertEqual(answer['read']['status'], 'short')
        self.assertEqual(answer['read']['reason'], 'cut-off')
        self.assertGreater(answer['read']['keys'], 0)

    def test_an_answer_nothing_parses_out_of_is_garbled(self):
        studio = self.studio(['boot: starting\nno keys here\n'])
        with patch.object(type(studio), '_root', return_value=None):
            answer = studio.syscfg_pairing()
        self.assertEqual(answer['read']['status'], 'garbled')
        self.assertEqual(answer['read']['keys'], 0)

    def test_without_a_console_the_read_falls_back_and_says_which_mode_it_used(self):
        from app import Studio
        studio = Studio()
        studio._unbind_state['console'] = None
        with patch.object(type(studio), '_root', return_value=None):
            answer = studio.syscfg_pairing()
        self.assertEqual(answer['status'], 'error')
        self.assertEqual(answer['reason'], studio._tr('Телефон не подключён'))

    def test_the_read_is_stored_in_his_own_set_keyed_by_the_console_serial(self):
        studio = self.studio([PRINT])
        with patch.object(type(studio), '_root', return_value=None):
            studio.syscfg_pairing()
        saved = (self.data / 'bench' / 'syscfg.json')
        self.assertTrue(saved.exists())
        self.assertIn('F17ABCDEFGHI', saved.read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
