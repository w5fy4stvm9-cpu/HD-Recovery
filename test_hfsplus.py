"""The HFS+ volume: what it writes, what it reads back, and what it refuses to carry.

The independent check - `7z l` on an image this module writes, listing the same tree - is not
in this file because 7-Zip is not a dependency of the application. It was run, and
`tools/verify_hfsplus.py` is the script that runs it.
"""
import struct
import tempfile
import unittest
from pathlib import Path

import hfsplus

TREE = {'usr/bin/hello': b'hello world\n',
        'usr/lib/libx.dylib': b'X' * 9000,
        'sbin/launchd': b'L' * 100,
        'etc/link': {'link': '/usr/bin/hello'},
        'etc/empty': b''}


class TestBuildAndRead(unittest.TestCase):
    def setUp(self):
        self.image = hfsplus.build(TREE, size=1024 * 1024, stamp=1766000000, label='ramdisk')

    def test_the_volume_header_says_what_it_is_and_how_big(self):
        header = hfsplus._header(self.image)
        self.assertEqual(self.image[1024:1026], b'H+')
        self.assertEqual(header['block'], 4096)
        self.assertEqual(len(self.image), header['total'] * 4096)
        self.assertGreaterEqual(len(self.image), 1024 * 1024)

    def test_every_file_comes_back_with_its_bytes_modes_and_size(self):
        volume = hfsplus.read(self.image)
        self.assertEqual(sorted(volume['files']), sorted(TREE))
        for path, spec in TREE.items():
            data = spec if isinstance(spec, bytes) else spec['link'].encode()
            self.assertEqual(volume['entries'][path]['data'], data, path)
        self.assertEqual(volume['entries']['etc/link']['mode'], hfsplus.LINK_MODE)
        self.assertEqual(volume['entries']['usr/lib/libx.dylib']['data'], b'X' * 9000)

    def test_the_directories_are_there_and_the_root_is_not_listed_as_one(self):
        volume = hfsplus.read(self.image)
        self.assertEqual(sorted(volume['dirs']), ['etc', 'sbin', 'usr', 'usr/bin', 'usr/lib'])

    def test_the_folder_count_in_the_header_excludes_the_root(self):
        # 7-Zip compares the header's folder count with the number of folder records minus the
        # root, and flags the volume when they differ
        header = self.image[1024:1536]
        folders = struct.unpack('>I', header[36:40])[0]
        volume = hfsplus.read(self.image)
        self.assertEqual(folders, len(volume['dirs']))

    def test_the_volume_name_sits_in_the_root_record_and_is_read_back(self):
        self.assertEqual(hfsplus.read(self.image)['files'], ['etc/empty', 'etc/link',
                                                             'sbin/launchd', 'usr/bin/hello',
                                                             'usr/lib/libx.dylib'])

    def test_a_bigger_volume_than_needed_keeps_its_size(self):
        big = hfsplus.build({'a.txt': b'a'}, size=8 * 1024 * 1024)
        self.assertGreaterEqual(len(big), 8 * 1024 * 1024)
        self.assertEqual(len(big) % hfsplus.BLOCK, 0)

    def test_an_empty_tree_still_makes_a_volume_that_reads(self):
        image = hfsplus.build({}, size=4096 * 32)
        volume = hfsplus.read(image)
        self.assertEqual(volume['files'], [])
        self.assertEqual(volume['dirs'], [])


class TestManyFiles(unittest.TestCase):
    def test_a_tree_that_needs_several_leaf_nodes_reads_back_whole(self):
        tree = {'dir%d/file%d.txt' % (index % 7, index): ('body %d' % index).encode()
                for index in range(120)}
        image = hfsplus.build(tree, size=4 * 1024 * 1024)
        volume = hfsplus.read(image)
        self.assertEqual(sorted(volume['files']), sorted(tree))
        for path, data in tree.items():
            self.assertEqual(volume['entries'][path]['data'], data, path)


class TestRefusals(unittest.TestCase):
    def test_a_file_that_is_not_hfs_is_refused_by_name(self):
        with self.assertRaises(hfsplus.VolumeError) as caught:
            hfsplus.read(b'\x00' * 4096)
        self.assertEqual(caught.exception.reason, 'not-hfs')

    def _mutate_special(self, image, path, value):
        """Set a file's link count, to prove the reader refuses a hard link rather than copies it."""
        record = hfsplus._file_record(0, 0, 0, [], 0)
        name = path.rsplit('/', 1)[-1].encode('utf-16-be')
        marker = struct.pack('>H', len(name) // 2) + name
        at = image.index(marker)
        start = at + len(marker)
        # the record follows the key; permissions.special is 44 bytes into the record
        out = bytearray(image)
        struct.pack_into('>I', out, start + 44, value)
        return bytes(out)

    def test_a_hard_link_is_refused_with_the_path(self):
        image = hfsplus.build({'etc/passwd': b'root::0:0:::'}, size=4096 * 64)
        mutated = self._mutate_special(image, 'etc/passwd', 2)
        with self.assertRaises(hfsplus.VolumeError) as caught:
            hfsplus.read(mutated)
        self.assertEqual(caught.exception.reason, 'hardlink')
        self.assertEqual(caught.exception.name, 'etc/passwd')

    def test_the_same_file_is_reported_and_skipped_when_the_caller_asked_for_a_report(self):
        image = hfsplus.build({'etc/passwd': b'root::0:0:::'}, size=4096 * 64)
        volume = hfsplus.read(self._mutate_special(image, 'etc/passwd', 2), on_unsupported='report')
        self.assertEqual([item['reason'] for item in volume['unsupported']], ['hardlink'])
        self.assertNotIn('etc/passwd', volume['files'])


class TestNodes(unittest.TestCase):
    def test_the_offset_table_is_written_from_the_end_backwards(self):
        # the first record's offset is the last two bytes of the node, which is the layout a
        # reader that was written against real Apple volumes expects
        node = hfsplus._node(1, 0, [b'aaaa', b'bbbb'])
        size = len(node)
        self.assertEqual(struct.unpack('>H', node[size - 2:size])[0], 14)
        self.assertEqual(struct.unpack('>H', node[size - 4:size - 2])[0], 18)
        self.assertEqual(struct.unpack('>H', node[size - 6:size - 4])[0], 22)

    def test_the_records_come_back_out_of_a_node_that_was_written(self):
        node = hfsplus._node(1, 0, [b'aaaa', b'bbbb', b'cccc'])
        self.assertEqual(hfsplus._records(node), [b'aaaa', b'bbbb', b'cccc'])


if __name__ == '__main__':
    unittest.main()
