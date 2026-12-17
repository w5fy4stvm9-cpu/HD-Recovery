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
        self.assertEqual(sorted(data['artifacts']), ['device', 'flash', 'fuse', 'panic'])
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
