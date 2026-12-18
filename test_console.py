"""The console engine against the cases the technician named.

Each test is a rule he stated: a block can arrive in pieces, a repeated signature
is counted and grouped, a signature with no block is still shown, the summary is
lifted and never invented, and the port does not claim a phone.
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

import console

BLOCK = """iBoot Panic :: 34b4db11417aa37:411
Board: d17ap:0xf
Chip: 8110:0x11
Build: RELEASE:mBoot-20457.42.5
UUID: 4C4A5036-1CC5-3986-B310-81F0DA8B1D7E
34b4db11417aa37:411
0xffffff8012345678
"""

BANNER = """:: iBoot for d321ap, Copyright 2007-2020, Apple Inc.
::\tLocal boot, Board 0xe (d321ap)/Rev 0xf
::\tBUILD_TAG: iBoot-6723.0.40
::\tBUILD_STYLE: RELEASE
::\tUSB_SERIAL_NUMBER: CPID:8020 CPRV:11 BDID:0C ECID:000E7056282B60A6 SRNM:[FFMW341JGRYG]
battery voltage 3570 mV
delta_target=130 no_battery_power=0
power supply type usb host
Starting low-battery precharge
Boot Failure Count: 2\tPanic Fail Count: 1
"""


class BlockAcrossReads(unittest.TestCase):
    def test_a_block_split_through_the_middle_of_a_line_is_still_one_block(self):
        stream = console.Console()
        got = []
        text = BLOCK
        for piece in (text[:7], text[7:33], text[33:64], text[64:]):
            got.extend(stream.feed(piece))
        got.extend(stream.flush())
        blocks = [row for row in got if row['kind'] == 'block']
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0]['code_dec'], 411)
        self.assertEqual(blocks[0]['fields']['Board'], 'd17ap:0xf')
        self.assertEqual([s['text'] for s in blocks[0]['stack']],
                         ['34b4db11417aa37:411', '0xffffff8012345678'])

    def test_a_block_that_arrives_one_character_at_a_time_loses_nothing(self):
        stream = console.Console()
        got = []
        for ch in BLOCK:
            got.extend(stream.feed(ch))
        got.extend(stream.flush())
        blocks = [row for row in got if row['kind'] == 'block']
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0]['head'], 'iBoot Panic :: 34b4db11417aa37:411')
        self.assertEqual(len(blocks[0]['lines']), 7)

    def test_the_first_half_is_kept_while_the_second_half_is_still_late(self):
        stream = console.Console()
        first = stream.feed(BLOCK.splitlines()[0] + '\nBoard: d17ap:0xf\n')
        self.assertEqual(first, [])  # the block is open, not dropped and not closed
        rest = stream.feed('Chip: 8110:0x11\n')
        self.assertEqual(rest, [])
        done = stream.flush()
        self.assertEqual(len(done), 1)
        self.assertEqual(done[0]['fields'], {'Board': 'd17ap:0xf', 'Chip': '8110:0x11'})


class SignaturesAreGroupedAndCounted(unittest.TestCase):
    def test_the_same_signature_before_a_block_is_shown_once_with_its_count(self):
        stream = console.Console()
        got = stream.feed('34b4db11417aa37:411\n' * 3 + BLOCK.splitlines()[0] + '\nBoard: d17ap:0xf\n')
        got.extend(stream.flush())
        blocks = [row for row in got if row['kind'] == 'block']
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0]['before'], [{'signature': '34b4db11417aa37:411', 'count': 3}])

    def test_a_signature_with_no_block_is_still_shown_and_says_it_has_none(self):
        stream = console.Console()
        got = stream.feed('34b4db11417aa37:411\n')
        got.extend(stream.flush())
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]['kind'], 'signature_only')
        self.assertEqual(got[0]['count'], 1)
        self.assertIsNone(got[0]['block'])

    def test_two_different_signatures_are_two_groups(self):
        stream = console.Console()
        got = stream.feed('34b4db11417aa37:411\n' * 2 + '3f12d84a8f73dca:1282\n')
        got.extend(stream.flush())
        self.assertEqual([(r['signature'], r['count']) for r in got],
                         [('34b4db11417aa37:411', 2), ('3f12d84a8f73dca:1282', 1)])


class SummaryIsLiftedNotInvented(unittest.TestCase):
    def setUp(self):
        stream = console.Console()
        stream.feed(BANNER)
        stream.flush()
        self.s = stream.summary()

    def test_every_field_the_banner_printed_is_lifted(self):
        self.assertEqual(self.s['board'], 'd321ap')
        self.assertEqual(self.s['board_rev'], '0xf')
        self.assertEqual(self.s['soc'], '8020')
        self.assertEqual(self.s['build_tag'], 'iBoot-6723.0.40')
        self.assertEqual(self.s['ecid'], '000E7056282B60A6')
        self.assertEqual(self.s['serial'], 'FFMW341JGRYG')
        self.assertEqual(self.s['battery_mv'], 3570)
        self.assertEqual(self.s['power_source'], 'usb host')
        self.assertEqual(self.s['boot_failures'], 2)
        self.assertEqual(self.s['panic_failures'], 1)
        self.assertTrue(self.s['precharge'])

    def test_a_field_the_log_did_not_print_is_listed_as_not_printed(self):
        stream = console.Console()
        stream.feed('battery voltage 3570 mV\n')
        stream.flush()
        s = stream.summary()
        self.assertEqual(s['battery_mv'], 3570)
        self.assertIn('board', s['known']['fields_not_printed'])
        self.assertNotIn('battery_mv', s['known']['fields_not_printed'])

    def test_the_console_never_claims_a_phone_was_detected(self):
        self.assertIn('not something the port says', self.s['known']['port'])
        self.assertNotIn('attached', self.s)
        self.assertNotIn('detected', self.s)

    def test_no_fault_is_named_from_a_banner_or_a_battery_line(self):
        for key in ('cause', 'fault', 'verdict', 'diagnosis'):
            self.assertNotIn(key, self.s)


class RawStreamIsUntouched(unittest.TestCase):
    def test_the_saved_text_is_the_stream_as_it_arrived(self):
        stream = console.Console()
        stream.feed(BLOCK)
        stream.flush()
        self.assertEqual(stream.raw().splitlines(), BLOCK.splitlines())

    def test_grouping_does_not_rewrite_the_saved_text(self):
        stream = console.Console()
        text = '34b4db11417aa37:411\n' * 3 + 'plain line\n'
        stream.feed(text)
        stream.flush()
        self.assertEqual(stream.raw().splitlines(), text.splitlines())


if __name__ == '__main__':
    unittest.main()
