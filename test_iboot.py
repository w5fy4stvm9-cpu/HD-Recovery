"""The iBoot console over USB: what it sends, what it refuses, and what it never claims."""
import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import core as c
import extensions as x
import app as A


RESULT = {'sent': 'bgcolor', 'mode': 'recovery', 'outcome': 'reply', 'reason': '',
          'reply': 'iBoot says hello', 'drain_ms': 700, 'breq': False, 'limit': 256,
          'exit': 0, 'tool': 'iboot_console.exe'}


class Sending(unittest.TestCase):
    def test_it_sends_the_line_and_returns_the_phones_answer(self):
        with patch.object(x.ibootconsole, 'run', lambda root, line, **k: {**RESULT, 'sent': line}):
            out = x.iboot_send('/engine', 'bgcolor')
        self.assertEqual(out['reply'], 'iBoot says hello')
        self.assertEqual(out['sent'], 'bgcolor')
        self.assertEqual(out['outcome'], 'reply')

    def test_a_refusal_comes_back_named_and_not_as_a_failure(self):
        blocked = {**RESULT, 'outcome': 'blocked', 'reason': 'normal_mode', 'reply': '', 'exit': None}
        with patch.object(x.ibootconsole, 'run', lambda root, line, **k: blocked):
            out = x.iboot_send('/engine', 'bgcolor')
        self.assertEqual(out['outcome'], 'blocked')
        self.assertEqual(out['reason'], 'normal_mode')

    def test_an_empty_line_never_reaches_the_tool(self):
        with patch.object(x.ibootconsole, 'run', lambda root, line, **k: self.fail('the tool was called')):
            with self.assertRaises(ValueError):
                x.iboot_send('/engine', '   ')

    def test_the_command_list_is_the_set_that_works_on_an_ordinary_device(self):
        # the four libirecovery itself sends in recovery, and nothing that needs a pwned phone
        self.assertEqual(x.IBOOT_COMMANDS, ('setenv', 'getenv', 'saveenv', 'reboot'))
        for pwned in ('bootx', 'devicetree', 'ramdisk', 'go', 'memboot', 'setpicture', 'bgcolor'):
            self.assertNotIn(pwned, x.IBOOT_COMMANDS)


class ThePanel(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        c.DATA = Path(self.tmp.name)
        self.studio = A.Studio()

    def test_the_history_keeps_what_was_sent_and_answered(self):
        with patch.object(x, 'iboot_send', lambda root, line: {'sent': line, 'reply': 'ok', 'mode': 'recovery', 'outcome': 'reply', 'rc': 0}):
            self.studio.iboot('bgcolor')
            self.studio.iboot('reboot')
        history = self.studio.state()['iboot_history']
        self.assertEqual([h['sent'] for h in history], ['bgcolor', 'reboot'])

    def test_a_refusal_is_returned_and_not_stored_as_a_send(self):
        with patch.object(x, 'iboot_send', side_effect=ValueError('no console in this mode')):
            out = self.studio.iboot('bgcolor')
        self.assertFalse(out['ok'])
        self.assertEqual(self.studio.state()['iboot_history'], [])

    def test_a_blocked_line_is_answered_but_not_stored_as_a_send(self):
        blocked = {'sent': 'bgcolor', 'reply': '', 'mode': 'booted', 'outcome': 'blocked', 'reason': 'normal_mode'}
        with patch.object(x, 'iboot_send', lambda root, line: blocked):
            out = self.studio.iboot('bgcolor')
        self.assertTrue(out['ok'])
        self.assertEqual(out['result']['reason'], 'normal_mode')
        self.assertEqual(self.studio.state()['iboot_history'], [])

    def test_clear_empties_the_panel(self):
        self.studio._iboot_history = [{'sent': 'x', 'reply': 'y'}]
        self.studio.iboot_clear()
        self.assertEqual(self.studio.state()['iboot_history'], [])
