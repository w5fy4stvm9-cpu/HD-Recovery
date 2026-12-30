"""The report: one file, the manifest inside it, and a headline that matches the tables.

A forensic document is read by someone who was not there, so these tests are about what the file
says rather than how it looks: that the first thing it says is what was and was not collected,
that a section which was not read prints a sentence instead of a blank, that the hashes in it
are the hashes on disk, and that nothing in it reaches outside the file - no script, no
stylesheet, no image, no URL.
"""
import hashlib
import re
import tempfile
import unittest
from pathlib import Path

import forensics
import forensics.model as model
import forensics.report as report

from test_forensics_collect import healthy, operator, runner


def take(folder, **kwargs):
    return forensics.snapshot('.', folder, operator(), **kwargs)


class TestEndToEnd(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def test_the_snapshot_writes_the_evidence_the_manifest_and_the_report(self):
        result = take(self.folder.name, runner=runner(healthy()))
        self.assertEqual(result['status'], 'complete')
        for name in ('manifest.json', 'manifest.json.sha256', 'report.html',
                     'report.html.sha256', 'evidence/ideviceinfo-global.txt'):
            self.assertTrue((Path(self.folder.name) / name).is_file(), name)
        self.assertEqual(len(result['report_sha256']), 64)

    def test_the_documents_own_hash_matches_the_file_on_disk(self):
        result = take(self.folder.name, runner=runner(healthy()))
        data = Path(result['report']).read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), result['report_sha256'])
        sidecar = (Path(self.folder.name) / 'report.html.sha256').read_text(encoding='utf-8')
        self.assertIn(result['report_sha256'], sidecar)

    def test_the_manifest_verifies_after_the_snapshot(self):
        take(self.folder.name, runner=runner(healthy()))
        import forensics.manifest as manifest
        ok, rows = manifest.verify(self.folder.name)
        self.assertTrue(ok)
        self.assertTrue(rows)

    def test_the_report_carries_the_manifest_hash_it_embeds(self):
        result = take(self.folder.name, runner=runner(healthy()))
        text = Path(result['report']).read_text(encoding='utf-8')
        self.assertIn(result['manifest_sha256'], text)
        self.assertIn('evidence-manifest', text)


class TestWhatItSays(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def test_the_first_thing_said_is_what_was_and_was_not_collected(self):
        take(self.folder.name, runner=runner(healthy()))
        text = Path(self.folder.name, 'report.html').read_text(encoding='utf-8')
        headline = text.split('<div class="headline">', 1)[1].split('<dl class="meta">', 1)[0]
        self.assertIn('Collected in this snapshot', headline)
        self.assertIn('Not collected in this snapshot', headline)
        self.assertIn('Device identity', headline)
        self.assertIn('nothing in scope was left unread', headline)
        # The headline is above every table.
        self.assertLess(text.index('Collected in this snapshot'),
                        text.index('Installed applications'))

    def test_a_section_that_was_not_read_says_which_reason_in_the_headline(self):
        table = healthy()
        table[('ideviceinfo', ('-u', '00008101-000A1B2C3D4E5F6', '-q', 'com.apple.disk_usage'))] = (
            1, 'ERROR: could not read\n')
        take(self.folder.name, runner=runner(table))
        text = Path(self.folder.name, 'report.html').read_text(encoding='utf-8')
        self.assertIn('Storage: the tool ran and returned an error', text)

    def test_a_missing_field_prints_a_sentence_and_never_a_blank_cell(self):
        table = healthy()
        table[('ideviceinfo', ('-u', '00008101-000A1B2C3D4E5F6'))] = (
            0, 'ProductType: iPhone13,2\nSerialNumber: F17ABCD12345\n')
        take(self.folder.name, runner=runner(table))
        text = Path(self.folder.name, 'report.html').read_text(encoding='utf-8')
        self.assertIn('the device answered and did not carry this key', text)
        # The rows for the keys the phone did not carry are present, not omitted.
        self.assertIn('Model number', text)

    def test_a_partial_snapshot_prints_the_partial_banner_with_the_reason(self):
        table = {('idevice_id', ('-l',)): (0, ''),
                 ('irecovery', ('-q',)): (1, 'ERROR: Unable to connect to device\n')}
        take(self.folder.name, runner=runner(table))
        text = Path(self.folder.name, 'report.html').read_text(encoding='utf-8')
        self.assertIn('This snapshot is PARTIAL', text)
        self.assertIn('no device answered on USB', text)

    def test_the_never_collected_list_is_always_there(self):
        take(self.folder.name, runner=runner(healthy()))
        text = Path(self.folder.name, 'report.html').read_text(encoding='utf-8')
        self.assertIn('Never collected by this tool', text)
        self.assertIn('keychain items, passwords and account credentials', text)

    def test_the_ownership_statement_and_its_time_are_in_the_document(self):
        take(self.folder.name, runner=runner(healthy()))
        text = Path(self.folder.name, 'report.html').read_text(encoding='utf-8')
        self.assertIn('Ownership confirmed by the operator', text)
        self.assertIn('2026-12-30T03:00:00+02:00', text)
        self.assertIn(forensics.OWNERSHIP_STATEMENT.split('.')[0], text)

    def test_the_tool_version_that_produced_it_is_in_the_document(self):
        take(self.folder.name, runner=runner(healthy()))
        text = Path(self.folder.name, 'report.html').read_text(encoding='utf-8')
        self.assertIn(model.FORMAT, text)
        import core
        self.assertIn(core.VERSION, text)

    def test_the_report_can_be_written_in_arabic(self):
        take(self.folder.name, runner=runner(healthy()), language='ar')
        text = Path(self.folder.name, 'report.html').read_text(encoding='utf-8')
        self.assertIn('dir="rtl"', text)
        self.assertIn('تم جمعه في هذه اللقطة', text)
        self.assertIn('لا تجمعه هذه الأداة أبداً', text)


class TestSelfContained(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        take(self.folder.name, runner=runner(healthy()))
        self.text = Path(self.folder.name, 'report.html').read_text(encoding='utf-8')

    def test_no_script_runs_in_it(self):
        self.assertNotIn('<script', self.text.lower())

    def test_nothing_is_loaded_from_outside_the_file(self):
        for pattern in ('src=', 'href=', '@import', '<link', '<iframe'):
            self.assertNotIn(pattern, self.text.lower(), pattern)

    def test_no_url_is_written_into_it(self):
        self.assertIsNone(re.search(r'https?://', self.text))

    def test_a_value_from_the_device_cannot_break_the_document(self):
        with tempfile.TemporaryDirectory() as folder:
            table = healthy()
            table[('ideviceinfo', ('-u', '00008101-000A1B2C3D4E5F6'))] = (
                0, 'ProductType: <script>alert(1)</script>\nSerialNumber: X1\n')
            take(folder, runner=runner(table))
            text = Path(folder, 'report.html').read_text(encoding='utf-8')
            self.assertNotIn('<script>alert(1)</script>', text)
            self.assertIn('&lt;script&gt;', text)


class TestLanguageTable(unittest.TestCase):

    def test_every_label_a_snapshot_can_produce_is_translated(self):
        with tempfile.TemporaryDirectory() as folder:
            result = take(folder, runner=runner(healthy()))
            evidence = result['evidence']
            for section in evidence.sections:
                for field in section.fields:
                    for language in ('en', 'ar'):
                        self.assertIn(field.label, report.LABELS[language], field.label)

    def test_an_unknown_label_falls_back_to_its_key_instead_of_a_blank(self):
        self.assertEqual(report._label('en', 'no.such.label'), 'no.such.label')


if __name__ == '__main__':
    unittest.main()
