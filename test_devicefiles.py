"""The device file browser: what it lists, what it copies, and what it refuses to do.

The tool is a stand-in, not a phone: a script named afcclient.exe that speaks the same two
commands and prints the same listing shape. That is enough to hold the three things this
module is allowed to get wrong:

  * it may only ever emit `ls` and `get`, so a caller cannot turn the file browser into a
    way to write to somebody's phone;
  * an empty folder and a refused service must not look the same;
  * a name the tool cannot address has to be reported, not silently dropped.
"""
import os
import tempfile
import unittest
from pathlib import Path

import devicefiles

FAKE = r'''#!/usr/bin/env python3
import sys
for line in sys.stdin.read().splitlines():
    line = line.strip()
    if line.startswith('ls -l'):
        path = line[5:].strip()
        if path == '/DCIM':
            print('drwxr-xr-x    2 mobile   mobile          160 01 Jan 2026 10:00:00 100APPLE')
            print('-rw-r--r--    1 mobile   mobile       123456 02 Jan 2026 11:22:33 IMG_0001.JPG')
            print('-rw-r--r--    1 mobile   mobile         2048 03 Jan 2026 12:00:00 my photo.jpg')
        elif path == '/empty':
            pass
        elif path == '/locked':
            print("afcclient: Failed to list '/locked': Device locked (13)")
            sys.exit(1)
    elif line.startswith('get '):
        _, remote, local = line.split(' ', 2)
        with open(local, 'wb') as handle:
            handle.write(b'photo-bytes')
'''


@unittest.skipIf(os.name == 'nt', 'the fake engine tool is a POSIX script; Windows cannot start it')
class DeviceFiles(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / 'deps/bin').mkdir(parents=True)
        tool = self.root / 'deps/bin/afcclient.exe'
        tool.write_text(FAKE, encoding='utf-8')
        tool.chmod(0o755)
        self.dest = Path(tempfile.mkdtemp())

    def test_listing_splits_folders_from_files(self):
        rows = devicefiles.listdir(self.root, 'udid', '/DCIM')
        self.assertEqual([r['name'] for r in rows], ['100APPLE', 'IMG_0001.JPG', 'my photo.jpg'])
        self.assertTrue(rows[0]['dir'])
        self.assertEqual(rows[1]['size'], 123456)
        self.assertEqual(rows[1]['path'], '/DCIM/IMG_0001.JPG')
        self.assertEqual(rows[2]['mtime'] > 0, True)

    def test_empty_folder_is_not_a_refusal(self):
        self.assertEqual(devicefiles.listdir(self.root, 'udid', '/empty'), [])

    def test_refusal_is_named_not_shown_as_empty(self):
        with self.assertRaises(ValueError) as caught:
            devicefiles.listdir(self.root, 'udid', '/locked')
        self.assertIn('Device locked', str(caught.exception))

    def test_only_ls_and_get_can_be_emitted(self):
        self.assertEqual(devicefiles.script(['ls -l /DCIM', 'get /DCIM/a.jpg /tmp/a.jpg']),
                         'ls -l /DCIM\nget /DCIM/a.jpg /tmp/a.jpg\nquit\n')
        for bad in ('rm /DCIM/a.jpg', 'mkdir /DCIM/x', 'mv /a /b', 'put /tmp/a /DCIM/a', ''):
            with self.assertRaises(ValueError):
                devicefiles.script([bad])

    def test_a_newline_cannot_smuggle_a_second_command(self):
        with self.assertRaises(ValueError):
            devicefiles.script(['get /DCIM/a.jpg /tmp/a.jpg\nrm /DCIM/a.jpg'])

    def test_relative_paths_are_refused(self):
        with self.assertRaises(ValueError):
            devicefiles.listdir(self.root, 'udid', 'DCIM')

    def test_pull_copies_and_names_what_it_skipped(self):
        result = devicefiles.pull(self.root, 'udid',
                                  ['/DCIM/IMG_0001.JPG', '/DCIM/my photo.jpg'], self.dest)
        self.assertEqual(result['count'], 1)
        self.assertEqual(result['bytes'], len(b'photo-bytes'))
        self.assertEqual(result['files'][0]['name'], 'IMG_0001.JPG')
        self.assertEqual(len(result['skipped']), 1)
        self.assertEqual(result['skipped'][0]['path'], '/DCIM/my photo.jpg')

    def test_a_missing_tool_is_a_sentence(self):
        with self.assertRaises(ValueError) as caught:
            devicefiles.listdir(tempfile.mkdtemp(), 'udid', '/')
        self.assertIn('afcclient', str(caught.exception))

    def test_available_reports_an_old_engine(self):
        self.assertTrue(devicefiles.available(self.root))
        self.assertFalse(devicefiles.available(tempfile.mkdtemp()))


if __name__ == '__main__':
    unittest.main()
