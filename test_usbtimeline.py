"""The USB timeline: the moment each event was observed, in order, and nothing it did not read.

The tests here are about the three things the panel promises and a page cannot enforce:
that an event keeps the time it was observed at rather than the time it was drawn, that a
busy window cannot lose one, and that a field the reading did not carry is empty on that
event instead of being carried over from the one before it.
"""
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import core as c
import devicestate
import usbtimeline as u

BASE = datetime(2026, 12, 30, 9, 14, 2, 417000)


def at(ms):
    return BASE + timedelta(milliseconds=ms)


def dfu_reading(**over):
    reading = {'mode': 'dfu', 'pwnd': '',
               'output': ('CPID: 0x8015\r\nCPRV: 0x11\r\nBDID: 0x0C\r\n'
                          'ECID: 0x0016691126F0802E\r\nIBFL: 0x3C\r\n'
                          'SRTG: [iBoot-6723.0.0]\r\nPRODUCT: iPhone13,2\r\n'
                          'MODEL: d53gAP\r\nSRNM: [CPID:8015 ECID:0016691126F0802E]\r\n'
                          'MODE: DFU\r\n')}
    reading.update(over)
    return reading


class Order(unittest.TestCase):
    def test_every_event_is_kept_and_numbered_in_the_order_it_arrived(self):
        timeline = u.Timeline()
        timeline.start()
        writers = [threading.Thread(target=lambda: [timeline.connect() for _ in range(50)])
                   for _ in range(4)]
        for writer in writers:
            writer.start()
        for writer in writers:
            writer.join()
        events = timeline.snapshot()
        self.assertEqual(len(events), 200)
        self.assertEqual([event['seq'] for event in events], list(range(1, 201)))

    def test_a_page_that_is_drawing_does_not_delay_or_lose_an_event(self):
        """The reader holds the list while a writer is appending: nothing is dropped."""
        timeline = u.Timeline()
        timeline.start()
        drawn = []
        done = threading.Event()

        def writer():
            for index in range(200):
                timeline.connect(pid='0x%04X' % index)
            done.set()

        def reader():
            while not done.is_set():
                drawn.append(len(timeline.snapshot()))

        thread = threading.Thread(target=writer)
        drawing = threading.Thread(target=reader)
        drawing.start()
        thread.start()
        thread.join()
        drawing.join()
        self.assertEqual(len(timeline.snapshot()), 200)
        self.assertEqual(drawn, sorted(drawn), 'the list shrank while the page was reading it')

    def test_the_list_is_bounded_and_the_newest_survives(self):
        timeline = u.Timeline(limit=10)
        timeline.start()
        for index in range(25):
            timeline.connect(pid=str(index))
        events = timeline.snapshot()
        self.assertEqual(len(events), 10)
        self.assertEqual(events[-1]['pid'], '24')
        self.assertEqual(events[-1]['seq'], 25)


class Stamps(unittest.TestCase):
    def test_the_time_is_the_one_the_event_was_observed_at_not_the_one_it_was_drawn_at(self):
        timeline = u.Timeline()
        timeline.start()
        timeline.connect(at=at(0))
        time.sleep(0.05)
        timeline.note_mode(mode='dfu', word='DFU', at=at(285))
        time.sleep(0.05)
        events = timeline.snapshot()
        self.assertEqual(events[0]['at'], '2026-12-30T09:14:02.417')
        self.assertEqual(events[1]['at'], '2026-12-30T09:14:02.702')

    def test_a_gap_is_the_difference_between_the_two_observation_times(self):
        timeline = u.Timeline()
        timeline.start()
        timeline.connect(at=at(0))
        timeline.note_mode(mode='dfu', at=at(285))
        timeline.disconnect(at=at(2434))
        events = timeline.snapshot()
        self.assertEqual(events[1]['after_ms'], 285)
        self.assertEqual(events[2]['after_ms'], 2149)

    def test_a_disconnect_carries_how_long_the_device_was_there(self):
        timeline = u.Timeline()
        timeline.start()
        timeline.connect(at=at(0))
        timeline.note_mode(mode='dfu', at=at(285))
        timeline.disconnect(at=at(2434))
        self.assertEqual(timeline.snapshot()[-1]['held_ms'], 2434)

    def test_a_disconnect_with_no_connect_before_it_has_no_duration(self):
        """Recording started with the phone already on the cable: the length is not invented."""
        timeline = u.Timeline()
        timeline.start()
        timeline.disconnect(at=at(500))
        self.assertIsNone(timeline.snapshot()[-1]['held_ms'])


