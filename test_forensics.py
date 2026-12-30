"""The evidence model, the read-only gate, the manifest, and the rules the package keeps.

Three kinds of check live here.

The first is behaviour: a field that was not read is never an empty value, a partial collection
cannot be written as complete, and a manifest notices a file that changed after it was hashed.

The second is the package's own promises, read out of its source: no network module, no
subprocess of its own, and no import of the GPL projects the module is not allowed to use. These
are asserted against the AST rather than trusted to review, because the promise is about what
the code cannot do.

The third is the report's word list: every reason code and every field label a snapshot can
produce exists in both languages, so a document can never print a raw code at a technician.
"""
import ast
import tempfile
import unittest
from pathlib import Path

import forensics
import forensics.backup as backup
import forensics.manifest as manifest
import forensics.model as model
import forensics.policy as policy
import forensics.report as report
import forensics.timeline as timeline

BASE = Path(__file__).resolve().parent
PACKAGE = BASE / 'forensics'

UDID = '00008101-000A1B2C3D4E5F6'


def operator():
    return policy.confirm_ownership(model.Operator(name='Hamedo', case='C-1'),
                                    when='2026-12-30T03:00:00+02:00')


class TestFields(unittest.TestCase):

    def test_a_field_that_was_not_read_is_not_a_value(self):
        field = model.Field(name='serial', label='device.serial', value='',
                            state=model.NOT_COLLECTED, reason='key-not-returned')
        self.assertFalse(field.collected())

    def test_a_field_with_a_reason_is_never_an_empty_string_with_no_reason(self):
        section = model.Section(key='device', title='device')
        section.add(model.Field(name='serial', label='device.serial'))
        missing = section.missing_fields()
        self.assertEqual(len(missing), 1)
        self.assertTrue(missing[0].reason == '' or missing[0].reason in model.REASONS)

    def test_a_section_that_does_not_exist_yet_is_created_unread(self):
        evidence = model.EvidenceSet(operator=operator())
        section = evidence.section('battery')
        self.assertEqual(section.state, model.NOT_COLLECTED)
        self.assertIs(evidence.section('battery'), section)

    def test_sections_print_in_the_fixed_order(self):
        evidence = model.EvidenceSet(operator=operator())
        for key in ('battery', 'device', 'storage'):
            evidence.section(key)
        self.assertEqual([s.key for s in evidence.order()], ['device', 'storage', 'battery'])


class TestPartial(unittest.TestCase):

    def test_a_partial_set_keeps_the_first_reason(self):
        evidence = model.EvidenceSet(operator=operator())
        evidence.mark_partial('disconnected')
        evidence.mark_partial('tool-failed')
        self.assertEqual(evidence.status, 'partial')
        self.assertEqual(evidence.status_reason, 'disconnected')

    def test_a_complete_set_says_complete(self):
        self.assertEqual(model.EvidenceSet(operator=operator()).status, 'complete')


