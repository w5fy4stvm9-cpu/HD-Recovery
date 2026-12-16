"""The timeline records changes, keeps the last mode with its age, and never invents a moment."""
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import core as c
import timeline
from app import Studio


class TestRows(unittest.TestCase):
    def setUp(self):
        self.t = timeline.Timeline()

    def test_the_first_answer_is_a_row_with_no_interval(self):
        row = self.t.observe('dfu', at=100.0)
        self.assertEqual(row['mode'], 'dfu')
        self.assertIsNone(row['gap'], 'nothing was measured before the first answer')
        state = self.t.state(now=101.0)
        self.assertEqual(len(state['rows']), 1)
        self.assertEqual(state['last']['mode'], 'dfu')

    def test_the_same_answer_lengthens_the_row_instead_of_adding_one(self):
        self.t.observe('dfu', at=100.0)
        self.t.observe('dfu', at=102.5)
        self.t.observe('dfu', at=105.0)
        state = self.t.state(now=105.0)
        self.assertEqual(len(state['rows']), 1)
        self.assertEqual(state['rows'][0]['count'], 3)
        self.assertAlmostEqual(state['rows'][0]['held'], 5.0)

    def test_a_change_carries_the_interval_it_was_seen_within(self):
        self.t.observe('dfu', at=100.0)
        row = self.t.observe('recovery', at=102.5)
        self.assertAlmostEqual(row['gap'], 2.5)
        self.assertEqual(row['from'], 'dfu')
        state = self.t.state(now=103.0)
        self.assertEqual([r['mode'] for r in state['rows']], ['dfu', 'recovery'],
                         'the order they happened in, which is how a timeline is read')
        self.assertEqual(state['last']['mode'], 'recovery')

    def test_a_payload_tag_is_part_of_the_state(self):
        """A pwned DFU phone is still DFU on the same PID, but the tag is what changed."""
        self.t.observe('dfu', at=100.0)
        self.t.observe('dfu', pwnd='PWND:[checkm8]', at=102.5)
        rows = self.t.state(now=103.0)['rows']
        self.assertEqual(len(rows), 2)
        self.assertTrue(rows[-1]['pwned'])
        self.assertEqual(rows[-1]['tag'], 'PWND:[checkm8]')

    def test_an_unprepared_engine_is_its_own_mode(self):
        self.assertEqual(self.t.observe('noengine', at=100.0)['mode'], 'noengine')

    def test_a_word_the_engine_never_used_is_recorded_as_unknown(self):
        self.assertEqual(self.t.observe('purple', at=100.0)['mode'], 'unknown')

    def test_old_rows_are_counted_not_dropped_silently(self):
        t = timeline.Timeline(keep=3)
        for i in range(6):
            t.observe('dfu' if i % 2 else 'recovery', at=100.0 + i)
        state = t.state(now=106.0)
        self.assertEqual(len(state['rows']), 3)
        self.assertEqual(state['trimmed'], 3)

    def test_a_clock_that_steps_back_never_makes_a_negative_interval(self):
        self.t.observe('dfu', at=100.0)
        row = self.t.observe('recovery', at=90.0)
        self.assertEqual(row['gap'], 0.0)
        self.assertGreaterEqual(self.t.state(now=90.0)['rows'][-1]['held'], 0.0)


class TestSilence(unittest.TestCase):
    def setUp(self):
        self.t = timeline.Timeline()

    def test_nothing_seen_yet_is_not_answering_and_has_no_last_row(self):
        state = self.t.state(now=100.0)
        self.assertIsNone(state['last'])
        self.assertIsNone(state['silent_for'])
        self.assertFalse(state['answering'])

    def test_a_fresh_answer_counts_as_answering(self):
        self.t.observe('dfu', at=100.0)
        self.assertTrue(self.t.state(now=102.0)['answering'])

    def test_a_silent_probe_is_reported_as_silence_and_the_last_mode_stays(self):
        self.t.observe('dfu', at=100.0)
        self.t.observe('dfu', at=102.5)
        state = self.t.state(now=140.0)
        self.assertFalse(state['answering'], '3 polls of 2.5 s is 7.5 s: 37 s of silence is not live')
        self.assertAlmostEqual(state['silent_for'], 37.5)
        self.assertEqual(state['last']['mode'], 'dfu', 'the last mode we saw is still the last mode')

    def test_the_window_follows_the_measured_interval(self):
        t = timeline.Timeline(silent_polls=3)
        t.observe('dfu', at=100.0)
        t.observe('dfu', at=110.0)          # this machine answers once every 10 s
        self.assertTrue(t.state(now=125.0)['answering'])
        self.assertFalse(t.state(now=145.0)['answering'])

    def test_one_slow_probe_does_not_widen_the_window(self):
        """A single 2-minute stall must not make a 2-minute-old reading look current."""
        t = timeline.Timeline(silent_polls=3)
        for i, at in enumerate((100.0, 102.5, 105.0, 107.5, 227.5, 230.0)):
            t.observe('dfu', at=at)
        self.assertFalse(t.state(now=290.0)['answering'])
        self.assertTrue(t.state(now=234.0)['answering'])


class TestTheWatcherFeedsIt(unittest.TestCase):
    """The rows come from the probe, not from the page, so the watcher is what is driven here."""

    def _studio(self, mode, pwnd=''):
        s = Studio()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        s._paths['engine'] = tmp.name
        engine = Path(tmp.name) / 'deps/bin/irecovery.exe'
        engine.parent.mkdir(parents=True)
        engine.write_bytes(b'MZ')
        return s, patch.object(c, 'attached_state', return_value=(mode, pwnd))

    def test_a_probe_lands_in_the_timeline(self):
        s, patched = self._studio('dfu')
        with patched:
            self.assertEqual(s._watch_tick()['mode'], 'dfu')
        state = s.state()['timeline']
        self.assertEqual(state['last']['mode'], 'dfu')
        self.assertTrue(state['answering'])

    def test_a_change_between_two_probes_is_two_rows(self):
        s, patched = self._studio('dfu')
        with patched:
            s._watch_tick()
        s._watch = None
        with patch.object(c, 'attached_state', return_value=('recovery', '')):
            s._watch_tick()
        rows = s.state()['timeline']['rows']
        self.assertEqual([r['mode'] for r in rows], ['dfu', 'recovery'])
        self.assertIsNotNone(rows[-1]['gap'])

    def test_an_unprepared_engine_records_noengine_not_an_empty_bus(self):
        s = Studio()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        s._paths['engine'] = tmp.name
        with patch.object(c, 'command') as cmd:
            s._watch_tick()
            cmd.assert_not_called()
        self.assertEqual(s.state()['timeline']['last']['mode'], 'noengine')

    def test_a_hidden_window_stops_the_probe_and_the_rows_stop_with_it(self):
        s, patched = self._studio('dfu')
        with patched:
            s._watch_tick()
        s._watch_last_state = time.time() - 60   # nobody has asked for state for a minute
        with patched as p:
            self.assertIsNone(s._watch_tick())
            p.assert_not_called()
        self.assertEqual(len(s.state()['timeline']['rows']), 1)


if __name__ == '__main__':
    unittest.main()