class WhatWasRead(unittest.TestCase):
    def setUp(self):
        self.timeline = u.Timeline()
        self.timeline.start()

    def test_a_connection_says_the_mode_was_not_read_rather_than_a_mode(self):
        event = self.timeline.connect(at=at(0), pid='0x1281')
        self.assertEqual(event['kind'], 'connect')
        self.assertEqual(event['mode'], '')
        self.assertEqual(event['mode_state'], u.NOT_READ)
        self.assertEqual(event['pid'], '0x1281')

    def test_the_pid_is_never_turned_into_a_mode(self):
        """0x1281 is the DFU/recovery product id, and it stays a pid: the mode is a word."""
        self.timeline.connect(at=at(0), pid='0x1281')
        self.timeline.note_reading({'mode': '', 'output': '', 'error': 'timeout'}, at=at(300))
        events = self.timeline.snapshot()
        self.assertEqual(events[-1]['kind'], 'mode')
        self.assertEqual(events[-1]['mode'], '')
        self.assertEqual(events[-1]['mode_state'], u.NOT_DETERMINED)

    def test_an_identifier_is_not_carried_over_from_the_event_before_it(self):
        self.timeline.note_mode(mode='dfu', word='DFU', cpid='0x8015',
                                ecid='0x0016691126F0802E', at=at(0))
        self.timeline.note_mode(mode='recovery', word='Recovery', at=at(900))
        events = self.timeline.snapshot()
        self.assertEqual(events[0]['ecid'], '0x0016691126F0802E')
        self.assertEqual(events[1]['ecid'], '')
        self.assertEqual(events[1]['cpid'], '')
        self.assertEqual(events[1]['ids_state'], u.NOT_READ)

    def test_a_mode_that_could_not_be_read_says_so_and_keeps_no_identifiers(self):
        self.timeline.connect(at=at(0))
        self.timeline.note_reading({'mode': 'absent', 'output': ''}, at=at(400))
        row = self.timeline.snapshot()[-1]
        self.assertEqual(row['mode_state'], u.NOT_DETERMINED)
        self.assertEqual(row['mode'], '')
        self.assertEqual(row['ids_state'], u.NOT_READ)

    def test_the_same_mode_twice_is_one_row(self):
        for moment in (0, 2500, 5000):
            self.timeline.note_mode(mode='dfu', word='DFU', at=at(moment))
        self.assertEqual(len(self.timeline.snapshot()), 1)

    def test_a_mode_after_a_new_connection_is_always_written(self):
        self.timeline.note_mode(mode='dfu', at=at(0))
        self.timeline.connect(at=at(100))
        self.timeline.note_mode(mode='dfu', at=at(250))
        self.assertEqual([row['kind'] for row in self.timeline.snapshot()],
                         ['mode', 'connect', 'mode'])

    def test_a_read_that_comes_back_after_the_device_left_is_dropped(self):
        generation = self.timeline.generation()
        self.timeline.connect(at=at(0))
        self.timeline.disconnect(at=at(50))
        self.timeline.note_reading(dpu(), gen=generation, at=at(400))
        self.assertEqual([row['kind'] for row in self.timeline.snapshot()], ['connect', 'disconnect'])

    def test_a_reading_is_parsed_by_the_reader_the_device_card_shows(self):
        self.timeline.note_reading(dfu_reading(), at=at(285))
        row = self.timeline.snapshot()[-1]
        self.assertEqual(row['mode'], 'dfu')
        self.assertEqual(row['mode_word'], 'DFU')
        self.assertEqual(row['cpid'], '0x8015')
        self.assertEqual(row['ecid'], '0x0016691126F0802E')
        self.assertEqual(row['ids_state'], u.READ)

    def test_a_phone_in_normal_mode_is_named_without_inventing_its_identifiers(self):
        fields = u.reading_fields({'mode': 'booted', 'output': ''})
        self.assertEqual(fields['mode'], 'booted')
        self.assertEqual(fields['mode_state'], u.READ)
        self.assertEqual(fields['cpid'], '')
        self.assertEqual(fields['ecid'], '')

    def test_nothing_read_is_not_a_mode(self):
        self.assertEqual(u.reading_fields({'mode': 'noengine', 'output': ''})['mode_state'],
                         u.NOT_DETERMINED)
        self.assertEqual(u.reading_fields({'mode': 'absent', 'output': ''})['mode_state'],
                         u.NOT_DETERMINED)

    def test_the_word_the_bootloader_printed_is_kept_beside_the_name(self):
        fields = u.reading_fields(dfu_reading())
        self.assertEqual((fields['mode'], fields['mode_word']), ('dfu', 'DFU'))
        self.assertTrue(devicestate.MODE_KEYS.get(fields['mode']))


