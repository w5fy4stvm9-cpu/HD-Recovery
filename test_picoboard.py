"""The Pico boards: the list, the markers the firmware prints, and a run that writes nothing."""
import unittest

import picoboard as p


class FakeLink:
    name = 'COM7'

    def __init__(self, lines):
        self.lines = list(lines)
        self.closed = False
        self.written = []

    def open(self):
        pass

    def read(self, size):
        return (self.lines.pop(0) + '\n').encode('utf-8') if self.lines else b''

    def write(self, data):
        self.written.append(data)
        return len(data)

    def close(self):
        self.closed = True


class TestTheList(unittest.TestCase):
    def test_every_board_carries_its_chip_and_the_image_it_is_flashed_with(self):
        for board in p.boards():
            self.assertIn(board['chip'], ('RP2040', 'RP2350'), board['key'])
            self.assertTrue(board['image'].startswith('usbliter8.'), board['key'])
            self.assertTrue(board['image'].endswith(('.uf2', '.ram')), board['key'])

    def test_the_a13_route_is_marked_for_the_rp2350_boards_only(self):
        for board in p.boards():
            self.assertEqual(board['a13'], board['chip'] == 'RP2350', board['key'])

    def test_the_boards_he_has_are_all_there(self):
        keys = {board['key'] for board in p.boards()}
        for key in ('pico', 'pico_w', 'pico2', 'pico2_w', 'ws_rp2040_tiny', 'ws_rp2040_zero',
                    'ws_rp2040_pizero', 'ws_rp2350_zero', 'ws_rp2350_usb_a', 'tiny2040',
                    'tiny2350', 'feather_rp2040', 'qtpy_rp2040', 'xiao_rp2040'):
            self.assertIn(key, keys)

    def test_the_pico2_w_is_flagged_because_its_image_is_the_pico2_one(self):
        self.assertEqual('same-image-as-pico2', p.BY_KEY['pico2_w'].get('note'))


class TestTheFirmwareLines(unittest.TestCase):
    def feed(self, lines, board='pico2'):
        tracker = p.Tracker(board)
        steps = [tracker.feed(line, now=0) for line in lines]
        return tracker, [step for step in steps if step]

    def test_the_marker_line_is_the_pwn(self):
        tracker, steps = self.feed([' PWND:[usbliter8]'])
        self.assertEqual('pwned', tracker.verdict)
        self.assertEqual('pwned', steps[0]['key'])

    def test_exploit_success_is_a_pwn_and_failure_is_not(self):
        self.assertEqual('pwned', self.feed(['exploit SUCCESS!'])[0].verdict)
        self.assertEqual('failed', self.feed(['exploit FAILED!'])[0].verdict)

    def test_a_device_that_is_not_in_dfu_is_its_own_answer(self):
        tracker, steps = self.feed(['VID:0x05AC PID:0x1234 is not an Apple DFU device'])
        self.assertEqual('not-dfu', tracker.verdict)
        self.assertEqual('fail', steps[0]['level'])

    def test_waiting_and_the_dfu_line_are_steps_not_verdicts(self):
        tracker, steps = self.feed(['waiting for device...', 'got Apple DFU device: CPID 0x8030'])
        self.assertEqual('', tracker.verdict)
        self.assertEqual(['waiting', 'dfu'], [step['key'] for step in steps])
        self.assertEqual('CPID 0x8030', steps[1]['params']['ids'])

    def test_an_unknown_line_changes_nothing(self):
        tracker, steps = self.feed(['some banner nobody documented'])
        self.assertEqual('', tracker.verdict)
        self.assertEqual([], steps)
        self.assertEqual(['some banner nobody documented'], tracker.details)

    def test_the_cpid_failure_and_the_lost_device_are_failures(self):
        self.assertEqual('failed', self.feed(["couldn't decode CPID!"])[0].verdict)
        self.assertEqual('failed', self.feed(['cannot re-discover the device after the exploit!'])[0].verdict)


class TestTheRun(unittest.TestCase):
    def test_a_run_that_sees_the_marker_writes_nothing_to_the_board(self):
        link = FakeLink(['waiting for device...', ' PWND:[usbliter8]'])
        result = p.run('COM7', 'pico2', link=link, clock=lambda: 0.0)
        self.assertTrue(result['ok'])
        self.assertEqual('pwned', result['verdict'])
        self.assertEqual([], link.written, 'the firmware needs no command, so nothing is sent')
        self.assertTrue(link.closed)

    def test_a_board_that_prints_nothing_ends_as_silent(self):
        link = FakeLink([])
        ticks = iter([0.0, 0.0, 400.0])
        result = p.run('COM7', 'pico2', link=link, clock=lambda: next(ticks, 400.0))
        self.assertFalse(result['ok'])
        self.assertEqual('timeout', result['verdict'])

    def test_an_unknown_board_is_refused_before_the_port_is_opened(self):
        result = p.run('COM7', 'not-a-board', link=FakeLink([]), clock=lambda: 0.0)
        self.assertEqual('bad-board', result['verdict'])

    def test_a_failed_exploit_is_reported_as_that_and_not_as_silence(self):
        result = p.run('COM7', 'pico', link=FakeLink(['exploit FAILED!']), clock=lambda: 0.0)
        self.assertFalse(result['ok'])
        self.assertEqual('failed', result['verdict'])


class TestReadOnly(unittest.TestCase):
    def test_the_module_never_writes_to_the_port(self):
        with open(p.__file__.replace('.pyc', '.py'), encoding='utf-8') as handle:
            source = handle.read()
        self.assertNotIn('.write(', source)
        self.assertNotIn('WriteFile', source)


if __name__ == '__main__':
    unittest.main()
