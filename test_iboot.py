"""The iBoot console over USB: what it sends, what it refuses, and what it never claims."""
import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import core as c
import extensions as x
import app as A


class Sending(unittest.TestCase):
    def test_it_sends_the_line_and_returns_the_phones_answer(self):
        sent = []
        with patch.object(x.c, 'attached_state', lambda root, timeout=20: 'recovery'), \
             patch.object(x.c, 'command', lambda args, env=None, timeout=60: (sent.append(list(args)) or (0, 'iBoot says hello'))):
            out = x.iboot_send('/engine', 'bgcolor')
        self.assertEqual(out['reply'], 'iBoot says hello')
        self.assertEqual(out['sent'], 'bgcolor')
        self.assertEqual(sent[0][-2:], ['-c', 'bgcolor'])

    def test_it_refuses_outside_recovery_and_dfu(self):
        for mode in ('booted', 'absent', 'noengine'):
            with patch.object(x.c, 'attached_state', lambda root, timeout=20: mode):
                with self.assertRaises(ValueError) as caught:
                    x.iboot_send('/engine', 'bgcolor')
            self.assertIn('Recovery', str(caught.exception))

    def test_an_empty_or_overlong_line_never_reaches_the_phone(self):
        with patch.object(x.c, 'attached_state', lambda root, timeout=20: 'recovery'):
            with self.assertRaises(ValueError):
                x.iboot_send('/engine', '   ')
            with self.assertRaises(ValueError):
                x.iboot_send('/engine', 'x' * 201)

    def test_a_rejected_command_keeps_the_phones_own_words(self):
        with patch.object(x.c, 'attached_state', lambda root, timeout=20: 'recovery'), \
             patch.object(x.c, 'command', lambda args, env=None, timeout=60: (1, 'ERROR: Unknown command')):
            out = x.iboot_send('/engine', 'nonsense')
        self.assertEqual(out['rc'], 1)
        self.assertEqual(out['reply'], 'ERROR: Unknown command')

    def test_the_command_list_is_the_set_that_works_on_an_ordinary_device(self):
        # the four libirecovery itself sends in recovery, and nothing that needs a pwned phone
        self.assertEqual(x.IBOOT_COMMANDS, ('setenv', 'getenv', 'saveenv', 'reboot'))
        for pwned in ('bootx', 'devicetree', 'ramdisk', 'go', 'memboot', 'setpicture', 'bgcolor'):
            self.assertNotIn(pwned, x.IBOOT_COMMANDS)

    def test_dfu_is_refused_because_it_has_no_iboot_prompt(self):
        for mode in ('dfu', 'portdfu'):
            with patch.object(x.c, 'attached_state', lambda root, timeout=20: mode):
                with self.assertRaises(ValueError) as caught:
                    x.iboot_send('/engine', 'setenv auto-boot true')
            self.assertIn('Recovery', str(caught.exception))

    def test_an_empty_answer_is_not_reported_as_accepted(self):
        with patch.object(x.c, 'attached_state', lambda root, timeout=20: 'recovery'), \
             patch.object(x.c, 'command', lambda args, env=None, timeout=60: (0, '   ')):
            out = x.iboot_send('/engine', 'setenv auto-boot true')
        self.assertEqual(out['outcome'], 'no_reply')

    def test_a_failed_call_is_not_reported_as_accepted(self):
        with patch.object(x.c, 'attached_state', lambda root, timeout=20: 'recovery'), \
             patch.object(x.c, 'command', lambda args, env=None, timeout=60: (1, '')):
            out = x.iboot_send('/engine', 'setenv auto-boot true')
        self.assertEqual(out['outcome'], 'error')


class ThePanel(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        c.DATA = Path(self.tmp.name)
        self.studio = A.Studio()

    def test_the_history_keeps_what_was_sent_and_answered(self):
        with patch.object(x, 'iboot_send', lambda root, line: {'sent': line, 'reply': 'ok', 'mode': 'recovery', 'rc': 0}):
            self.studio.iboot('bgcolor')
            self.studio.iboot('reboot')
        history = self.studio.state()['iboot_history']
        self.assertEqual([h['sent'] for h in history], ['bgcolor', 'reboot'])

    def test_a_refusal_is_returned_and_not_stored_as_a_send(self):
        with patch.object(x, 'iboot_send', side_effect=ValueError('no console in this mode')):
            out = self.studio.iboot('bgcolor')
        self.assertFalse(out['ok'])
        self.assertEqual(self.studio.state()['iboot_history'], [])

    def test_clear_empties_the_panel(self):
        self.studio._iboot_history = [{'sent': 'x', 'reply': 'y'}]
        self.studio.iboot_clear()
        self.assertEqual(self.studio.state()['iboot_history'], [])
