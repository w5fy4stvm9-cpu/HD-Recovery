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


if __name__ == '__main__':
    unittest.main()
