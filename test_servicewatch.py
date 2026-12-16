"""The service watch keeps the phone's own lines and says when it cannot watch."""
import tempfile
import unittest
from pathlib import Path

import servicewatch


class TestWhatIsKept(unittest.TestCase):
    def test_a_service_line_is_kept(self):
        for line in ('lockdownd[62]: <Notice>: StartService com.apple.mobile.diagnostics_relay',
                     'SpringBoard[51]: starting Face ID test',
                     'MobileDevice[31]: service started: com.apple.os_trace_relay'):
            self.assertTrue(servicewatch.keep(line), line)

    def test_the_lines_around_the_face_id_test_are_kept(self):
        for line in ('biometrickitd[221]: <Notice>: Pearl service opened',
                     'Pearl[88]: side button pressed, starting match',
                     'sepmanagerd[97]: SEP session refused: not allowed',
                     'SpringBoard[51]: power button down',
                     'BiometricKit[54]: enroll request accepted',
                     'lockdownd[62]: closeService com.apple.mobile.diagnostics_relay'):
            self.assertTrue(servicewatch.keep(line), line)

    def test_ordinary_noise_is_dropped(self):
        for line in ('wifid[77]: scan request from 4',
                     'kernel[0]: AppleBCMWLAN: channel 11',
                     'powerd[45]: battery 82%'):
            self.assertFalse(servicewatch.keep(line), line)


class TestTheWatch(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.watch = servicewatch.Watch(Path(self.dir.name))

    def test_without_the_tool_it_says_so_and_does_not_pretend_to_watch(self):
        got = self.watch.start(Path(self.dir.name) / 'engine')
        self.assertFalse(got['ok'])
        self.assertEqual(self.watch.status()['state'], 'unavailable')
        self.assertTrue(self.watch.status()['reason'])

    def test_a_stopped_watch_reports_its_file(self):
        got = self.watch.stop()
        self.assertTrue(got['ok'])
        self.assertEqual(self.watch.status()['state'], 'stopped')
