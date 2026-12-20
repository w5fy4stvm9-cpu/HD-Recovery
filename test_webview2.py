"""The renderer is part of the build: a machine without WebView2 gets no window at all.

A technician's app opened a titled window with an empty body and nothing else: no error, no
log, no dialog. WebView2 does not raise when it cannot start, pywebview writes one line to a
log that a --windowed build has no console for, and the frame stays empty. These tests pin
the three things that make that visible instead: the runtime is checked before the window is
created, the setup installs it instead of offering a download page, and the self-test says
the runtime is missing rather than reporting a sound build beside a blank window.
"""
import json
import os
import re
import tempfile
import unittest
from urllib.parse import urlparse
from urllib.request import url2pathname
from pathlib import Path
from unittest.mock import patch

import app as A

ROOT = Path(__file__).resolve().parent


class WebView2Detection(unittest.TestCase):
    def test_machine_wide_runtime_is_read_from_the_32_bit_view(self):
        seen = []

        def read(hive):
            seen.append(hive)
            return '141.0.3537.85'

        self.assertEqual(A.webview2_version(read), '141.0.3537.85')
        self.assertEqual(seen, ['HKLM32'])

    def test_a_per_user_runtime_is_found_after_the_machine_wide_key_misses(self):
        answers = {'HKLM32': OSError(2, 'not there'), 'HKCU': '141.0.3537.85'}

        def read(hive):
            value = answers[hive]
            if isinstance(value, Exception):
                raise value
            return value

        self.assertEqual(A.webview2_version(read), '141.0.3537.85')

    def test_a_placeholder_version_is_not_a_runtime(self):
        for value in ('', '   ', '0.0.0.0', None):
            self.assertEqual(A.webview2_version(lambda hive, v=value: v), '', repr(value))

    def test_no_registry_answer_at_all_is_no_runtime(self):
        def read(hive):
            raise FileNotFoundError(2, 'The system cannot find the file specified')

        self.assertEqual(A.webview2_version(read), '')

    def test_the_window_is_refused_only_on_windows(self):
        with patch.object(A.os, 'name', 'nt'), patch.object(A, 'webview2_version', lambda read=None: ''), \
             patch.object(A, '_runtime_folder', lambda: False):
            self.assertTrue(A.runtime_missing())
        with patch.object(A.os, 'name', 'nt'), patch.object(A, 'webview2_version', lambda read=None: '141.0'):
            self.assertFalse(A.runtime_missing())
        with patch.object(A.os, 'name', 'posix'), patch.object(A, 'webview2_version', lambda read=None: ''):
            self.assertFalse(A.runtime_missing())

    def test_a_runtime_without_an_edgeupdate_key_is_still_a_runtime(self):
        with patch.object(A.os, 'name', 'nt'), patch.object(A, 'webview2_version', lambda read=None: ''), \
             patch.object(A, '_runtime_folder', lambda: True):
            self.assertFalse(A.runtime_missing(), 'the files are proof even when the registry is silent')

    def test_the_refusal_is_written_down_where_a_technician_can_send_it(self):
        said = []
        with tempfile.TemporaryDirectory() as tmp, patch.object(A.c, 'DATA', Path(tmp) / 'data'), \
             patch.object(A, '_say', said.append):
            A._refuse_without_runtime()
            log = (Path(tmp) / 'data' / 'webview.log').read_text(encoding='utf-8')
        self.assertIn('WebView2', log)
        self.assertEqual(len(said), 1, 'the refusal must be said out loud, once')
        self.assertIn('MicrosoftEdgeWebView2RuntimeInstallerX64.exe', said[0])

    def test_the_check_happens_before_the_window_is_created(self):
        source = (ROOT / 'app.py').read_text(encoding='utf-8')
        guard = source.index('if runtime_missing():')
        window = source.index("webview.create_window('HD Recovery'")
        self.assertLess(guard, window, 'the runtime check must run before the window exists')


class PackagedChecks(unittest.TestCase):
    def test_the_page_opens_in_the_language_the_app_is_set_to(self):
        page = A.ui_html('ar')
        payload = json.JSONDecoder().raw_decode(page[page.index('window.__i18n=') + len('window.__i18n='):])[0]
        self.assertEqual(payload['language'], 'ar')
        carriers = {code for values in payload['strings'].values() for code in values}
        self.assertEqual(carriers, {code['code'] for code in payload['languages']},
                         'the page switches language in place, so it carries every language')

    def test_the_page_is_written_and_opened_as_a_file(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(A.c, 'DATA', Path(tmp) / 'data'):
            first = A._page_url('<html><body>one</body></html>', 'ar')
            second = A._page_url('<html><body>two</body></html>', 'ar')
            self.assertTrue(first.startswith('file://'), first)
            self.assertNotEqual(first, second, 'a rewritten page must not reuse the URL it replaced')
            # A file URL is not a path: on Windows it starts file:///C:/ and stripping the
            # scheme leaves a leading backslash that Path cannot open.
            written = Path(url2pathname(urlparse(second).path))
            self.assertIn('two', written.read_text(encoding='utf-8'))

    def test_the_window_is_created_from_that_file(self):
        source = (ROOT / 'app.py').read_text(encoding='utf-8')
        self.assertIn('url=_page_url(ui_html(),api._language)', source)
        self.assertNotRegex(source, r"create_window\([^)]*html=",
                            'a string page goes to NavigateToString, which fails near 2 MB')

    def test_a_page_that_never_arrives_is_said_out_loud(self):
        class Never:
            def wait(self, seconds):
                return False

        class Always:
            def wait(self, seconds):
                return True

        said = []
        with tempfile.TemporaryDirectory() as tmp, patch.object(A.c, 'DATA', Path(tmp) / 'data'), \
             patch.object(A, '_say', said.append):
            A._watch_first_paint(Never(), seconds=0)
            log = (Path(tmp) / 'data' / 'webview.log').read_text(encoding='utf-8')
            self.assertIn('did not load', log)
            self.assertEqual(len(said), 1, 'a page that never arrives must say so on screen')
            A._watch_first_paint(Always(), seconds=0)
            self.assertIn('window page loaded', (Path(tmp) / 'data' / 'webview.log').read_text(encoding='utf-8'))
            self.assertEqual(len(said), 1, 'a page that loaded must not raise a dialog')


if __name__ == '__main__':
    unittest.main()
