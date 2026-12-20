"""The sketch's protocol, followed line for line: what it prints, and how a run ends."""
import unittest
from unittest import mock

import arduino_a5 as a


class FakeClock:
    def __init__(self, step=0.05):
        self.now = 0.0
        self.step = step

    def __call__(self):
        self.now += self.step
        return self.now


class FakeLink:
    """A board that prints a fixed list of lines, one read at a time."""

    def __init__(self, lines=(), chunk_size=64):
        self.name = 'COM7'
        self.lines = list(lines)
        self.chunk_size = chunk_size
        self.sent = b''
        self.closed = False
        self.opened = False
        self._buffer = ''

    def open(self):
        self.opened = True
        return self

    def write(self, data):
        self.sent += bytes(data)
        return len(data)

    def read(self, size=4096):
        if not self._buffer and self.lines:
            self._buffer = '\n'.join(self.lines) + '\n'
            self.lines = []
        chunk, self._buffer = self._buffer[:size], self._buffer[size:]
        return chunk.encode('ascii')

    def close(self):
        self.closed = True


HAPPY = [
    a.WAIT_LINE, 'ipad3', 'A5_8945', '3', '2', '1',
    '1. heap feng-shui', 'Stall status: 0',
    '2. set global state', 'OUT pre-packet: 0', '    data: 0',
    '3. heap occupation', 'overwrite sending ...', 'payload sending ...',
    a.THANKS_LINE, a.DONE_LINE,
]

# The same run with the OUT codes the sketch prints and does not check: two in the overwrite
# stage, four in the payload stage, and one of them non-zero. `Done!` still comes at the end.
REFUSED = [
    a.WAIT_LINE, 'ipad3', 'A5_8945', '3', '2', '1',
    '1. heap feng-shui', 'Stall status: 0',
    '2. set global state', 'OUT pre-packet: 0', '    data: 0',
    '3. heap occupation', 'overwrite sending ...',
    '    SETUP: 0', '    OUT (pre packet): 0', '    OUT: 0',
    'payload sending ...',
    '    SETUP: 0', '    OUT (pre packet): 0',
    '    OUT: 0', '    OUT: 1F', '    OUT: 0',
    a.THANKS_LINE, a.DONE_LINE,
]


class TestModels(unittest.TestCase):
    def test_the_five_strings_are_the_sketchs_own(self):
        self.assertEqual(sorted(model['send'] for model in a.MODELS),
                         sorted(['iphone4s', 'ipad2', 'ipad3', 'ipad mini1', 'ipod 5th gen']))

    def test_each_model_selects_the_cpid_the_sketch_sets(self):
        by_send = {model['send']: model['cpid'] for model in a.MODELS}
        self.assertEqual(by_send['iphone4s'], 'A5_8940')
        self.assertEqual(by_send['ipad2'], 'A5_8940')
        self.assertEqual(by_send['ipad3'], 'A5_8945')
        self.assertEqual(by_send['ipad mini1'], 'A5_8942')
        self.assertEqual(by_send['ipod 5th gen'], 'A5_8942')

    def test_the_name_goes_out_with_no_terminator(self):
        # Stream::readString() keeps every byte it read, so a newline would match nothing.
        self.assertEqual(a.command('ipad3'), b'ipad3')
        self.assertNotIn(b'\n', a.command('ipad3'))
        self.assertNotIn(b'\r', a.command('ipad3'))
        self.assertEqual(a.command('ipadmini1'), b'ipad mini1')

    def test_an_unknown_model_sends_nothing(self):
        self.assertEqual(a.command('ipad9'), b'')


