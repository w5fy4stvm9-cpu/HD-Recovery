"""A session folder: what it writes, what it refuses, and what it reads back."""
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import session

DEVICE = {'ProductType': 'iPhone14,2', 'SerialNumber': 'A1B2C3D4E5F6'}
WHEN = datetime(2026, 12, 17, 8, 15)


class TestCreate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name) / 'session'

    def test_the_file_name_is_the_approved_one_for_the_phone(self):
        data = session.create(self.folder, DEVICE, {}, WHEN)
        self.assertEqual(data['file'], 'iPhone-13-Pro_A1B2C3D4E5F6_2026-12-17_0815.pdf')

    def test_every_artifact_is_present_and_an_unread_one_says_not_read(self):
        data = session.create(self.folder, DEVICE, {'panic': session.artifact('read', 'panic-full.ips')}, WHEN)
        self.assertEqual(sorted(data['artifacts']), ['device', 'env', 'flash', 'fuse', 'panic'])
        self.assertEqual(data['artifacts']['fuse']['state'], 'not-read')
        self.assertEqual(data['artifacts']['panic']['state'], 'read')
        self.assertEqual(data['artifacts']['panic']['source'], 'panic-full.ips')

    def test_the_json_is_on_disk_and_reads_back_the_same(self):
        data = session.create(self.folder, DEVICE, {}, WHEN)
        again = session.load(self.folder)
        self.assertEqual(again, data)
        self.assertTrue((self.folder / 'session.json').is_file())

    def test_a_state_outside_the_three_is_refused(self):
        with self.assertRaises(ValueError):
            session.artifact('maybe')

    def test_an_artifact_that_is_not_one_of_the_four_is_refused(self):
        with self.assertRaises(ValueError):
            session.create(self.folder, DEVICE, {'battery': session.artifact('read')}, WHEN)


class TestOnePhoneOnly(unittest.TestCase):
    """The report is about one phone. An artifact from another one must not slip in quietly."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name) / 'session'

    def test_an_artifact_with_another_serial_refuses_the_whole_session(self):
        with self.assertRaises(ValueError) as caught:
            session.create(self.folder, DEVICE,
                           {'fuse': session.artifact('read', device={'serial': 'ZZZZ9999'})}, WHEN)
        self.assertIn('another phone', str(caught.exception))
        self.assertIn('ZZZZ9999', str(caught.exception))
        self.assertFalse((self.folder / 'session.json').exists())

    def test_a_chip_that_contradicts_the_device_is_marked_with_both_numbers(self):
        data = session.create(self.folder, DEVICE,
                              {'fuse': session.artifact('read', device={'cpid': '0x8030'})}, WHEN)
        marked = data['artifacts']['fuse']['mismatch']
        self.assertEqual(marked['kind'], 'chip')
        self.assertEqual(marked['ours'], '0x8110')   # what the app's own table says iPhone14,2 reports
        self.assertEqual(marked['theirs'], '0x8030')

    def test_the_chip_the_device_really_has_is_not_marked(self):
        data = session.create(self.folder, DEVICE,
                              {'fuse': session.artifact('read', device={'cpid': '0x8110'})}, WHEN)
        self.assertEqual(data['artifacts']['fuse']['mismatch'], {})

    def test_an_artifact_that_says_nothing_about_its_phone_is_not_marked(self):
        data = session.create(self.folder, DEVICE, {'fuse': session.artifact('read')}, WHEN)
        self.assertEqual(data['artifacts']['fuse']['mismatch'], {})

    def test_a_device_the_table_has_no_row_for_is_not_called_a_match(self):
        self.assertEqual(session.expected_chip('iPhone99,9'), '')
        data = session.create(self.folder, {'ProductType': 'iPhone99,9', 'SerialNumber': 'A1B2C3D4E5F6'},
                              {'fuse': session.artifact('read', device={'cpid': '0x8030'})}, WHEN)
        self.assertEqual(data['artifacts']['fuse']['mismatch'], {})


class TestEachCheck(unittest.TestCase):
    """One mismatched pair per check, and the sentence each one produces."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name) / 'session'
        self.device = {'ProductType': 'iPhone14,2', 'SerialNumber': 'A1B2C3D4E5F6', 'BuildVersion': '22D82'}

    def kinds(self, artifacts):
        data = session.create(self.folder, self.device, artifacts, WHEN)
        return {name: [m['kind'] for m in rec['mismatches']] for name, rec in data['artifacts'].items()}

    def test_the_chip_check_catches_a_dump_from_another_family(self):
        kinds = self.kinds({'fuse': session.artifact('read', device={'model': '8030'})})
        self.assertEqual(kinds['fuse'], ['chip'])

    def test_the_board_check_catches_a_dump_from_another_board(self):
        kinds = self.kinds({'fuse': session.artifact('read', device={'board': '0x02'})})
        self.assertEqual(kinds['fuse'], ['board'])

    def test_the_build_check_catches_a_panic_from_another_build(self):
        kinds = self.kinds({'panic': session.artifact('read', device={'product': 'iPhone14,2', 'build': '22B83'})})
        self.assertEqual(kinds['panic'], ['build'])

    def test_the_model_check_refuses_a_panic_from_another_model(self):
        with self.assertRaises(ValueError) as caught:
            self.kinds({'panic': session.artifact('read', device={'product': 'iPhone17,1'})})
        self.assertIn('iPhone17,1', str(caught.exception))

    def test_the_serial_check_refuses_a_dump_from_another_phone(self):
        with self.assertRaises(ValueError) as caught:
            self.kinds({'fuse': session.artifact('read', device={'serial': 'ZZZZ9999'})})
        self.assertIn('ZZZZ9999', str(caught.exception))

    def test_a_device_with_no_row_in_the_table_is_marked_unchecked_not_passed(self):
        data = session.create(self.folder, {'ProductType': 'iPhone99,9', 'SerialNumber': 'A1B2C3D4E5F6'},
                              {'fuse': session.artifact('read', device={'model': '8030'})}, WHEN)
        self.assertTrue(data['artifacts']['fuse']['unchecked'])
        self.assertEqual(data['artifacts']['fuse']['mismatches'], [])

    def test_a_phone_whose_artifacts_agree_is_marked_checked_and_clean(self):
        data = session.create(self.folder, self.device,
                              {'fuse': session.artifact('read', device={'model': '8110', 'board': '0x0C'})}, WHEN)
        self.assertFalse(data['artifacts']['fuse']['unchecked'])
        self.assertEqual(data['artifacts']['fuse']['mismatches'], [])


class TestLoad(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def test_a_folder_without_a_session_says_so(self):
        with self.assertRaises(ValueError) as caught:
            session.load(self.folder)
        self.assertIn('session.json', str(caught.exception))

    def test_a_broken_file_is_named_as_broken(self):
        (self.folder / 'session.json').write_text('{not json', encoding='utf-8')
        with self.assertRaises(ValueError) as caught:
            session.load(self.folder)
        self.assertIn('not readable JSON', str(caught.exception))

    def test_an_artifact_with_a_state_nobody_defined_is_refused(self):
        (self.folder / 'session.json').write_text(json.dumps({
            'id': 'x', 'created': '2026-12-17 08:15', 'device': DEVICE,
            'artifacts': {name: {'state': 'maybe'} for name in session.ARTIFACTS}}), encoding='utf-8')
        with self.assertRaises(ValueError) as caught:
            session.load(self.folder)
        self.assertIn('state', str(caught.exception))


if __name__ == '__main__':
    unittest.main()