class TheProbeAsTheSource(unittest.TestCase):
    def test_the_probe_supplies_presence_when_the_bus_is_silent(self):
        timeline = u.Timeline()
        timeline.start()
        timeline.note_probe('dfu', at=at(0))
        timeline.note_probe('dfu', at=at(2500))
        timeline.note_probe('absent', at=at(5000))
        self.assertEqual([row['kind'] for row in timeline.snapshot()],
                         ['connect', 'mode', 'disconnect'])
        self.assertTrue(all(row['source'] == 'probe' for row in timeline.snapshot()))

    def test_no_engine_is_not_a_phone_that_left(self):
        timeline = u.Timeline()
        timeline.start()
        timeline.note_probe('dfu', at=at(0))
        timeline.note_probe('noengine', at=at(2500))
        self.assertEqual([row['kind'] for row in timeline.snapshot()], ['connect', 'mode'])

    def test_a_probe_that_finds_nothing_does_not_write_a_disconnect_over_the_bus(self):
        timeline = u.Timeline()
        timeline.set_bus(True)
        timeline.start()
        timeline.connect(at=at(0))
        timeline.note_probe('absent', at=at(1200))
        self.assertEqual([row['kind'] for row in timeline.snapshot()], ['connect'])

    def test_the_probe_still_names_the_mode_while_the_bus_owns_presence(self):
        timeline = u.Timeline()
        timeline.set_bus(True)
        timeline.start()
        timeline.connect(at=at(0))
        timeline.note_probe('recovery', at=at(1200))
        rows = timeline.snapshot()
        self.assertEqual(rows[-1]['kind'], 'mode')
        self.assertEqual(rows[-1]['mode'], 'recovery')

    def test_nothing_is_written_before_recording_starts(self):
        timeline = u.Timeline()
        timeline.note_probe('dfu', at=at(0))
        timeline.connect(at=at(10))
        self.assertEqual(timeline.snapshot(), [])


class Clearing(unittest.TestCase):
    def test_clearing_forgets_the_device_so_the_next_connection_is_written(self):
        timeline = u.Timeline()
        timeline.start()
        timeline.connect(at=at(0))
        timeline.note_mode(mode='dfu', at=at(200))
        timeline.clear()
        timeline.connect(at=at(400))
        rows = timeline.snapshot()
        self.assertEqual([row['kind'] for row in rows], ['connect'])
        self.assertEqual(rows[0]['seq'], 1)


