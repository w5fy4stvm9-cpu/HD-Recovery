"""The DFU stability timer: what it counts, what it refuses to count, and what it will not say.

The card's job is to separate a phone that sits in DFU from one that drops off the bus every
few seconds. These tests hold the three things that make the difference readable rather than
invented: a span is only what two samples bracketed, a probe that read nothing is not a
departure, and time nobody watched is never counted into a span.
"""
import unittest

import dfutimer


def run(samples, start=0.0):
    """Fold a list of (seconds, mode) into one state."""
    state = dfutimer.new()
    for when, mode in samples:
        state = dfutimer.note(state, start + when, mode)
    return state


class StablePhone(unittest.TestCase):
    def test_a_phone_that_stays_puts_no_interruption_on_the_card(self):
        state = run([(second, 'dfu') for second in range(0, 61)])
        view = dfutimer.view(state, now=60.0)
        self.assertTrue(view['in_dfu'])
        self.assertEqual(view['elapsed'], 60.0)
        self.assertEqual(view['interruptions'], 0)
        self.assertEqual(view['spans_seen'], 0)
        self.assertIsNone(view['shortest'])
        self.assertIsNone(view['longest'])

    def test_port_dfu_is_the_same_state_and_not_a_departure(self):
        state = run([(0, 'dfu'), (1, 'portdfu'), (2, 'portdfu'), (3, 'dfu')])
        view = dfutimer.view(state, now=3.0)
        self.assertTrue(view['in_dfu'])
        self.assertEqual(view['interruptions'], 0)
        self.assertEqual(view['elapsed'], 3.0)

    def test_the_elapsed_time_starts_at_the_first_sample_inside_the_session(self):
        state = run([(0, 'absent'), (5, 'dfu'), (6, 'dfu')])
        view = dfutimer.view(state, now=8.0)
        self.assertEqual(view['elapsed'], 3.0)
        self.assertEqual(view['since'], dfutimer._iso(5.0))


class ResettingPhone(unittest.TestCase):
    def test_a_phone_that_leaves_and_returns_is_counted_each_time(self):
        state = run([(0, 'dfu'), (1, 'dfu'), (2, 'absent'), (3, 'dfu'), (4, 'dfu'), (5, 'absent')])
        view = dfutimer.view(state, now=5.0)
        self.assertFalse(view['in_dfu'])
        self.assertEqual(view['interruptions'], 2)
        self.assertEqual(view['spans_seen'], 2)
        self.assertEqual(view['shortest'], 1.0)
        self.assertEqual(view['longest'], 1.0)
        self.assertEqual(view['last_span'], 1.0)

    def test_the_span_is_the_part_two_samples_bracketed(self):
        state = run([(0, 'dfu'), (1, 'dfu'), (2, 'dfu'), (3, 'dfu'), (4, 'absent'),
                     (5, 'dfu'), (6, 'absent'),
                     (7, 'dfu'), (10, 'dfu'), (13, 'dfu'), (14, 'absent')])
        view = dfutimer.view(state, now=14.0)
        self.assertEqual(view['interruptions'], 3)
        # A phone seen in one sample and gone by the next has a span of zero: it was inside DFU
        # for less than the interval between two probes, and the card says that rather than
        # rounding it up to one.
        self.assertEqual(view['shortest'], 0.0)
        self.assertEqual(view['longest'], 6.0)
        self.assertEqual(view['last_span'], 6.0)

    def test_a_mode_the_bootloader_named_is_a_departure_too(self):
        state = run([(0, 'dfu'), (1, 'recovery'), (2, 'dfu')])
        self.assertEqual(dfutimer.view(state, now=2.0)['interruptions'], 1)


class NoEvidence(unittest.TestCase):
    def test_a_probe_that_read_nothing_is_not_a_departure(self):
        state = run([(0, 'dfu'), (1, 'noengine'), (2, 'unknown'), (3, 'dfu')])
        view = dfutimer.view(state, now=3.0)
        self.assertEqual(view['interruptions'], 0)
        self.assertEqual(view['spans_seen'], 0)
        self.assertEqual(view['elapsed'], 3.0)

    def test_a_phone_that_was_never_in_dfu_has_no_interruption(self):
        state = run([(0, 'absent'), (1, 'booted'), (2, 'absent')])
        view = dfutimer.view(state, now=2.0)
        self.assertFalse(view['in_dfu'])
        self.assertEqual(view['interruptions'], 0)
        self.assertEqual(view['elapsed'], 0.0)


class UnwatchedTime(unittest.TestCase):
    def test_a_gap_in_the_recording_is_not_counted_into_a_span(self):
        state = run([(0, 'dfu'), (1, 'dfu'), (40, 'dfu')])
        view = dfutimer.view(state, now=41.0)
        self.assertEqual(view['gaps'], 1)
        self.assertEqual(view['interruptions'], 0)
        self.assertEqual(view['spans_seen'], 0)
        # The span restarts at the first sample after the gap: the part before it has no
        # observed end, so it is not offered as a span.
        self.assertEqual(view['elapsed'], 1.0)
        self.assertTrue(view['gap_at'])

    def test_a_stale_reading_stops_the_clock_instead_of_counting_on(self):
        state = run([(0, 'dfu'), (1, 'dfu'), (5, 'dfu')])
        view = dfutimer.view(state, now=120.0)
        self.assertTrue(view['stale'])
        self.assertEqual(view['elapsed'], 5.0)

    def test_the_clock_never_runs_backwards(self):
        state = run([(10, 'dfu')])
        self.assertEqual(dfutimer.view(state, now=4.0)['elapsed'], 0.0)


class Rate(unittest.TestCase):
    def test_the_card_can_say_how_often_the_probe_ran(self):
        state = run([(0, 'dfu'), (1, 'dfu'), (2, 'dfu'), (3, 'dfu')])
        self.assertEqual(dfutimer.view(state, now=3.0)['sample_seconds'], 1.0)

    def test_no_samples_means_no_rate_rather_than_zero(self):
        self.assertEqual(dfutimer.view(dfutimer.new(), now=1.0)['sample_seconds'], 0.0)


class NoDiagnosis(unittest.TestCase):
    def test_the_module_names_no_part_and_no_cause(self):
        text = (dfutimer.__doc__ or '') + ' '.join(
            str(value) for value in dfutimer.view(run([(0, 'dfu'), (1, 'absent')]), now=2.0).values())
        for word in ('NAND', 'PMIC', 'Tristar', 'Hydra', 'battery', 'fault'):
            self.assertNotIn(word, text)


if __name__ == '__main__':
    unittest.main()
