"""What the app does around the verified update and the saved panic reports."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app as A
import core as c
import selfupdate


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._data = c.DATA
        c.DATA = Path(self.tmp.name)
        self.addCleanup(lambda: setattr(c, 'DATA', self._data))
        self.studio = A.Studio()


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
        with patch.object(selfupdate, 'stage', return_value={'ok': True, 'tag': 'v9.9.9'}) as stage:
            got = self.studio.update_stage()
        self.assertTrue(got['ok'])
        self.assertEqual(stage.call_args.args[0], c.DATA)
        self.assertEqual(stage.call_args.args[1], 'v9.9.9')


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