class ThePanel(unittest.TestCase):
    def test_the_page_is_sent_the_source_that_stamped_the_times(self):
        timeline = u.Timeline()
        timeline.start()
        timeline.connect(at=at(0))
        panel = timeline.panel(source='probe', reason='not-windows')
        self.assertTrue(panel['running'])
        self.assertEqual(panel['source'], 'probe')
        self.assertEqual(panel['reason'], 'not-windows')
        self.assertEqual(panel['count'], 1)
        self.assertEqual(len(panel['events']), 1)

    def test_the_revision_moves_on_every_write_and_not_on_a_read(self):
        timeline = u.Timeline()
        timeline.start()
        first = timeline.panel()['revision']
        timeline.snapshot()
        self.assertEqual(timeline.panel()['revision'], first)
        timeline.connect(at=at(0))
        self.assertGreater(timeline.panel()['revision'], first)

    def test_the_page_gets_the_newest_events_and_the_count_of_them_all(self):
        timeline = u.Timeline()
        timeline.start()
        for index in range(u.PANEL_EVENTS + 20):
            timeline.connect(pid=str(index))
        panel = timeline.panel()
        self.assertEqual(panel['count'], u.PANEL_EVENTS + 20)
        self.assertEqual(len(panel['events']), u.PANEL_EVENTS)
        self.assertEqual(panel['events'][-1]['pid'], str(u.PANEL_EVENTS + 19))


class TheExport(unittest.TestCase):
    def test_the_file_carries_the_clock_it_was_taken_on_and_one_line_per_event(self):
        timeline = u.Timeline()
        timeline.start()
        timeline.connect(at=at(0), pid='0x1281')
        timeline.note_mode(mode='dfu', word='DFU', cpid='0x8015', ecid='0x0016691126F0802E',
                           at=at(285))
        timeline.disconnect(at=at(2434))
        text = u.text(timeline.snapshot(), when=at(3000))
        lines = [line for line in text.splitlines() if line.strip()]
        self.assertIn('2026-12-30T09:14:05.417', lines[1])
        self.assertIn('2026-12-30T09:14:02.417', lines[2])
        self.assertIn('PID 0x1281', lines[2])
        self.assertIn('0x0016691126F0802E', lines[3])
        self.assertIn('2.4', lines[4])

    def test_an_identifier_that_was_not_read_is_a_word_in_the_file_not_a_blank(self):
        timeline = u.Timeline()
        timeline.start()
        timeline.note_mode(mode='recovery', word='Recovery', at=at(0))
        text = u.text(timeline.snapshot(), t=lambda value, **fields: value.format(**fields)
                      if fields else value)
        self.assertIn('CPID не прочитано', text)
        self.assertIn('ECID не прочитано', text)


class TheWatcher(unittest.TestCase):
    class Bus:
        def __init__(self, on_event):
            self.on_event = on_event
            self.started = False
            self.stopped = False

        def start(self):
            self.started = True
            return True, ''

        def stop(self):
            self.stopped = True

        def arrival(self, path='/usb#vid_05ac&pid_1281#x', when=BASE.timestamp()):
            self.on_event('arrival', path, when)

        def removal(self, when=(BASE + timedelta(milliseconds=2434)).timestamp()):
            self.on_event('removal', '', when)

    def watch(self, reading=None):
        timeline = u.Timeline()
        readings = []

        def read():
            readings.append(time.time())
            return reading if reading is not None else dfu_reading()

        watcher = u.Watcher(timeline, read, changes=self.Bus)
        status = watcher.start()
        return timeline, watcher, status, readings

    def test_without_the_bus_the_panel_says_the_probe_is_the_source(self):
        """No injected source: on a machine where the bus notification is not available, the
        status says which clock the times are being taken on rather than pretending."""
        timeline = u.Timeline()
        watcher = u.Watcher(timeline, lambda: dfu_reading())
        try:
            status = watcher.start()
            if status['source'] == 'probe':
                self.assertTrue(status['reason'])
            self.assertTrue(status['running'])
            self.assertTrue(timeline.running())
        finally:
            watcher.stop()

    def test_an_arrival_is_written_down_and_then_read(self):
        timeline, watcher, _, readings = self.watch()
        try:
            watcher._changes.arrival()
            for _ in range(200):
                if len(timeline.snapshot()) >= 2:
                    break
                time.sleep(0.01)
            rows = timeline.snapshot()
            self.assertEqual([row['kind'] for row in rows][-2:], ['connect', 'mode'])
            self.assertEqual(rows[-1]['mode'], 'dfu')
            self.assertEqual(rows[-2]['kind'], 'connect')
            self.assertEqual(rows[-2]['pid'], '0x1281')
            self.assertTrue(readings)
        finally:
            watcher.stop()

    def test_a_removal_is_written_down_with_the_moment_it_arrived(self):
        timeline, watcher, _, _ = self.watch()
        try:
            watcher._changes.arrival()
            time.sleep(0.05)
            watcher._changes.removal()
            time.sleep(0.05)
            row = timeline.snapshot()[-1]
            self.assertEqual(row['kind'], 'disconnect')
            self.assertEqual(row['at'], u.stamp(datetime.fromtimestamp(
                (BASE + timedelta(milliseconds=2434)).timestamp())))
        finally:
            watcher.stop()

    def test_stopping_ends_both_threads_and_the_bus_source(self):
        timeline, watcher, _, _ = self.watch()
        bus = watcher._changes
        watcher.stop()
        self.assertTrue(bus.stopped)
        self.assertFalse(timeline.running())
        self.assertFalse(watcher.running())


