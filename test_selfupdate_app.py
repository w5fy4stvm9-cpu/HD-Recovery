"""What the app does around the verified update and the saved panic reports."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app as A
import core as c
import i18n
import selfupdate


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._data = c.DATA
        c.DATA = Path(self.tmp.name)
        self.addCleanup(lambda: setattr(c, 'DATA', self._data))
        self.studio = A.Studio()

    def settle(self):
        """The download runs on its own thread; the test waits for it the way the page does."""
        thread = self.studio._update_thread
        if thread is not None:
            thread.join(10)
        self.assertFalse(self.studio._update_running)


class TestStaging(Base):
    def test_nothing_is_staged_when_no_verified_release_is_known(self):
        self.studio._tools['updates'] = {'newer': True, 'latest': 'v9.9.9', 'verified': False}
        with patch.object(selfupdate, 'stage') as stage:
            got = self.studio.update_stage()
        self.assertFalse(got['ok'])
        self.assertEqual(got['reason'], 'nothing_to_install')
        stage.assert_not_called()

    def test_a_verified_newer_release_is_staged_into_the_app_data_folder(self):
        self.studio._tools['updates'] = {'newer': True, 'latest': 'v9.9.9', 'verified': True}
        with patch.object(selfupdate, 'stage', return_value={'ok': True, 'tag': 'v9.9.9', 'size': 10}) as stage:
            got = self.studio.update_stage()
            self.assertTrue(got['started'])
            self.settle()
        self.assertTrue(self.studio._update_result['ok'])
        self.assertEqual(stage.call_args.args[0], c.DATA)
        self.assertEqual(stage.call_args.args[1], 'v9.9.9')

    def test_the_download_does_not_block_the_page(self):
        # The call returns while the bytes are still arriving, and the page reads the bar out
        # of state() meanwhile. This is what makes the progress bar visible at all.
        self.studio._tools['updates'] = {'newer': True, 'latest': 'v9.9.9', 'verified': True}
        seen = []
        def slow(root, tag, progress=None):
            progress({'phase': 'download', 'done': 4 * 1024 * 1024, 'total': 18 * 1024 * 1024})
            seen.append(self.studio.state()['update_progress'])
            return {'ok': True, 'tag': tag, 'size': 18 * 1024 * 1024}
        with patch.object(selfupdate, 'stage', side_effect=slow):
            got = self.studio.update_stage()
            self.assertTrue(got['started'])
            self.settle()
        self.assertEqual(seen[0]['state'], 'running')
        self.assertEqual(seen[0]['done'], 4 * 1024 * 1024)
        self.assertEqual(self.studio.state()['update_progress']['state'], 'ok')

    def test_a_second_press_while_the_first_download_runs_is_refused(self):
        self.studio._tools['updates'] = {'newer': True, 'latest': 'v9.9.9', 'verified': True}
        gate = __import__('threading').Event()
        def held(root, tag, progress=None):
            gate.wait(5)
            return {'ok': False, 'reason': 'download_failed', 'detail': 'x'}
        with patch.object(selfupdate, 'stage', side_effect=held):
            self.studio.update_stage()
            second = self.studio.update_stage()
            gate.set()
            self.settle()
        self.assertFalse(second['ok'])
        self.assertEqual(second['reason'], 'busy')

    def test_a_failed_download_keeps_its_reason_and_detail_on_the_page(self):
        self.studio._tools['updates'] = {'newer': True, 'latest': 'v9.9.9', 'verified': True}
        failure = {'ok': False, 'reason': 'download_failed', 'detail': 'HTTP Error 504: Gateway Timeout'}
        with patch.object(selfupdate, 'stage', return_value=failure):
            self.studio.update_stage()
            self.settle()
        state = self.studio.state()
        self.assertEqual(state['update_progress']['state'], 'failed')
        self.assertEqual(state['update_progress']['detail'], 'HTTP Error 504: Gateway Timeout')
        self.assertEqual(state['update_result']['reason'], 'download_failed')
        self.assertEqual(state['update_result']['reason_key'], A.Studio.UPDATE_REASONS['download_failed'])
        # And the log carries both: the sentence in the technician's language, then the
        # exception text, which is the line that was thrown away before.
        lines = [line for line in state['lines'] if line.get('text') or line.get('key')]
        self.assertTrue(any(line.get('key') == A.Studio.UPDATE_REASONS['download_failed'] for line in lines))
        self.assertTrue(any('HTTP Error 504' in str(line.get('text', '')) for line in lines))

    def test_a_successful_download_leaves_the_progress_at_the_full_size(self):
        self.studio._tools['updates'] = {'newer': True, 'latest': 'v9.9.9', 'verified': True}
        with patch.object(selfupdate, 'stage', return_value={'ok': True, 'tag': 'v9.9.9', 'size': 42,
                                                             'resumed_from': 7}):
            self.studio.update_stage()
            self.settle()
        state = self.studio.state()
        progress = state['update_progress']
        self.assertEqual(progress['state'], 'ok')
        self.assertEqual(progress['done'], 42)
        self.assertEqual(progress['total'], 42)
        self.assertEqual(progress['resumed_from'], 7)
        # A success is never worded as a refusal, and it says so in the log.
        self.assertEqual(state['update_result']['reason_key'], '')
        text = ' '.join(str(line.get('text') or '') for line in state['lines'])
        self.assertIn(i18n.t('Обновление {tag}: проверено и подготовлено.', tag='v9.9.9'), text)


class TestTheWordsOnThePage(Base):
    def test_every_reason_code_has_a_sentence_in_every_language(self):
        # A code without a sentence falls back to one generic line, which is how a technician
        # ends up reading "download_failed" and nothing else.
        catalog = i18n.catalog()
        for reason in ('nothing_to_install', 'no_release', 'not_verified', 'no_asset_in_sums',
                       'download_failed', 'digest_mismatch', 'stage_failed', 'busy',
                       'not_staged', 'spawn_failed'):
            self.assertIn(reason, A.Studio.UPDATE_REASONS)
        for reason, key in A.Studio.UPDATE_REASONS.items():
            self.assertIn(key, catalog.strings, reason)
            for code in catalog.codes:
                if code == catalog.source:
                    continue
                self.assertTrue(str(catalog.strings[key].get(code, '')).strip(),
                                f'{reason} has no {code} sentence')

    def test_a_reason_outside_the_list_still_names_itself(self):
        described = self.studio._update_describe({'ok': False, 'reason': 'something_new', 'detail': 'x'})
        self.assertEqual(described['reason_key'], 'Обновление не установлено: {why}')
        self.assertEqual(described['reason_fields'], {'why': 'something_new'})


class TestInstalling(Base):
    def test_installing_without_a_staged_file_is_refused(self):
        got = self.studio.update_install()
        self.assertFalse(got['ok'])
        self.assertEqual(got['reason'], 'not_staged')

    def test_a_staged_file_is_launched_and_the_window_closes(self):
        self.studio._window = type('W', (), {'destroy': lambda self: None})()
        with patch.object(selfupdate, 'pending', return_value={'path': '/tmp/x/HDRecovery_Setup.exe'}):
            with patch.object(selfupdate, 'launch', return_value={'ok': True}) as launch:
                with patch.object(A.threading, 'Timer') as timer:
                    got = self.studio.update_install()
        self.assertTrue(got['ok'])
        launch.assert_called_once()
        timer.assert_called_once()
        timer.return_value.start.assert_called_once()


class TestSavedReports(Base):
    def _save(self, name):
        path = Path(self.tmp.name) / name
        path.write_text('report', encoding='utf-8')
        self.studio._record_panic_saved(path, 'report')
        return path

    def test_what_the_program_saved_is_listed(self):
        self._save('a.txt')
        self._save('b.txt')
        self.assertEqual(len(self.studio.panic_saved()), 2)

    def test_clear_deletes_them_after_a_confirmation(self):
        first, second = self._save('a.txt'), self._save('b.txt')
        self.studio._window = type('W', (), {'create_confirmation_dialog': lambda *a: True})()
        got = self.studio.panic_clear()
        self.assertTrue(got['ok'])
        self.assertEqual(got['removed'], 2)
        self.assertFalse(first.exists())
        self.assertFalse(second.exists())
        self.assertEqual(self.studio.panic_saved(), [])

    def test_a_refused_confirmation_deletes_nothing(self):
        first = self._save('a.txt')
        self.studio._window = type('W', (), {'create_confirmation_dialog': lambda *a: False})()
        got = self.studio.panic_clear()
        self.assertFalse(got['ok'])
        self.assertTrue(first.exists())

    def test_clear_never_touches_a_file_it_did_not_write(self):
        other = Path(self.tmp.name) / 'not-ours.txt'
        other.write_text('x', encoding='utf-8')
        self._save('a.txt')
        self.studio._window = type('W', (), {'create_confirmation_dialog': lambda *a: True})()
        self.studio.panic_clear()
        self.assertTrue(other.exists())


if __name__ == '__main__':
    unittest.main()