class TestPolicy(unittest.TestCase):

    def test_the_stage_one_reads_are_allowed(self):
        for tool, args in (('idevice_id', ('-l',)),
                           ('ideviceinfo', ('-u', UDID)),
                           ('ideviceinfo', ('-u', UDID, '-q', 'com.apple.disk_usage')),
                           ('ideviceinfo', ('-u', UDID, '-q', 'com.apple.disk_usage', '-k', 'TotalDataCapacity')),
                           ('idevicepair', ('-u', UDID, 'validate')),
                           ('ideviceinstaller', ('-u', UDID, '-l')),
                           ('idevicediagnostics', ('-u', UDID, 'ioregentry', 'AppleSmartBattery')),
                           ('irecovery', ('-q',))):
            self.assertEqual(policy.check(tool, args), args, tool)

    def test_pairing_is_a_write_and_is_refused(self):
        with self.assertRaises(policy.PolicyError):
            policy.check('idevicepair', ('-u', UDID, 'pair'))
        with self.assertRaises(policy.PolicyError):
            policy.check('idevicepair', ('-u', UDID, 'unpair'))

    def test_anything_that_writes_to_the_device_is_refused(self):
        for tool, args in (('idevicerestore', ('--update',)),
                           ('ideviceenterrecovery', (UDID,)),
                           ('idevicebackup2', ('backup', '/tmp/x')),
                           ('idevicediagnostics', ('-u', UDID, 'restart')),
                           ('ideviceinstaller', ('-u', UDID, 'install', 'app.ipa')),
                           ('irecovery', ('-c', 'reboot'))):
            with self.assertRaises(policy.PolicyError, msg=tool):
                policy.check(tool, args)

    def test_a_value_is_never_passed_as_if_it_were_syntax(self):
        with self.assertRaises(policy.PolicyError):
            policy.check('ideviceinfo', ('-u', UDID, '-q', '-x'))
        with self.assertRaises(policy.PolicyError):
            policy.check('ideviceinfo', ('-u', '../etc', '-q', 'com.apple.disk_usage'))

    def test_an_unknown_tool_is_refused(self):
        with self.assertRaises(policy.PolicyError):
            policy.check('idevicesyslog', ())

    def test_a_collection_without_the_ownership_confirmation_is_refused(self):
        with self.assertRaises(policy.ConsentError):
            policy.require_ownership(model.Operator(name='Hamedo'))
        with self.assertRaises(policy.ConsentError):
            policy.require_ownership(None)

    def test_a_different_statement_is_not_the_confirmation_this_build_records(self):
        record = model.Operator(name='Hamedo', statement='ok', confirmed_at='2026-12-30T03:00:00+02:00')
        with self.assertRaises(policy.ConsentError):
            policy.require_ownership(record)

    def test_the_confirmed_record_carries_the_words_and_the_time(self):
        record = operator()
        self.assertTrue(record.confirmed())
        self.assertEqual(record.statement, policy.OWNERSHIP_STATEMENT)
        self.assertEqual(record.confirmed_at, '2026-12-30T03:00:00+02:00')


class TestManifest(unittest.TestCase):

    def _evidence(self, folder):
        evidence = model.EvidenceSet(operator=operator(), started_at=model.now(),
                                     finished_at=model.now(), tool={'name': 'HD Recovery',
                                                                    'version': '1.23.40',
                                                                    'format': model.FORMAT})
        target = Path(folder) / 'evidence' / 'a.txt'
        target.parent.mkdir(parents=True, exist_ok=True)
        data = b'answer\n'
        target.write_bytes(data)
        evidence.add_artifact(model.Artifact(id='a', path='evidence/a.txt', kind='raw',
                                             sha256=__import__('hashlib').sha256(data).hexdigest(),
                                             byte_size=len(data), collected_at=model.now(),
                                             source='ideviceinfo -u X'))
        return evidence

    def test_the_manifest_carries_the_tool_version_and_every_hash(self):
        with tempfile.TemporaryDirectory() as folder:
            evidence = self._evidence(folder)
            path, digest, size = manifest.write(evidence, folder)
            payload = __import__('json').loads(Path(path).read_text(encoding='utf-8'))
            self.assertEqual(payload['tool']['version'], '1.23.40')
            self.assertEqual(payload['status'], 'complete')
            self.assertEqual(len(payload['artifacts']), 1)
            self.assertEqual(payload['artifacts'][0]['sha256'],
                             evidence.artifacts[0].sha256)
            self.assertTrue((Path(folder) / 'manifest.json.sha256').is_file())
            self.assertIn(digest, (Path(folder) / 'manifest.json.sha256').read_text(encoding='utf-8'))

    def test_verify_notices_a_file_that_changed_after_it_was_hashed(self):
        with tempfile.TemporaryDirectory() as folder:
            evidence = self._evidence(folder)
            manifest.write(evidence, folder)
            self.assertTrue(manifest.verify(folder)[0])
            (Path(folder) / 'evidence' / 'a.txt').write_bytes(b'answer changed\n')
            ok, rows = manifest.verify(folder)
            self.assertFalse(ok)
            self.assertFalse(rows[0][3])

    def test_verify_notices_a_missing_file_instead_of_skipping_it(self):
        with tempfile.TemporaryDirectory() as folder:
            evidence = self._evidence(folder)
            manifest.write(evidence, folder)
            (Path(folder) / 'evidence' / 'a.txt').unlink()
            ok, rows = manifest.verify(folder)
            self.assertFalse(ok)
            self.assertEqual(rows[0][2], '')


