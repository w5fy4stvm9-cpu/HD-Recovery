"""What the console tool is asked to do, and what the panel is allowed to say about it."""
import unittest

import ibootconsole


def fake(rc=0, out='', err='STATUS: sent:plain received:no window:700'):
    return lambda tool, args, timeout: (rc, out, err)


class WhatStopsALine(unittest.TestCase):
    def test_every_refusal_has_its_own_name(self):
        self.assertEqual(ibootconsole.preflight('recovery'), '')
        self.assertEqual(ibootconsole.preflight('absent'), 'not_connected')
        self.assertEqual(ibootconsole.preflight('booted'), 'normal_mode')
        self.assertEqual(ibootconsole.preflight('dfu'), 'dfu_mode')
        self.assertEqual(ibootconsole.preflight('portdfu'), 'dfu_mode')
        self.assertEqual(ibootconsole.preflight('noengine'), 'no_engine')
        self.assertEqual(ibootconsole.preflight('recovery', pid=0x1881), 'kis_mode')

    def test_the_size_limit_is_libirecoverys_own(self):
        self.assertEqual(ibootconsole.LIMIT, 0x100)
        self.assertFalse(ibootconsole.too_long('x' * 255))
        self.assertTrue(ibootconsole.too_long('x' * 256))

    def test_a_blocked_line_never_reaches_the_tool(self):
        called = []
        got = ibootconsole.run('/engine', 'setenv auto-boot true', mode='booted',
                               runner=lambda *a: called.append(a) or (0, '', ''))
        self.assertEqual(got['outcome'], 'blocked')
        self.assertEqual(got['reason'], 'normal_mode')
        self.assertEqual(called, [])


class WhatComesBack(unittest.TestCase):
    def test_the_reply_is_returned_untouched(self):
        got = ibootconsole.run('/engine', 'getenv boot-args', mode='recovery',
                               runner=fake(0, 'boot-args = -v keepsyms=1\n'))
        self.assertEqual(got['outcome'], 'reply')
        self.assertEqual(got['reply'], 'boot-args = -v keepsyms=1\n')

    def test_nothing_in_the_window_is_its_own_outcome_with_the_window_length(self):
        got = ibootconsole.run('/engine', 'bgcolor', drain_ms=900, mode='recovery',
                               runner=fake(0, '', 'STATUS: sent:plain received:no window:900'))
        self.assertEqual(got['outcome'], 'no_reply')
        self.assertEqual(got['drain_ms'], 900)
        self.assertEqual(got['status']['received'], 'no')

    def test_a_session_that_could_not_open_is_not_a_sent_command(self):
        got = ibootconsole.run('/engine', 'bgcolor', mode='recovery',
                               runner=fake(2, '', 'STATUS: open:LIBUSB_ERROR_NOT_FOUND'))
        self.assertEqual(got['outcome'], 'blocked')
        self.assertEqual(got['reason'], 'open_failed')

    def test_a_failed_send_is_reported_as_a_failure(self):
        got = ibootconsole.run('/engine', 'bgcolor', mode='recovery',
                               runner=fake(3, '', 'STATUS: send:USB transfer failed'))
        self.assertEqual(got['outcome'], 'failed')
        self.assertEqual(got['reason'], 'send_failed')

    def test_the_breq_commands_are_named(self):
        for command in ('go', 'bootx', 'reboot', 'memboot', 'reboot now'):
            got = ibootconsole.run('/engine', command, mode='recovery', runner=fake())
            self.assertTrue(got['breq'], command)
        self.assertFalse(ibootconsole.run('/engine', 'setenv a b', mode='recovery', runner=fake())['breq'])

    def test_status_lines_are_read_without_touching_the_reply(self):
        got = ibootconsole.status_lines('STATUS: sent:breq received:yes window:700\nsome other line')
        self.assertEqual(got, {'sent': 'breq', 'received': 'yes', 'window': '700'})