class NormalModeIdentity(unittest.TestCase):
    """A booted phone prints nothing through irecovery: its identity comes from lockdown.

    The row used to say "not read" for a phone whose ECID the card beside it was showing, which
    is the panel reporting less than the phone offered. These hold both halves: what is filled
    when the reader answers, and what stays unread when it does not.
    """

    def test_the_normal_reader_fills_cpid_and_ecid(self):
        fields = u.reading_fields({'mode': 'booted', 'output': '',
                                   'identity': {'cpid': '33025', 'ecid': '2594561234567890'}})
        self.assertEqual(fields['mode'], 'booted')
        self.assertEqual(fields['mode_state'], u.READ)
        self.assertEqual(fields['cpid'], '33025')
        self.assertEqual(fields['ecid'], '2594561234567890')

    def test_the_value_as_read_is_kept_and_the_hex_is_a_display_form(self):
        """Lockdown answers decimal: the data keeps that, and the page is given the hex."""
        fields = u.reading_fields({'mode': 'booted', 'output': '',
                                   'identity': {'cpid': '33025', 'ecid': '2594561234567890'}})
        self.assertNotIn('0x', fields['ecid'])
        self.assertRegex(fields['ecid'], r'^\d+$')
        self.assertEqual(u.ecid_text(fields['ecid']), '0x000937BD5CBC02D2')
        self.assertEqual(u.chip_id_text(fields['cpid']), '0x8101')

    def test_both_readers_land_on_one_form_for_the_same_number(self):
        decimal = str(0x000E51441A40001E)
        self.assertEqual(u.ecid_text(decimal), '0x000E51441A40001E')
        self.assertEqual(u.ecid_text('0x000E51441A40001E'), '0x000E51441A40001E')
        self.assertEqual(u.ecid_text('000E51441A40001E'), '0x000E51441A40001E')
        self.assertEqual(u.ecid_text(''), '')
        self.assertEqual(u.ecid_text('n/a'), 'n/a')

    def test_a_chip_id_that_is_already_hex_is_left_alone(self):
        self.assertEqual(u.chip_id_text('0x8015'), '0x8015')
        self.assertEqual(u.chip_id_text('unknown'), 'unknown')
        self.assertEqual(u.chip_id_text(''), '')
        self.assertEqual(u.chip_id_text(None), '')

    def test_a_phone_that_answered_nothing_says_the_values_were_not_read(self):
        for identity in ({}, None, {'cpid': '', 'ecid': ''}):
            with self.subTest(identity=identity):
                fields = u.reading_fields({'mode': 'booted', 'output': '', 'identity': identity})
                self.assertEqual(fields['cpid'], '')
                self.assertEqual(fields['ecid'], '')

    def test_a_normal_event_is_written_with_what_that_reading_answered(self):
        timeline = u.Timeline()
        timeline.start()
        timeline.note_reading({'mode': 'booted', 'output': '',
                               'identity': {'cpid': '33025', 'ecid': '2594561234567890'}},
                              at=at(0))
        row = timeline.snapshot()[-1]
        self.assertEqual(row['mode'], 'booted')
        self.assertEqual(row['cpid'], '33025')
        self.assertEqual(row['ecid'], '2594561234567890')
        self.assertEqual(row['cpid_hex'], '0x8101')
        self.assertEqual(row['ecid_hex'], '0x000937BD5CBC02D2')
        self.assertEqual(row['ids_state'], u.READ)

    def test_a_recovery_row_and_a_normal_row_print_the_same_ecid_the_same_way(self):
        """The two readers answer in different forms; the timeline shows one, and keeps both."""
        number = 0x000E51441A40001E
        timeline = u.Timeline()
        timeline.start()
        timeline.note_reading({'mode': 'recovery', 'pwnd': '',
                               'output': 'MODE: Recovery\r\nECID: 0x%016X\r\nCPID: 0x8015\r\n'
                                         % number}, at=at(0))
        timeline.connect(at=at(100))
        timeline.note_reading({'mode': 'booted', 'output': '',
                               'identity': {'cpid': '33025', 'ecid': str(number)}}, at=at(200))
        modes = [row for row in timeline.snapshot() if row['kind'] == 'mode']
        recovery, normal = modes[0], modes[1]
        self.assertEqual(recovery['ecid_hex'], normal['ecid_hex'])
        self.assertEqual(normal['ecid_hex'], '0x000E51441A40001E')
        self.assertEqual(normal['ecid'], str(number), 'the decimal the phone answered is lost')
        self.assertEqual(recovery['ecid'], '0x000E51441A40001E', 'the hex irecovery printed is lost')

    def test_a_normal_event_never_borrows_the_identifiers_of_the_event_before_it(self):
        timeline = u.Timeline()
        timeline.start()
        timeline.note_mode(mode='dfu', word='DFU', cpid='0x8015', ecid='0x0016691126F0802E',
                           at=at(0))
        timeline.note_reading({'mode': 'booted', 'output': '', 'identity': {}}, at=at(100))
        row = timeline.snapshot()[-1]
        self.assertEqual(row['cpid'], '')
        self.assertEqual(row['ecid'], '')
        self.assertEqual(row['ids_state'], u.NOT_READ)

    def test_a_recovery_reading_keeps_the_words_irecovery_printed(self):
        """An identity riding along on a bootloader reading is not used: that text is the source."""
        fields = u.reading_fields({'mode': 'recovery', 'output': dfu_reading()['output'],
                                   'identity': {'cpid': '33025', 'ecid': '9'}})
        self.assertEqual(fields['cpid'], '0x8015')
        self.assertEqual(fields['ecid'], '0x0016691126F0802E')