class TestTracker(unittest.TestCase):
    def test_every_stage_the_sketch_prints_becomes_a_step(self):
        tracker = a.Tracker('ipad3')
        for line in HAPPY:
            tracker.feed(line, now=1.0)
        keys = [step['key'] for step in tracker.steps]
        for expected in ('handshake', 'model', 'cpid', 'reset', 'stage1', 'stage2',
                         'stage3', 'overwrite', 'payload', 'thanks', 'done'):
            self.assertIn(expected, keys)
        self.assertEqual(tracker.verdict, 'done')
        self.assertEqual(tracker.cpid, 'A5_8945')

    def test_a_cpid_that_is_not_the_models_own_is_flagged_not_accepted(self):
        tracker = a.Tracker('ipad3')
        step = tracker.feed('A5_8940', now=1.0)
        self.assertEqual(step['level'], 'warn')
        self.assertEqual(step['params']['expected'], 'A5_8945')

    def test_sending_error_is_a_failure_even_if_done_arrives_after_it(self):
        tracker = a.Tracker('ipad2')
        tracker.feed(a.ERROR_LINE, now=1.0)
        tracker.feed(a.DONE_LINE, now=2.0)
        self.assertEqual(tracker.verdict, 'sending-error')

    def test_a_non_apple_device_is_named_with_its_ids(self):
        tracker = a.Tracker('ipad2')
        step = tracker.feed('Non Apple DFU found (vendorId: 1234, productId: 5678)', now=1.0)
        self.assertEqual(step['key'], 'non-apple-dfu')
        self.assertEqual(step['params']['ids'], 'vendorId: 1234, productId: 5678')
        self.assertEqual(tracker.verdict, 'non-apple-dfu')

    def test_a_line_the_sketch_never_prints_changes_nothing(self):
        tracker = a.Tracker('ipad2')
        self.assertIsNone(tracker.feed('hello from another sketch', now=1.0))
        self.assertEqual(tracker.verdict, '')
        self.assertEqual(tracker.details, ['hello from another sketch'])

    def test_a_done_after_a_refused_packet_is_not_a_pwn(self):
        """The payload loop prints every OUT code and never reads it, so `Done!` alone is not one."""
        tracker = a.Tracker('ipad3')
        for line in REFUSED:
            tracker.feed(line, now=1.0)
        self.assertEqual(tracker.verdict, 'done-unconfirmed')
        status = [step for step in tracker.steps if step['key'] == 'payload-status']
        self.assertEqual(len(status), 1)
        self.assertEqual(status[0]['level'], 'warn')
        self.assertEqual(status[0]['params'], {'bad': '1', 'total': '4'})

    def test_a_done_with_every_packet_accepted_is_done(self):
        tracker = a.Tracker('ipad3')
        for line in HAPPY:
            tracker.feed(line, now=1.0)
        self.assertEqual(tracker.verdict, 'done')
        self.assertEqual([step for step in tracker.steps if step['key'] == 'payload-status'], [])

    def test_an_out_code_outside_the_payload_stages_is_not_counted(self):
        # `    OUT: 1` before any stage line is chatter from some other sketch, not this transfer.
        tracker = a.Tracker('ipad3')
        tracker.feed('    OUT: 1', now=1.0)
        self.assertEqual(tracker.status_total, 0)
        self.assertEqual(tracker.verdict, '')

    def test_a_run_that_stops_after_a_refused_packet_still_names_it(self):
        tracker = a.Tracker('ipad3')
        for line in REFUSED[:21]:
            tracker.feed(line, now=1.0)
        tracker.ended('silent-after-handshake')
        self.assertEqual(tracker.verdict, 'silent-after-handshake')
        self.assertEqual([step['key'] for step in tracker.steps].count('payload-status'), 1)


class TestRun(unittest.TestCase):
    def run_board(self, lines, **kwargs):
        link = FakeLink(lines)
        events = []
        result = a.run('COM7', kwargs.pop('model', 'ipad3'), link=link,
                       on_event=lambda kind, payload: events.append((kind, payload)),
                       clock=kwargs.pop('clock', FakeClock()), sleep=lambda seconds: None, **kwargs)
        return result, link, events

    def test_a_full_run_ends_done_and_writes_the_model_once(self):
        result, link, events = self.run_board(HAPPY)
        self.assertTrue(result['ok'])
        self.assertEqual(result['verdict'], 'done')
        self.assertEqual(link.sent, b'ipad3')
        self.assertTrue(link.closed)
        self.assertIn(('sent', {'bytes': 'ipad3'}), events)

    def test_a_board_that_never_answers_is_named_as_such_rather_than_hanging(self):
        result, link, _events = self.run_board([])
        self.assertFalse(result['ok'])
        self.assertEqual(result['verdict'], 'no-reply')
        self.assertTrue(link.closed)

    def test_a_board_that_stops_mid_run_says_it_stopped(self):
        clock = FakeClock(step=1.0)
        result, _link, _events = self.run_board(HAPPY[:7], clock=clock)
        self.assertEqual(result['verdict'], 'silent-after-handshake')

    def test_cancelling_stops_the_run_and_says_so(self):
        result, link, _events = self.run_board(HAPPY[:7], should_stop=lambda: True)
        self.assertEqual(result['verdict'], 'cancelled')
        self.assertTrue(link.closed)

    def test_a_busy_port_is_reported_with_its_own_reason(self):
        # The real path opens through Link; the reason travels through PortError untouched.
        import serialport
        with mock.patch.object(a.Link, 'open', side_effect=serialport.PortError('port_busy', 'COM7', 5)):
            result = a.run('COM7', 'ipad3', clock=FakeClock(), sleep=lambda s: None)
        self.assertFalse(result['ok'])
        self.assertEqual(result['verdict'], 'port_busy')

    def test_an_unknown_model_never_opens_the_port(self):
        result, link, _events = self.run_board(HAPPY, model='ipad9')
        self.assertEqual(result['verdict'], 'bad-model')
        self.assertEqual(link.sent, b'')
        self.assertFalse(link.opened)

    def test_a_run_with_a_refused_packet_is_not_reported_as_success(self):
        result, _link, _events = self.run_board(REFUSED)
        self.assertFalse(result['ok'])
        self.assertEqual(result['verdict'], 'done-unconfirmed')
        self.assertIn('payload-status', [step['key'] for step in result['steps']])


