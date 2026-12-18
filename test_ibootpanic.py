"""Two panic formats, told apart by what the log prints, and identifiers shown as printed.

The logs below are the bench logs the technician supplied, reduced to the lines
that matter. Each test names the rule it protects.
"""
import unittest

import i18n


def setUpModule():
    """These tests read the sentences the module hands the page, so the language is fixed.

    The strings are catalogue keys read at the moment they are produced, which means a
    language another test left behind would change the words under them.
    """
    i18n.set_language('en')


def tearDownModule():
    i18n.set_language('ru')

import ibootpanic

# Bench log 1: iPhone 13, A15. Head, four fields, one address.
IBOOT_13 = """iBoot Panic :: 34b4db11417aa37:411
Board: d17ap:0xf
Chip: 8110:0x11
Build: RELEASE:mBoot-20457.42.5
UUID: 4C4A5036-1CC5-3986-B310-81F0DA8B1D7E
34b4db11417aa37:411
0xffffff8012345678
"""

# Bench log 2: iPhone XS, A12. Two addresses.
IBOOT_XS = """iBoot Panic :: 3f12d84a8f73dca:1282
Board: d321ap:0xf
Chip: 8020:0x11
Build: RELEASE:mBoot-18000.162.10
0xffffff800f5d875f
0xffffff800f5d8760
"""

# The banner a Purple Mode tool printed, with the fields he sent.
BANNER = """:: iBoot for n104ap, Copyright 2007-2026, Apple Inc.
::	Local boot, Board 0x4 (n104ap)/Rev 0xf
::	BUILD_TAG: iBoot-11881.140.96.700.1
::	BUILD_STYLE: RELEASE
::	UUID: 1234ABCD-0000-1111-2222-333344445555
::	USB_SERIAL_NUMBER: CPID:8030 CPRV:11 CPFM:03 SCEP:01 BDID:04 ECID:000E7056282B60A6 IBFL:1D SRNM:[FFMW341JGRYG]
"""

IOS = """panic(cpu 2 caller 0xffffff800f5d875f): assertion failed: foo
Debugger message: panic
OS version: 20A362
"""


class Shape(unittest.TestCase):
    def test_an_iboot_panic_is_read_as_iboot(self):
        result = ibootpanic.read(IBOOT_13)
        self.assertEqual(result['format'], 'iboot')
        self.assertIn('before iOS started', result['note'])
        self.assertIsNone(result['ios'])

    def test_an_ios_panic_is_still_read_by_the_ios_reader(self):
        result = ibootpanic.read(IOS)
        self.assertEqual(result['format'], 'ios')
        self.assertIsNotNone(result['ios'])
        self.assertEqual(str(result['ios']['cpu']), '2')

    def test_a_log_of_neither_shape_says_so_and_reads_nothing(self):
        result = ibootpanic.read('some unrelated console noise\nsecond line\n')
        self.assertEqual(result['format'], 'neither')
        self.assertIsNone(result['iboot'])
        self.assertIsNone(result['ios'])
        self.assertIn('neither an iBoot panic nor an iOS panic', result['note'])


class IdentifiersAsPrinted(unittest.TestCase):
    def test_the_board_chip_build_and_uuid_are_kept_verbatim(self):
        block = ibootpanic.read(IBOOT_13)['iboot']
        self.assertEqual(block['identifiers']['Board'], 'd17ap')
        self.assertEqual(block['identifiers']['Chip'], '8110')
        self.assertEqual(block['identifiers']['Build'], 'mBoot-20457.42.5')
        self.assertEqual(block['identifiers']['Build style'], 'RELEASE')
        self.assertEqual(block['identifiers']['UUID'], '4C4A5036-1CC5-3986-B310-81F0DA8B1D7E')

    def test_the_product_comes_from_the_table_not_from_the_log(self):
        block = ibootpanic.read(IBOOT_13)['iboot']
        self.assertEqual([p['product_type'] for p in block['products']], ['iPhone14,5'])
        self.assertEqual(block['products'][0]['marketing'], 'iPhone 13')
        self.assertEqual(block['chip_name'], 'A15')

    def test_a_board_the_table_knows_but_with_several_products_lists_them_all(self):
        block = ibootpanic.read(IBOOT_XS)['iboot']
        self.assertEqual(sorted(p['product_type'] for p in block['products']),
                         ['iPhone11,2', 'iPhone11,4', 'iPhone11,6'])

    def test_board_and_chip_that_agree_produce_no_conflict_line(self):
        for log in (IBOOT_13, IBOOT_XS):
            self.assertEqual(ibootpanic.read(log)['iboot']['conflicts'], [])

    def test_a_board_and_chip_that_disagree_name_both_fields(self):
        log = 'iBoot Panic :: abc123:12\nBoard: d17ap:0xf\nChip: 8030:0x11\n'
        block = ibootpanic.read(log)['iboot']
        self.assertEqual(len(block['conflicts']), 1)
        self.assertEqual(block['conflicts'][0]['fields'], ['Board', 'Chip'])
        self.assertIn('d17ap', block['conflicts'][0]['line'])
        self.assertIn('8030', block['conflicts'][0]['line'])

    def test_an_unknown_board_says_it_is_unknown_rather_than_guessing_a_model(self):
        log = 'iBoot Panic :: abc123:12\nBoard: zz99ap:0xf\nChip: 9999:0x11\n'
        block = ibootpanic.read(log)['iboot']
        self.assertEqual(block['products'], [])
        fields = [c['fields'] for c in block['conflicts']]
        self.assertIn(['Board'], fields)

    def test_the_banner_serial_line_is_lifted_field_by_field(self):
        values = ibootpanic.identifiers(BANNER)
        self.assertEqual(values['Board'], 'n104ap')
        self.assertEqual(values['Chip'], '8030')
        self.assertEqual(values['CPID'], '8030')
        self.assertEqual(values['ECID'], '000E7056282B60A6')
        self.assertEqual(values['SRNM'], 'FFMW341JGRYG')
        self.assertEqual(values['Build tag'], 'iBoot-11881.140.96.700.1')


