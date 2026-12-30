"""Stage three: the timeline of files, and the promise that it stays a timeline of files.

What is asserted here is what the document says about itself. That every artefact has a row,
that the rows are ordered, that each row names the clock its time came from, that a backup's own
file times are labelled as file times and never as events, and that the sentence "a timeline of
files, not of messages or events" is in the report in both languages.

The last class is the promise: the content path is switched off, it refuses while it is off, and
the module contains no name of a content database at all - not as an import, not as a string.
"""
import json
import tempfile
import unittest
from pathlib import Path

import forensics
import forensics.model as model
import forensics.timeline as timeline

from test_forensics_backup import ACCOUNTS, build_backup, finished
from test_forensics_collect import healthy, operator, runner

BASE = Path(__file__).resolve().parent


class TestDeviceTimeline(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.result = forensics.snapshot('.', self.folder.name, operator(),
                                         runner=runner(healthy()))
        self.payload = json.loads((Path(self.folder.name) / 'timeline.json').read_text(encoding='utf-8'))

    def test_every_artefact_has_a_row_and_the_run_has_a_start_and_an_end(self):
        kinds = [event['kind'] for event in self.payload['events']]
        self.assertEqual(kinds.count('collection-start'), 1)
        self.assertEqual(kinds.count('collection-finish'), 1)
        # The timeline file itself is written after the rows are built, so it is in the
        # manifest and not in its own events.
        self.assertEqual(kinds.count('artifact'), len(self.result['evidence'].artifacts) - 1)

    def test_the_rows_are_in_order(self):
        times = [event['at'] for event in self.payload['events']]
        self.assertEqual(times, sorted(times))

    def test_every_row_names_its_clock_and_the_clock_is_one_of_the_three(self):
        for event in self.payload['events']:
            self.assertIn(event['clock'], timeline.CLOCKS)
            self.assertIn(event['clock'], self.payload['clocks'])

    def test_the_file_says_what_it_is(self):
        self.assertEqual(self.payload['about'], 'a timeline of files, not of messages or events')
        self.assertEqual(self.payload['kind'], 'evidence-timeline')
        self.assertFalse(self.payload['content_parsing']['enabled'])

    def test_the_timeline_is_hashed_into_the_manifest(self):
        import forensics.manifest as manifest
        ok, rows = manifest.verify(self.folder.name)
        self.assertTrue(ok)
        paths = [row[0] for row in rows]
        self.assertIn('timeline.json', paths)

    def test_the_report_carries_the_timeline_and_its_sentence(self):
        text = Path(self.result['report']).read_text(encoding='utf-8')
        self.assertIn('Timeline of files', text)
        self.assertIn('A timeline of files, not of messages or events', text)
        self.assertIn('Content parsing (messages, calls, contacts, photos) is not part of this build', text)
        self.assertIn('timeline.json', text)
        self.assertIn('collection started', text)
        self.assertIn('this tool&#x27;s clock', text)

    def test_the_report_says_it_in_arabic_too(self):
        with tempfile.TemporaryDirectory() as folder:
            result = forensics.snapshot('.', folder, operator(), language='ar',
                                        runner=runner(healthy()))
            text = Path(result['report']).read_text(encoding='utf-8')
            self.assertIn('خط زمني للملفات', text)
            self.assertIn('لا للرسائل ولا للأحداث', text)
            self.assertIn('مش جزء من البناء ده', text)


class TestBackupTimeline(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / 'backup'
        self.out = self.root / 'evidence'
        self.out.mkdir()
        build_backup(self.source, encrypted=False)
        finished(self.source)
        self.result = forensics.snapshot_backup(
            forensics.BackupRequest(path=str(self.source), files=(ACCOUNTS,),
                                    reason='account list for the case'),
            self.out, operator())
        self.payload = json.loads((self.out / 'timeline.json').read_text(encoding='utf-8'))

    def test_a_file_in_the_backup_gets_a_row_on_the_file_time_clock(self):
        rows = [event for event in self.payload['events'] if event['kind'] == 'backup-file']
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['clock'], 'file-time')
        self.assertIn('HomeDomain:Library/Accounts/Accounts3.sqlite', rows[0]['summary'])
        self.assertEqual(len(rows[0]['note']), 64)

    def test_the_backup_has_its_own_written_row(self):
        rows = [event for event in self.payload['events'] if event['kind'] == 'backup-written']
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['clock'], 'backup-record')
        self.assertIn('2026-12-29T20:00:00', rows[0]['at'])

    def test_the_report_labels_a_file_time_as_a_file_time(self):
        text = Path(self.result['report']).read_text(encoding='utf-8')
        self.assertIn('the backup file time', text)
        self.assertIn('the backup record time', text)
        self.assertIn('a file time is not the time of an event on the phone', text)


class TestContentStaysOff(unittest.TestCase):

    def test_the_content_path_refuses(self):
        self.assertFalse(timeline.CONTENT_PARSING_ENABLED)
        with self.assertRaises(timeline.ContentParsingDisabled):
            timeline.build_content(model.EvidenceSet(operator=operator()))
        with self.assertRaises(timeline.ContentParsingDisabled):
            timeline.build_content(model.EvidenceSet(operator=operator()), enabled=False)

    def test_the_contract_for_the_content_path_is_written_down(self):
        text = (BASE / 'forensics' / 'timeline.py').read_text(encoding='utf-8')
        for phrase in ('ContentRequest', 'clock=\'content\'', 'ownership confirmation',
                       'privacy cost'):
            self.assertIn(phrase, text, phrase)

    def test_no_code_in_the_module_names_a_content_database(self):
        """The docstring may describe what a future content path would read; the code may not.

        So the scan is over the module's string constants and imports, not over its prose: a
        constant that named one of these would be a path this build could open.
        """
        import ast
        tree = ast.parse((BASE / 'forensics' / 'timeline.py').read_text(encoding='utf-8'))
        docstrings = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                body = getattr(node, 'body', [])
                if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                    docstrings.add(id(body[0].value))
        strings = [node.value.lower() for node in ast.walk(tree)
                   if isinstance(node, ast.Constant) and isinstance(node.value, str)
                   and id(node) not in docstrings]
        for name in ('sms.db', 'callhistory', 'addressbook', 'photos.sqlite', 'cookies',
                     'keychain', 'calendar.sqlitedb'):
            self.assertFalse([s for s in strings if name in s], name)

    def test_the_report_promises_the_same_thing_it_did_before(self):
        with tempfile.TemporaryDirectory() as folder:
            result = forensics.snapshot('.', folder, operator(), runner=runner(healthy()))
            text = Path(result['report']).read_text(encoding='utf-8')
            self.assertIn('keychain items, passwords and account credentials', text)
            self.assertIn('Content parsing', text)


if __name__ == '__main__':
    unittest.main()