if __name__ == '__main__':
    unittest.main()


class TestTheStudio(unittest.TestCase):
    """The window's side: it refuses an empty port or model, and it reports what the run said."""

    def setUp(self):
        import tempfile
        from pathlib import Path
        import core as c
        import app as A
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        c.DATA = Path(self.tmp.name)
        self.studio = A.Studio()

    def test_an_empty_port_or_model_is_refused_before_anything_opens(self):
        self.assertFalse(self.studio.arduino_start('', 'ipad3')['ok'])
        self.assertFalse(self.studio.arduino_start('COM7', 'ipad9')['ok'])
        self.assertEqual(self.studio.arduino_state()['state'], 'idle')

    def test_a_finished_run_is_readable_from_the_state(self):
        link = FakeLink(HAPPY)
        self.studio._arduino = {'state': 'running', 'port': 'COM7', 'model': 'ipad3',
                                'steps': [], 'log': [], 'verdict': '', 'sent': ''}
        with mock.patch.object(a, 'Link', lambda name, baud=9600: link):
            self.studio._arduino_worker('COM7', 'ipad3')
        state = self.studio.arduino_state()
        self.assertEqual(state['state'], 'done')
        self.assertEqual(state['verdict'], 'done')
        self.assertEqual(state['cpid'], 'A5_8945')
        self.assertTrue(any(step['key'] == 'done' for step in state['steps']))

    def test_the_port_list_and_models_come_from_one_call(self):
        with mock.patch.object(a, 'ports', lambda: [{'name': 'COM7', 'label': 'Arduino Uno'}]):
            answer = self.studio.arduino_ports()
        self.assertEqual(answer['ports'][0]['name'], 'COM7')
        self.assertEqual(len(answer['models']), 5)
        self.assertEqual([chip['key'] for chip in answer['chips']], ['a5', 'a12', 'a12x', 'a12z', 'a13'])
        self.assertEqual(answer['chip'], 'a5')
        self.assertEqual(answer['baud'], 9600)

    def test_a_chip_this_sketch_cannot_pwn_is_refused_before_anything_opens(self):
        for key in ('a12', 'a12x', 'a12z', 'a13'):
            answer = self.studio.arduino_start('COM7', 'ipad3', 'arduino', key)
            self.assertFalse(answer['ok'], key)
            self.assertIn(a.BY_CHIP[key]['label'], answer['error'], key)
            self.assertIn('A11', answer['error'], key)
        self.assertEqual(self.studio.arduino_state()['state'], 'idle')

    def test_the_same_chip_is_not_refused_when_a_pico_is_the_board(self):
        with mock.patch.object(type(self.studio), '_pico_worker', lambda *args: None):
            answer = self.studio.arduino_start('COM7', 'ipad3', 'pico2', 'a13')
        self.assertTrue(answer['ok'], answer)
        self.assertEqual(self.studio.arduino_state()['chip'], 'a13')

    def test_a5_still_starts_the_sketch_as_before(self):
        with mock.patch.object(type(self.studio), '_arduino_worker', lambda *args: None):
            answer = self.studio.arduino_start('COM7', 'ipad3', 'arduino', 'a5')
        self.assertTrue(answer['ok'], answer)
        self.assertEqual(self.studio.arduino_state()['chip'], 'a5')


