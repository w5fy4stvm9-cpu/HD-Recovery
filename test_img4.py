"""The IMG4 envelope: what it reads, what it writes, and what it refuses to pretend.

The cross-check against an independent parser is not in this file because that parser is not a
dependency of the application. It was run once, both ways, with a real Apple IM4M out of a
saved SHSH ticket, and the script that does it is `tools/verify_img4.py`.
"""
import unittest

import img4

MANIFEST = img4._sequence(img4._ia5('IM4M'), img4._tlv(0x02, b'\x00'),
                          img4._tlv(0x31, b''), img4._tlv(0x04, b'signature'))


class TestRead(unittest.TestCase):
    def test_an_envelope_written_here_reads_back_with_its_type_and_payload(self):
        data = img4.wrap('ibss', b'payload bytes', manifest=MANIFEST, description='iBSS')
        info = img4.read(data)
        self.assertEqual(info['format'], 'IMG4')
        self.assertEqual(info['type'], 'ibss')
        self.assertEqual(info['payload'], b'payload bytes')
        self.assertEqual(info['description'], 'iBSS')

    def test_the_manifest_is_carried_byte_for_byte(self):
        data = img4.wrap('ibec', b'x', manifest=MANIFEST)
        self.assertEqual(img4.read(data)['manifest'], MANIFEST)

    def test_a_bare_im4m_is_read_as_a_manifest_and_not_as_an_unreadable_blob(self):
        info = img4.read(MANIFEST)
        self.assertEqual(info['format'], 'IM4M')
        self.assertEqual(info['manifest'], MANIFEST)

    def test_a_bare_im4p_is_read_as_a_payload(self):
        im4p = img4._sequence(img4._ia5('IM4P'), img4._ia5('rdsk'), img4._ia5('disk'),
                              img4._octets(b'disk bytes'))
        info = img4.read(im4p)
        self.assertEqual(info['format'], 'IM4P')
        self.assertEqual(info['type'], 'rdsk')
        self.assertEqual(info['payload'], b'disk bytes')

    def test_a_file_that_is_not_an_envelope_comes_back_raw_with_its_bytes_intact(self):
        for blob in (b'', b'koly' + b'\x00' * 40, b'\x30\x03\x16\x01X'):
            info = img4.read(blob)
            self.assertEqual(info['format'], 'raw')
            self.assertEqual(info['payload'], blob)
            self.assertEqual(info['type'], '')

    def test_a_truncated_envelope_is_raw_rather_than_a_half_read(self):
        data = img4.wrap('ibss', b'payload' * 40, manifest=MANIFEST)
        self.assertEqual(img4.read(data[:20])['format'], 'raw')

    def test_an_envelope_whose_payload_is_missing_still_names_its_type(self):
        only_type = img4._sequence(img4._ia5('IMG4'),
                                   img4._sequence(img4._ia5('IM4P'), img4._ia5('ibec'),
                                                  img4._ia5('')))
        info = img4.read(only_type)
        self.assertEqual(info['format'], 'IMG4')
        self.assertEqual(info['type'], 'ibec')
        self.assertEqual(info['payload'], b'')


class TestWrite(unittest.TestCase):
    def test_a_type_must_be_four_characters(self):
        with self.assertRaises(img4.FormatError):
            img4.wrap('ib', b'x')

    def test_an_envelope_without_a_manifest_is_still_an_envelope(self):
        info = img4.read(img4.wrap('rdtr', b'dt'))
        self.assertEqual(info['format'], 'IMG4')
        self.assertEqual(info['manifest'], b'')

    def test_the_manifest_sits_in_a_context_tag_and_not_in_a_plain_sequence(self):
        # A parser that expects the real structure reads the manifest out of tag 0xA0; writing
        # it as a bare SEQUENCE produced a file an independent parser refused, which is why
        # this is asserted rather than left to the round trip.
        data = img4.wrap('ibss', b'x', manifest=MANIFEST)
        self.assertIn(bytes([img4.CONTEXT_MANIFEST]), data)


class TestDescribe(unittest.TestCase):
    def test_a_description_says_what_the_file_is_and_whether_a_manifest_is_there(self):
        self.assertIn('ibss', img4.describe(img4.wrap('ibss', b'x', manifest=MANIFEST)))
        self.assertIn('no IM4M', img4.describe(img4.wrap('ibss', b'x')))
        self.assertEqual(img4.describe(b'abc'), 'raw 3 bytes')


if __name__ == '__main__':
    unittest.main()
