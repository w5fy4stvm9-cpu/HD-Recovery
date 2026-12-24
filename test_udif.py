"""UDIF: the chunk table, the resource fork and the trailer, read back and refused by name.

As with the HFS+ tests, the independent check (`7z l` opening a written image) lives in
`tools/verify_hfsplus.py`, because 7-Zip is not a dependency of the application.
"""
import struct
import unittest
import zlib

import udif


def chunks(image, chunk_size=1 << 20):
    return udif.write(image, chunk_size=chunk_size)


class TestRoundTrip(unittest.TestCase):
    def test_an_image_written_here_reads_back_byte_for_byte(self):
        image = bytes(range(256)) * 4000
        dmg = chunks(image)
        self.assertEqual(udif.read(dmg), image)

    def test_the_trailer_is_a_koly_header_with_the_sector_count(self):
        image = b'\x00' * 4096
        dmg = chunks(image)
        self.assertEqual(dmg[-512:-508], b'koly')
        fields = udif._trailer(dmg)
        self.assertEqual(fields['sectors'], 8)
        self.assertEqual(fields['data_length'] + fields['rsrc_length'] + 512, len(dmg))

    def test_an_image_of_several_chunks_still_reads_back(self):
        # a disk image is made of whole sectors, so what comes back is the input padded to the
        # next sector: that is the format, not a loss
        image = bytes((index * 7) % 251 for index in range(3 * 1024 * 1024 + 123))
        dmg = chunks(image, chunk_size=1024 * 1024)
        expected = image + b'\x00' * ((-len(image)) % 512)
        self.assertEqual(udif.read(dmg), expected)
        self.assertGreater(len(dmg), 512)


class TestChunks(unittest.TestCase):
    def _image(self, runs, data, sectors):
        table = udif._mish(0, sectors, 0, runs)
        fork = udif._resource_fork([(b'blkx', 0, table), (b'plst', 0, struct.pack('>HH', 1, 0))])
        return data + fork + udif._koly(sectors, len(data), len(data), len(fork))

    def test_a_zero_chunk_leaves_zeroes_and_a_raw_chunk_is_copied(self):
        payload = b'R' * 512
        runs = [(udif.ZERO, 0, 0, 1, 0, 0),
                (udif.RAW, 0, 1, 1, 0, len(payload)),
                (udif.LAST, 0, 2, 0, len(payload), 0)]
        image = self._image(runs, payload, 2)
        self.assertEqual(udif.read(image), b'\x00' * 512 + payload)

    def test_a_zlib_chunk_is_decompressed(self):
        payload = b'Z' * 1024
        packed = zlib.compress(payload)
        runs = [(udif.ZLIB, 0, 0, 2, 0, len(packed)), (udif.LAST, 0, 2, 0, len(packed), 0)]
        self.assertEqual(udif.read(self._image(runs, packed, 2)), payload)

    def test_an_lzfse_chunk_is_refused_by_name_and_not_guessed(self):
        runs = [(udif.LZFSE, 0, 0, 1, 0, 8), (udif.LAST, 0, 1, 0, 8, 0)]
        with self.assertRaises(udif.ImageError) as caught:
            udif.read(self._image(runs, b'12345678', 1))
        self.assertEqual(caught.exception.reason, 'lzfse')


class TestTrailer(unittest.TestCase):
    def test_a_file_without_a_trailer_is_not_an_image(self):
        with self.assertRaises(udif.ImageError) as caught:
            udif.read(b'\x00' * 4096)
        self.assertEqual(caught.exception.reason, 'not-dmg')


class TestVolume(unittest.TestCase):
    def test_a_bare_volume_is_returned_as_it_is(self):
        image = b'\x00' * 1024 + b'H+' + b'\x00' * 4096
        self.assertEqual(udif.volume(image), image)

    def test_a_volume_behind_a_partition_map_is_found_by_its_partition_type(self):
        volume = b'\x00' * 1024 + b'H+' + b'\x00' * 3072
        blocks = bytearray(512)
        struct.pack_into('>I', blocks, 4, 1)  # one partition map entry follows the driver block
        blocks = bytes(blocks)
        entry = bytearray(512)
        entry[0:2] = b'PM'
        struct.pack_into('>II', entry, 8, 4, 8)          # start block, block count
        entry[48:80] = b'Apple_HFS'.ljust(32, b'\x00')
        image = blocks + bytes(entry) + b'\x00' * (512 * 2) + volume
        self.assertEqual(udif.volume(image)[1024:1026], b'H+')


if __name__ == '__main__':
    unittest.main()