class TestChips(unittest.TestCase):
    """The chip list: the five he named, and the one this board can actually pwn."""

    def test_the_five_chips_are_the_ones_he_named_and_in_his_order(self):
        self.assertEqual([chip['key'] for chip in a.CHIPS], ['a5', 'a12', 'a12x', 'a12z', 'a13'])
        self.assertEqual([chip['label'] for chip in a.CHIPS], ['A5', 'A12', 'A12X', 'A12Z', 'A13'])

    def test_each_chip_carries_the_cpid_the_chip_table_gives_it(self):
        # theapplewiki CHIP tag table, the same source chip_names.json cites for 0x8020 and 0x8030.
        by_key = {chip['key']: chip['cpids'] for chip in a.CHIPS}
        self.assertEqual(by_key['a5'], '0x8940 / 0x8942 / 0x8945')
        self.assertEqual(by_key['a12'], '0x8020')
        self.assertEqual(by_key['a12x'], '0x8027')
        self.assertEqual(by_key['a12z'], '0x8027')
        self.assertEqual(by_key['a13'], '0x8030')

    def test_only_a5_is_marked_as_this_sketchs_own(self):
        self.assertEqual([chip['key'] for chip in a.CHIPS if chip['sketch']], ['a5'])

    def test_every_other_chip_says_where_checkm8_stops_and_what_the_route_is(self):
        for chip in a.CHIPS:
            if chip['sketch']:
                continue
            self.assertIn('A11', chip['note'], chip['key'])
            self.assertIn(chip['label'], chip['note'], chip['key'])
            self.assertIn('usbliter8', chip['note'], chip['key'])
        self.assertIn('T8030', a.BY_CHIP['a13']['note'])
        self.assertIn('usbliter8_A12X-A12Z', a.BY_CHIP['a12x']['note'])
        self.assertIn('usbliter8_A12X-A12Z', a.BY_CHIP['a12z']['note'])

    def test_every_chip_sentence_is_in_the_catalogue_in_every_language(self):
        import json
        import core as c
        catalog = json.loads((c.BASE / 'translations.json').read_text(encoding='utf-8'))
        codes = [entry['code'] for entry in catalog['languages']
                 if entry['code'] != catalog['source_language']]
        for chip in a.CHIPS:
            values = catalog['strings'].get(chip['note'])
            self.assertIsNotNone(values, chip['note'][:60])
            for code in codes:
                self.assertTrue(str(values.get(code, '')).strip(), f'{chip["key"]}: {code}')

    def test_a_key_that_is_not_a_chip_falls_back_to_a5(self):
        self.assertEqual(a.chip('a13')['label'], 'A13')
        self.assertEqual(a.chip('')['key'], 'a5')
        self.assertEqual(a.chip('a7')['key'], 'a5')


def page_object(name):
    """One `const NAME={...}` table out of the real ui.html, as key to sentence."""
    import re
    import core as c
    html = (c.BASE / 'ui.html').read_text(encoding='utf-8')
    head = 'const %s={' % name
    start = html.index(head) + len(head)
    body = html[start:html.index('};', start)]
    return dict(re.findall(r"'?([\w-]+)'?:'((?:[^'\\]|\\.)*)'", body))


class TestPageSentences(unittest.TestCase):
    """Every sentence the board page can print is a catalogue key in every language.

    The step names are the sketch's own lines and stay as the sketch prints them; everything
    else is read through T(), so a sentence missing from the catalogue reaches an Arabic page
    in Russian.
    """

    SKETCH_LINES = ('stage1', 'stage2', 'stage3', 'overwrite', 'payload')

    def test_every_arduino_sentence_is_in_the_catalogue_in_every_language(self):
        import json
        import core as c
        catalog = json.loads((c.BASE / 'translations.json').read_text(encoding='utf-8'))
        codes = [entry['code'] for entry in catalog['languages']
                 if entry['code'] != catalog['source_language']]
        for name in ('ARDUINO_STEPS', 'ARDUINO_VERDICT'):
            for key, text in page_object(name).items():
                if name == 'ARDUINO_STEPS' and key in self.SKETCH_LINES:
                    continue
                values = catalog['strings'].get(text)
                self.assertIsNotNone(values, f'{name}.{key}: {text[:60]}')
                for code in codes:
                    self.assertTrue(str(values.get(code, '')).strip(), f'{name}.{key}: {code}')

    def test_the_success_sentence_names_where_the_pwn_is_proved(self):
        # The sketch's last line is its own write finishing, so the page says what proves a pwn
        # and where: the serial the sketch's payload writes, read back from the phone.
        verdicts = page_object('ARDUINO_VERDICT')
        self.assertIn('PWND:[checkm8]', verdicts['done'])
        self.assertNotIn('провела телефон через checkm8', verdicts['done'])
        self.assertIn('PWND:[checkm8]', verdicts['done-unconfirmed'])
        self.assertIn('не подтверждён', verdicts['done-unconfirmed'])