class TheAppReadsTheNormalIdentity(unittest.TestCase):
    """The reader the app hands the timeline, with the engine and the phone stubbed out."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = c.DATA
        c.DATA = Path(self.tmp.name)
        self.addCleanup(setattr, c, 'DATA', self.data)
        import app as A
        self.app = A
        self.studio = A.Studio()

    def test_a_booted_phone_is_read_through_the_normal_mode_reader(self):
        with patch.object(c, 'attached_reading',
                          return_value={'mode': 'booted', 'pwnd': '', 'output': ''}), \
             patch.object(self.app.x, 'device_details',
                          return_value={'fields': {'chip_id': '33025',
                                                   'ecid': '2594561234567890'}}):
            reading = self.studio._usb_read()
        self.assertEqual(reading['identity'], {'cpid': '33025', 'ecid': '2594561234567890'})

    def test_a_locked_phone_leaves_the_identity_empty_rather_than_guessing(self):
        def locked(*_args, **_kwargs):
            raise ValueError('locked')

        with patch.object(c, 'attached_reading',
                          return_value={'mode': 'booted', 'pwnd': '', 'output': ''}), \
             patch.object(self.app.x, 'device_details', side_effect=locked):
            reading = self.studio._usb_read()
        self.assertEqual(reading['identity'], {})

    def test_a_phone_in_a_bootloader_mode_is_not_asked_for_its_identity(self):
        with patch.object(c, 'attached_reading',
                          return_value={'mode': 'dfu', 'pwnd': '', 'output': 'MODE: DFU\n'}), \
             patch.object(self.app.x, 'device_details') as details:
            reading = self.studio._usb_read()
        self.assertNotIn('identity', reading)
        details.assert_not_called()


def dpu():
    return dfu_reading()


if __name__ == '__main__':
    unittest.main()
