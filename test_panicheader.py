import struct, unittest
import panicheader as ph

LOG = b'panic(cpu 0 caller 0xfffffff0): userspace watchdog timeout: no successful checkins from thermalmonitord\n'
STACK = b'\x1f\x8b\x08\x00stackshot-bytes'
OTHER = b'Debugger message: panic\n'
EXT = b'extended panic log\n'
INIT = b'thermalmonitord'


def build(version=6, header_len=177, parts=(('log', LOG), ('stackshot', STACK), ('other', OTHER),
                                            ('extended', EXT), ('initiator', INIT)),
          os_version='iPhone OS 17.0 (21A329)', macos='', uuid='1B2C3D4E-0000-1111-2222-333344445555',
          flags=0):
    """A blob laid out the way XNU lays one out: header first, then the parts it points at."""
    body = b''
    offsets = {}
    for name, payload in parts:
        offsets[name] = (header_len + len(body), len(payload))
        body += payload
    header = bytearray(header_len)
    struct.pack_into('<IIIQ', header, 0, ph.MAGIC, 0xDEADBEEF, version, flags)
    for name, (off_field, len_field) in ph.PART_FIELDS.items():
        if name in offsets:
            struct.pack_into('<II', header, off_field, offsets[name][0], offsets[name][1])
    if header_len >= 116:
        header[ph.F_OSVERSION:ph.F_OSVERSION + 32] = os_version.encode()[:32].ljust(32, b'\x00')
        header[ph.F_MACOSVERSION:ph.F_MACOSVERSION + 32] = macos.encode()[:32].ljust(32, b'\x00')
    if header_len >= 161:
        header[ph.F_BOOTSESSION:ph.F_BOOTSESSION + 37] = uuid.encode()[:37].ljust(37, b'\x00')
        struct.pack_into('<Q', header, ph.F_ROOTS, 0)
    return bytes(header) + body


class TestHeader(unittest.TestCase):
    def test_a_version_six_header_gives_every_part_by_offset(self):
        header = ph.read(build())
        self.assertEqual(header['version'], 6)
        self.assertEqual(header['header_len'], 177)
        self.assertEqual(header['os_version'], 'iPhone OS 17.0 (21A329)')
        self.assertEqual(header['bootsession_uuid'], '1B2C3D4E-0000-1111-2222-333344445555')
        self.assertEqual(header['data']['log'], LOG)
        self.assertEqual(header['data']['stackshot'], STACK)
        self.assertEqual(header['data']['initiator'], INIT)
        self.assertEqual(sorted(header['parts']), ['extended', 'initiator', 'log', 'other', 'stackshot'])
        self.assertEqual(header['parts']['log'], {'offset': 177, 'length': len(LOG)})

    def test_the_parts_are_sliced_by_the_offsets_not_scanned_for(self):
        # A part that looks like text but sits outside its own offset range is not that part.
        blob = build(parts=(('log', LOG), ('other', OTHER)))
        header = ph.read(blob)
        self.assertEqual(header['data']['log'], LOG)
        self.assertNotIn(OTHER, header['data']['log'])
        self.assertEqual(header['data']['other'], OTHER)

    def test_a_version_nobody_declares_is_refused_by_number(self):
        blob = bytearray(build())
        struct.pack_into('<I', blob, ph.F_VERSION, 7)
        with self.assertRaises(ph.HeaderError) as error:
            ph.read(bytes(blob))
        self.assertEqual((error.exception.code, error.exception.fields['version']), ('unknown_version', 7))

    def test_version_three_is_refused_because_no_apple_header_declares_it(self):
        blob = bytearray(build())
        struct.pack_into('<I', blob, ph.F_VERSION, 3)
        with self.assertRaises(ph.HeaderError) as error:
            ph.read(bytes(blob))
        self.assertEqual((error.exception.code, error.exception.fields['version']), ('unknown_version', 3))

    def test_a_truncated_blob_is_refused_with_both_numbers(self):
        blob = build()[:100]
        with self.assertRaises(ph.HeaderError) as error:
            ph.read(blob)
        self.assertEqual(error.exception.code, 'short_for_version')
        self.assertEqual((error.exception.fields['need'], error.exception.fields['size']), (177, 100))

    def test_an_offset_past_the_end_is_refused_rather_than_read(self):
        blob = bytearray(build())
        struct.pack_into('<I', blob, ph.F_OTHER[1], 10 ** 6)
        with self.assertRaises(ph.HeaderError) as error:
            ph.read(bytes(blob))
        self.assertEqual((error.exception.code, error.exception.fields['part']), ('part_past_end', 'other'))

    def test_a_file_with_no_magic_is_not_a_header(self):
        self.assertIsNone(ph.read(b'panic(cpu 0 caller 0xfffffff0): something went wrong\n'))
        self.assertIsNone(ph.read(b''))
        self.assertIsNone(ph.read(b'FUN'))

    def test_version_one_has_no_version_strings(self):
        header = ph.read(build(version=1, header_len=44, parts=(('log', LOG),), uuid=''))
        self.assertEqual(header['version'], 1)
        self.assertEqual(header['header_len'], 44)
        self.assertEqual(header['os_version'], '')
        self.assertEqual(header['bootsession_uuid'], '')
        self.assertEqual(header['data']['log'], LOG)

    def test_version_two_is_read_at_both_sizes_it_was_written_in(self):
        short = ph.read(build(version=2, header_len=52, parts=(('log', LOG),)))
        self.assertEqual(short['header_len'], 52)
        self.assertEqual(short['os_version'], '')
        long = ph.read(build(version=2, header_len=116, parts=(('log', LOG),)))
        self.assertEqual(long['header_len'], 116)
        self.assertEqual(long['os_version'], 'iPhone OS 17.0 (21A329)')

    def test_a_log_offset_inside_the_header_is_refused(self):
        blob = bytearray(build())
        struct.pack_into('<I', blob, ph.F_LOG[0], 100)
        with self.assertRaises(ph.HeaderError) as error:
            ph.read(bytes(blob))
        self.assertEqual(error.exception.code, 'log_inside_header')

    def test_the_summary_carries_no_raw_bytes(self):
        header = ph.read(build())
        clean = ph.summary(header)
        self.assertNotIn('data', clean)
        self.assertEqual(clean['parts']['log']['length'], len(LOG))


if __name__ == '__main__':
    unittest.main(verbosity=2)