class NoFaultIsNamed(unittest.TestCase):
    def test_an_iboot_block_names_no_cause_anywhere_in_the_reading(self):
        block = ibootpanic.read(IBOOT_13)['iboot']
        for key in ('cause', 'fault', 'meaning', 'reason'):
            self.assertNotIn(key, block)

    def test_the_code_is_decimal_and_its_hex_is_derived_for_display(self):
        block = ibootpanic.read(IBOOT_13)['iboot']
        self.assertEqual(block['code_dec'], 411)
        self.assertEqual(block['code_hex'], '0x19B')
        self.assertEqual(block['signature'], '34b4db11417aa37')


class StacktraceVerbatim(unittest.TestCase):
    def test_addresses_are_kept_exactly_as_printed(self):
        block = ibootpanic.read(IBOOT_XS)['iboot']
        texts = [row['text'] for row in block['stacktrace']]
        self.assertEqual(texts, ['0xffffff800f5d875f', '0xffffff800f5d8760'])

    def test_the_head_signature_is_not_counted_as_a_frame(self):
        block = ibootpanic.read(IBOOT_13)['iboot']
        texts = [row['text'] for row in block['stacktrace']]
        self.assertIn('34b4db11417aa37:411', texts)
        self.assertNotIn('iBoot Panic :: 34b4db11417aa37:411', texts)

    def test_a_source_frame_is_kept_with_its_file_and_line(self):
        log = 'iBoot Panic :: abc:12\n<drivers/als_eprom/als_gen_eeprom/als_gen_eeprom.c:168>\n'
        rows = ibootpanic.read(log)['iboot']['stacktrace']
        self.assertEqual(rows, [{'kind': 'source',
                                 'text': 'drivers/als_eprom/als_gen_eeprom/als_gen_eeprom.c:168'}])


if __name__ == '__main__':
    unittest.main()


class ThroughTheApp(unittest.TestCase):
    """The panel reads all three formats through one path, the same one a file takes."""

    def setUp(self):
        import app
        self.app = app
        self.studio = app.Studio()

    def _reader(self, text):
        self.studio.panic_paste(text)
        return self.studio.state()['panic_reader']

    def test_an_iboot_block_is_read_as_iboot_with_its_fields(self):
        reader = self._reader(IBOOT_13)
        self.assertEqual(reader['format'], 'iboot')
        self.assertEqual(reader['iboot']['identifiers']['Board'], 'd17ap')
        self.assertEqual(reader['iboot']['identifiers']['Chip'], '8110')
        self.assertEqual(reader['iboot']['code_dec'], 411)
        self.assertTrue(reader['blob'].startswith('iBoot Panic :: 34b4db11417aa37:411'))

    def test_an_ios_panic_is_still_read_as_ios_with_its_own_fields(self):
        reader = self._reader(IOS)
        self.assertEqual(reader['format'], 'ios')
        self.assertEqual(str(reader['cpu']), '2')
        self.assertTrue(reader['fields']['os_version'])

    def test_a_log_of_neither_shape_is_kept_as_text_and_read_as_nothing(self):
        reader = self._reader('plain console noise\n')
        self.assertEqual(reader['format'], 'neither')
        self.assertIsNone(reader['iboot'])
        self.assertIn('plain console noise', reader['blob'])
        self.assertFalse(reader['codes'])

    def test_the_saved_text_is_the_text_that_was_pasted(self):
        reader = self._reader(IBOOT_XS)
        self.assertEqual(reader['blob'].strip().splitlines()[-1], '0xffffff800f5d8760')
