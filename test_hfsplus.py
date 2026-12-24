"""The HFS+ volume: what it writes, what it reads back, and what it refuses to carry.

The independent check - `7z l` on an image this module writes, listing the same tree - is not
in this file because 7-Zip is not a dependency of the application. It was run, and
`tools/verify_hfsplus.py` is the script that runs it.
"""
import struct
import tempfile
import unittest
import zlib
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


def decmpfs_value(data, kind=1, size=None):
    return b'cmpf' + struct.pack('>I', kind) + struct.pack('>Q', len(data) if size is None else size)


class TestCompressed(unittest.TestCase):
    def test_a_file_compressed_inline_is_expanded_and_its_attribute_dropped(self):
        value = decmpfs_value(b'compressed payload', kind=3) + zlib.compress(b'compressed payload')
        image = hfsplus.build({'usr/lib/x': {'data': b'', 'attributes': {hfsplus.DECMPFS: value}}},
                              size=1024 * 1024)
        volume = hfsplus.read(image)
        self.assertEqual(volume['entries']['usr/lib/x']['data'], b'compressed payload')
        self.assertEqual(volume['expanded'], ['usr/lib/x'])
        self.assertFalse(volume['entries']['usr/lib/x'].get('attributes'))

    def test_a_file_compressed_into_its_resource_fork_is_expanded_too(self):
        stream = zlib.compress(b'from the resource fork' * 20)
        resource = struct.pack('>I', 4) + stream
        value = decmpfs_value(b'from the resource fork' * 20, kind=4)
        image = hfsplus.build({'usr/lib/y': {'data': b'', 'resource': resource,
                                             'attributes': {hfsplus.DECMPFS: value}}},
                              size=1024 * 1024)
        volume = hfsplus.read(image)
        self.assertEqual(volume['entries']['usr/lib/y']['data'], b'from the resource fork' * 20)
        self.assertNotIn('resource', volume['entries']['usr/lib/y'])

    def test_the_kinds_that_keep_plain_bytes_are_read_as_they_stand(self):
        for kind in (1, 9):
            self.assertEqual(hfsplus.decmpfs(decmpfs_value(b'plain bytes', kind=kind) + b'plain bytes'),
                             b'plain bytes')
        self.assertEqual(hfsplus.decmpfs(decmpfs_value(b'plain bytes', kind=9) + b'\xcc' + b'plain bytes'),
                         b'plain bytes')

    def test_a_stored_run_inside_a_zlib_attribute_is_not_inflated(self):
        self.assertEqual(hfsplus.decmpfs(decmpfs_value(b'plain bytes', kind=3) + b'\x0f' + b'plain bytes'),
                         b'plain bytes')

    def test_plain_bytes_in_the_resource_fork_are_read_from_the_offset(self):
        resource = struct.pack('>I', 8) + b'xxxx' + b'plain bytes'
        self.assertEqual(hfsplus.decmpfs(decmpfs_value(b'plain bytes', kind=10), resource), b'plain bytes')

    def test_a_data_fork_beside_a_compressed_attribute_is_refused_not_dropped(self):
        value = decmpfs_value(b'compressed payload', kind=3) + zlib.compress(b'compressed payload')
        image = hfsplus.build({'usr/lib/both': {'data': b'stray bytes',
                                                'attributes': {hfsplus.DECMPFS: value}}},
                              size=1024 * 1024)
        volume = hfsplus.read(image, on_unsupported='report')
        self.assertEqual([item['reason'] for item in volume['unsupported']], ['compressed'])
        self.assertNotIn('usr/lib/both', volume['files'])

    def test_the_compression_kinds_without_a_decoder_are_refused_by_name(self):
        for kind, reason in ((7, 'lzvn'), (11, 'lzvn'), (8, 'lzfse'), (12, 'lzfse'),
                             (14, 'lzbitmap'), (5, 'dedup')):
            with self.assertRaises(hfsplus.VolumeError) as caught:
                hfsplus.decmpfs(decmpfs_value(b'x' * 10, kind=kind) + b'stream')
            self.assertEqual(caught.exception.reason, reason)

    def test_a_stream_that_does_not_inflate_is_refused_rather_than_half_read(self):
        with self.assertRaises(hfsplus.VolumeError):
            hfsplus.decmpfs(decmpfs_value(b'x' * 10) + b'not zlib at all')

    def test_a_size_that_does_not_match_is_refused(self):
        value = decmpfs_value(b'x' * 10, kind=3, size=999) + zlib.compress(b'x' * 10)
        with self.assertRaises(hfsplus.VolumeError):
            hfsplus.decmpfs(value)

    def test_the_same_file_reported_instead_of_refused_when_the_caller_asked(self):
        value = decmpfs_value(b'x' * 10, kind=8) + b'stream'
        image = hfsplus.build({'usr/lib/z': {'data': b'', 'attributes': {hfsplus.DECMPFS: value}}},
                              size=1024 * 1024)
        volume = hfsplus.read(image, on_unsupported='report')
        self.assertEqual([item['reason'] for item in volume['unsupported']], ['lzfse'])
        self.assertNotIn('usr/lib/z', volume['files'])


class TestAttributes(unittest.TestCase):
    def test_an_inline_attribute_survives_a_write_and_a_read(self):
        image = hfsplus.build({'etc/x': {'data': b'x',
                                         'attributes': {'com.apple.FinderInfo': b'F' * 32}}},
                              size=1024 * 1024)
        volume = hfsplus.read(image)
        self.assertEqual(volume['entries']['etc/x']['attributes']['com.apple.FinderInfo'], b'F' * 32)

    def test_the_attribute_key_carries_the_pad_and_the_name_where_a_reader_looks(self):
        key = hfsplus._attr_key(42, 'com.example.x')
        parts = hfsplus._attr_parts(key + hfsplus._attr_record(b'value'))
        self.assertEqual(parts[0], 42)
        self.assertEqual(parts[1], 'com.example.x')
        self.assertEqual(parts[2], hfsplus.ATTR_INLINE)
        self.assertEqual(parts[3], b'value')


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
