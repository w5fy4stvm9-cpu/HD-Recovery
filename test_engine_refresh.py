"""An engine the updater left behind has to be brought up to date, and not on every launch.

The defect this covers: the updater installs a new exe and the engine payload stays as it was,
so a tool the new build can use (the wallpaper reader is the one that reached a technician) is
missing for good. The payload is fetched again when any tool the build names is absent - required
or optional - and the attempt is remembered so a payload that genuinely lacks a tool does not
download eight megabytes on every start.
"""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import app as A
import core as c


class EngineRefresh(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        self.patch = patch.object(c, 'DATA', self.data)
        self.patch.start()
        self.s = A.Studio()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_a_gap_that_was_never_tried_is_tried_at_once(self):
        self.assertTrue(self.s._engine_refresh_due(('wallpaper_fetch',)))

    def test_the_same_gap_is_not_downloaded_again_within_the_window(self):
        self.s._note_engine_refresh(('wallpaper_fetch',))
        self.assertFalse(self.s._engine_refresh_due(('wallpaper_fetch',)))

    def test_a_different_gap_is_tried_even_inside_the_window(self):
        self.s._note_engine_refresh(('wallpaper_fetch',))
        self.assertTrue(self.s._engine_refresh_due(('ideviceinstaller',)))

    def test_the_window_expires(self):
        self.s._note_engine_refresh(('wallpaper_fetch',))
        old = time.strftime('%Y-%m-%dT%H:%M:%S', time.localtime(time.time() - 7 * 3600))
        (self.data / 'engine-refresh.json').write_text(json.dumps({'at': old, 'missing': ['wallpaper_fetch']}),
                                                       encoding='utf-8')
        self.assertTrue(self.s._engine_refresh_due(('wallpaper_fetch',)))

    def test_a_broken_marker_never_blocks_the_download(self):
        (self.data / 'engine-refresh.json').write_text('not json', encoding='utf-8')
        self.assertTrue(self.s._engine_refresh_due(('wallpaper_fetch',)))

    def test_an_optional_tool_counts_as_a_payload_that_is_too_old(self):
        # An empty engine folder names every tool the build can spawn, required and optional.
        empty = self.data / 'engine'
        (empty / 'deps' / 'bin').mkdir(parents=True)
        self.assertIn('wallpaper_fetch', c.absent_tools(empty))


class StartUpRefresh(unittest.TestCase):
    """The payload replaces itself when the program starts, not only when a button is pressed.

    The button is the manual way and stays. A machine that updates by installing the new exe
    never presses it, which is how an optional tool the new build can use - the wallpaper
    reader is the one that reached a technician - stayed missing on a machine that was
    otherwise up to date. The changelog promised the start-up refresh in 1.23.28; this is it.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        self.patch = patch.object(c, 'DATA', self.data)
        self.patch.start()
        self.s = A.Studio()
        self.root = self.data / 'engine'
        (self.root / 'deps' / 'bin').mkdir(parents=True)
        (self.root / 'deps' / 'bin' / 'irecovery.exe').write_bytes(b'MZ')
        with self.s._lock:
            self.s._paths['engine'] = str(self.root)

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def _payload(self, reason='missing_tools', tools=()):
        """A download that lands the whole manifest, the way the real one unpacks it."""
        bin_dir = self.root / 'deps' / 'bin'
        bin_dir.mkdir(parents=True, exist_ok=True)
        for name, _required in c.engine_tools():
            (bin_dir / ('%s.exe' % name)).write_bytes(b'MZ')
        return self.root, len(c.engine_tools())

    def _wait(self):
        for _ in range(500):
            if not self.s._busy:
                return
            time.sleep(0.01)
        self.fail('the start-up refresh never finished')

    def test_an_engine_short_a_tool_is_replaced_when_the_program_starts(self):
        self.assertIn('wallpaper_fetch', c.absent_tools(self.root))
        with patch.object(c, 'payload_engine', return_value=self.root), \
                patch.object(self.s, '_engine_ok', return_value=(True, 'engine 1')), \
                patch.object(self.s, '_download_payload', side_effect=self._payload):
            self.assertTrue(self.s.engine_self_check()['ok'])
            self._wait()
        self.assertTrue((self.root / 'deps' / 'bin' / 'wallpaper_fetch.exe').is_file())
        said = [line.get('key') or line.get('text') for line in self.s._lines]
        self.assertIn('Движок на этом компьютере старше программы или неполный: скачиваю его заново.', said)
        # The attempt is recorded, so a payload that genuinely lacks the tool is not fetched
        # again on the next launch.
        self.assertEqual(self.s._engine_refresh_marker().get('missing'), [])

    def test_a_ready_engine_is_left_alone(self):
        for name, _required in c.engine_tools():
            (self.root / 'deps' / 'bin' / ('%s.exe' % name)).write_bytes(b'MZ')
        with patch.object(c, 'payload_engine', return_value=self.root), \
                patch.object(self.s, '_engine_ok', return_value=(True, 'engine 1')), \
                patch.object(self.s, '_download_payload') as download:
            answer = self.s.engine_self_check()
        self.assertEqual(answer.get('reason'), 'ready')
        download.assert_not_called()
        self.assertFalse(self.s._busy)

    def test_a_folder_the_technician_chose_is_never_replaced(self):
        elsewhere = self.data / 'his-own-engine'
        elsewhere.mkdir()
        with patch.object(c, 'payload_engine', return_value=elsewhere), \
                patch.object(self.s, '_download_payload') as download:
            answer = self.s.engine_self_check()
        self.assertEqual(answer.get('reason'), 'foreign')
        download.assert_not_called()


if __name__ == '__main__':
    unittest.main()
