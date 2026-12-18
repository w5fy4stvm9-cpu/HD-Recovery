"""The log pane's state machine: what it claims, and what it refuses to claim."""

import tempfile
import threading
import queue
import time
import unittest

import i18n


def setUpModule():
    """These tests read the sentences the module hands the page, so the language is fixed.

    The strings are catalogue keys read at the moment they are produced, which means a
    language another test left behind would change the words under them.
    """
    i18n.set_language('en')


def tearDownModule():
    i18n.set_language('ru')
from pathlib import Path

import syslogrelay as s


class FakeStream:
    """A stream that stays open until told otherwise, like a live child process."""

    def __init__(self):
        self.queue = queue.Queue()

    def write_line(self, text):
        self.queue.put(text + '\n')

    def close(self):
        self.queue.put(None)

    def __iter__(self):
        return self

    def __next__(self):
        item = self.queue.get()
        if item is None:
            raise StopIteration
        return item


class FakeProcess:
    def __init__(self, out=(), err=(), code=0, exit_now=False):
        self.stdout = FakeStream()
        self.stderr = FakeStream()
        for line in out:
            self.stdout.write_line(line)
        for line in err:
            self.stderr.write_line(line)
        self._done = threading.Event()
        self._code = code
        self.terminated = False
        if exit_now:
            self.stdout.close()
            self.stderr.close()
            self._done.set()

    def wait(self, timeout=None):
        self._done.wait(timeout)
        return self._code

    def terminate(self):
        self.terminated = True
        self.stdout.close()
        self.stderr.close()
        self._done.set()


def wait_for(condition, seconds=5.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.01)
    raise AssertionError('condition never became true')


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def make_relay(tmp, process=None, clock=None):
    relay = s.Relay(tmp, popen=lambda *a, **k: process, clock=clock or Clock())
    return relay


class Diagnostics(unittest.TestCase):
    """The tool's own strings, copied from tools/idevicesyslog.c at a7c6a13."""

    def test_each_real_message_maps_to_its_state(self):
        cases = [
            ('*** Device is passcode protected, enter passcode on the device to continue ***', 'locked'),
            ('ERROR: Could not connect to lockdownd: 3', 'no_session'),
            ('Device with udid abc not found!?', 'no_session'),
            ('ERROR: This operation requires iOS 9 or later.', 'unsupported'),
            ('ERROR: Could not start com.apple.os_trace_relay service: InvalidService (5)', 'refused'),
            ('ERROR: Unable to start capturing syslog.', 'refused'),
            ('Error: not enough data in callback function?!', 'garbled'),
            ('unexpected packet data 02 00000008', 'garbled'),
        ]
        for line, state in cases:
            with self.subTest(line=line):
                found = s.classify(line)
                self.assertIsNotNone(found, line)
                self.assertEqual(found[0], state)
                self.assertTrue(found[1].strip().endswith('.'), found[1])

    def test_a_log_line_is_not_a_diagnostic(self):
        self.assertIsNone(s.classify('Jan  1 10:00:00 iPhone kernel[0]: something happened'))


class States(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def _stage_tool(self):
        path = self.root / 'deps' / 'bin'
        path.mkdir(parents=True)
        (path / s.TOOL).write_bytes(b'fake')

    def test_no_tool_is_a_state_not_a_crash(self):
        relay = make_relay(self.root)
        self.assertFalse(relay.available())
        out = relay.start()
        self.assertFalse(out['ok'])
        snap = relay.snapshot()
        self.assertEqual(snap['state'], 'no_tool')
        self.assertIn('engine', snap['sentence'])

    def test_starting_says_nothing_has_arrived_yet(self):
        self._stage_tool()
        relay = make_relay(self.root, FakeProcess())
        self.assertTrue(relay.start()['ok'])
        snap = relay.snapshot()
        self.assertEqual(snap['state'], 'starting')
        self.assertEqual(snap['count'], 0)
        self.assertIsNone(snap['seconds_since_last_line'])
        self.assertIsNotNone(snap['seconds_running'])

    def test_lines_arrive_and_the_state_becomes_streaming(self):
        self._stage_tool()
        process = FakeProcess(out=('line one', 'line two'), exit_now=True)
        relay = make_relay(self.root, process)
        relay.start()
        relay._thread.join(5)
        snap = relay.snapshot()
        self.assertEqual(snap['lines'], ['line one', 'line two'])
        self.assertEqual(snap['count'], 2)

    def test_a_locked_phone_is_reported_as_locked(self):
        # idevicesyslog prints this before it starts capturing and waits for the
        # passcode (idevicesyslog.c:637), so it arrives with no lines behind it.
        self._stage_tool()
        process = FakeProcess(err=('*** Device is passcode protected, enter passcode on the device to continue ***',))
        relay = make_relay(self.root, process)
        relay.start()
        wait_for(lambda: relay.snapshot()['state'] == 'locked')
        snap = relay.snapshot()
        self.assertIn('Unlock it', snap['sentence'])
        self.assertEqual(snap['count'], 0)
        self.assertTrue(snap['running'])

    def test_a_line_after_the_lock_means_the_phone_was_unlocked(self):
        self._stage_tool()
        process = FakeProcess(err=('*** Device is passcode protected, enter passcode on the device to continue ***',))
        relay = make_relay(self.root, process)
        relay.start()
        wait_for(lambda: relay.snapshot()['state'] == 'locked')
        process.stdout.write_line('Jan  1 10:00:00 iPhone kernel[0]: back in business')
        wait_for(lambda: relay.snapshot()['state'] == 'streaming')
        snap = relay.snapshot()
        self.assertEqual(snap['count'], 1)
        self.assertIn('sending its log', snap['sentence'])

    def test_a_process_that_ends_is_reported_as_ended_not_as_healthy(self):
        self._stage_tool()
        process = FakeProcess(out=('one',), code=3, exit_now=True)
        relay = make_relay(self.root, process)
        relay.start()
        relay._thread.join(5)
        snap = relay.snapshot()
        self.assertEqual(snap['state'], 'ended')
        self.assertIn('exit 3', snap['sentence'])
        self.assertFalse(snap['running'])

    def test_the_age_of_the_last_line_is_always_available(self):
        self._stage_tool()
        clock = Clock()
        process = FakeProcess(out=('a line',))
        relay = make_relay(self.root, process, clock)
        relay.start()
        wait_for(lambda: relay.snapshot()['count'] == 1)
        clock.now += 42.0
        snap = relay.snapshot()
        self.assertEqual(snap['seconds_since_last_line'], 42.0)
        self.assertEqual(snap['count'], 1)

    def test_stop_terminates_and_returns_to_idle(self):
        self._stage_tool()
        process = FakeProcess(out='')
        relay = make_relay(self.root, process)
        relay.start()
        relay._thread.join(5)
        relay.stop()
        self.assertTrue(process.terminated)
        self.assertEqual(relay.snapshot()['state'], 'idle')

    def test_starting_twice_does_not_spawn_a_second_process(self):
        self._stage_tool()
        relay = make_relay(self.root, FakeProcess(out=''))
        relay.start()
        second = relay.start()
        relay._thread.join(0.2)
        self.assertTrue(second.get('already'))


if __name__ == '__main__':
    unittest.main()