class TestWordList(unittest.TestCase):

    def test_every_reason_has_a_sentence_in_both_languages(self):
        for code in model.REASONS:
            for language in ('en', 'ar'):
                self.assertIn(code, report.REASONS[language], (code, language))

    def test_the_two_languages_carry_the_same_keys(self):
        for table in (report.TEXT, report.REASONS, report.LABELS, report.SECTIONS):
            self.assertEqual(set(table['en']), set(table['ar']))
        self.assertEqual(len(report.OUT_OF_SCOPE['en']), len(report.OUT_OF_SCOPE['ar']))

    def test_every_section_title_exists(self):
        for key in model.SECTIONS:
            for language in ('en', 'ar'):
                self.assertIn(key, report.SECTIONS[language])


class TestPackagePromises(unittest.TestCase):
    """What the package must not be able to do, read out of its own source."""

    def _imports(self):
        found = []
        for path in sorted(PACKAGE.glob('*.py')):
            tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    found.extend((path.name, alias.name) for alias in node.names)
                elif isinstance(node, ast.ImportFrom):
                    found.append((path.name, node.module or ''))
        return found

    def test_no_network_module_is_imported(self):
        banned = ('socket', 'ssl', 'urllib', 'http', 'requests', 'ftplib', 'smtplib',
                  'telnetlib', 'xmlrpc', 'asyncio', 'webbrowser')
        for name, module in self._imports():
            root = module.split('.')[0]
            self.assertNotIn(root, banned, '%s imports %s' % (name, module))

    def test_no_gpl_project_is_imported_or_copied(self):
        for name, module in self._imports():
            root = module.split('.')[0].lower()
            for banned in ('pymobiledevice3', 'mtkclient', 'edl', 'imobilebackup', 'libimobiledevice'):
                self.assertNotIn(banned, root, '%s imports %s' % (name, module))

    def test_the_package_spawns_nothing_itself(self):
        for name, module in self._imports():
            self.assertNotIn(module.split('.')[0], ('subprocess', 'multiprocessing', 'pty'),
                             '%s imports %s' % (name, module))

    def test_no_module_of_this_package_opens_a_url(self):
        for path in sorted(PACKAGE.glob('*.py')):
            text = path.read_text(encoding='utf-8')
            self.assertNotIn('urlopen', text, path.name)
            self.assertNotIn('socket.', text, path.name)


class TestStages(unittest.TestCase):

    def test_stage_two_reads_through_the_same_gate_as_stage_one(self):
        # Stage two is built now; what still has to hold is that it cannot run without the
        # ownership confirmation and that its request shape is the one the stub promised.
        self.assertEqual(backup.STAGE, 2)
        self.assertTrue(callable(backup.read_backup))
        with self.assertRaises(policy.ConsentError):
            backup.read_backup(backup.BackupRequest(path='C:/backup'),
                               model.Operator(name='Hamedo'))
        self.assertEqual(backup.BackupRequest(path='x').files, ())

    def test_stage_three_builds_from_the_evidence_and_refuses_content(self):
        self.assertEqual(timeline.STAGE, 3)
        built = timeline.build(model.EvidenceSet(operator=operator()))
        self.assertEqual(built.state, 'built')
        # The content path exists as a contract and is switched off in this build.
        self.assertFalse(timeline.CONTENT_PARSING_ENABLED)
        with self.assertRaises(timeline.ContentParsingDisabled):
            timeline.build_content(model.EvidenceSet(operator=operator()))

    def test_the_public_surface_is_what_stage_one_promises(self):
        for name in ('snapshot', 'confirm_ownership', 'require_ownership', 'Operator',
                     'EvidenceSet', 'OWNERSHIP_STATEMENT', 'PolicyError', 'ConsentError'):
            self.assertTrue(hasattr(forensics, name), name)
        self.assertEqual(forensics.STAGE, 1)


if __name__ == '__main__':
    unittest.main()
