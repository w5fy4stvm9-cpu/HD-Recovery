"""The console page's state: blocks with the reference beside them, and a summary that is lifted.

The capture files here are the technician's own bench text, written to a temp file and read
through the same path the page uses.
"""
import tempfile
import unittest
from pathlib import Path

import app as A
import ibootref

CAPTURE = """:: iBoot for d17ap, Copyright 2007-2020, Apple Inc.
::\tLocal boot, Board 0xf (d17ap)/Rev 0xf
::\tBUILD_TAG: iBoot-6723.0.40
::\tBUILD_STYLE: RELEASE
::\tUSB_SERIAL_NUMBER: CPID:8110 CPRV:11 BDID:0C ECID:000E7056282B60A6 SRNM:[FFMW341JGRYG]
battery voltage 3570 mV
power supply type usb host
Boot Failure Count: 1\tPanic Fail Count: 0
34b4db11417aa37:224
34b4db11417aa37:224
iBoot Panic :: 34b4db11417aa37:224
Board: d17ap:0xf
Chip: 8110:0x11
Build: RELEASE:mBoot-20457.42.5
34b4db11417aa37:224
done
"""


class TheCaptureAsThePageSeesIt(unittest.TestCase):
    def setUp(self):
        self.studio = A.Studio()
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'capture.log'
        self.path.write_text(CAPTURE, encoding='utf-8')
        self.studio.boot_attach(str(self.path))
        self.boot = self.studio.boot_state(0)

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_block_is_read_with_the_reference_beside_it(self):
        blocks = [row for row in self.boot['blocks'] if row['kind'] in ('block', 'open')]
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0]['code_dec'], 224)
        ref = blocks[0]['reference']
        self.assertEqual(ref['status'], 'found')
        self.assertEqual(ref['layer'], 'iBoot')
        labels = [c['label'] for c in ref['candidates']]
        self.assertIn('224 NAND ERROR', labels)
        self.assertTrue(ref['conflict'])

    def test_no_cause_is_named_on_the_block_itself(self):
        block = [row for row in self.boot['blocks'] if row['kind'] in ('block', 'open')][0]
        for key in ('cause', 'fault', 'verdict', 'meaning'):
            self.assertNotIn(key, block)

    def test_the_repeated_signature_before_the_block_is_counted(self):
        block = [row for row in self.boot['blocks'] if row['kind'] in ('block', 'open')][0]
        counts = {item['signature']: item['count'] for item in block['before']}
        self.assertEqual(counts.get('34b4db11417aa37:224'), 2)

    def test_the_summary_is_lifted_and_absent_fields_are_named(self):
        lifted = self.boot['lifted']
        self.assertEqual(lifted['board'], 'd17ap')
        self.assertEqual(lifted['soc'], '8110')
        self.assertEqual(lifted['build_tag'], 'iBoot-6723.0.40')
        self.assertEqual(lifted['ecid'], '000E7056282B60A6')
        self.assertEqual(lifted['serial'], 'FFMW341JGRYG')
        self.assertEqual(lifted['battery_mv'], 3570)
        self.assertEqual(lifted['power_source'], 'usb host')
        self.assertEqual(lifted['boot_failures'], 1)
        self.assertEqual(lifted['panic_failures'], 0)
        self.assertNotIn('cause', lifted)

    def test_the_reference_says_it_is_installed(self):
        self.assertTrue(self.boot['reference']['installed'])
        self.assertEqual(self.boot['reference']['records'], 243)


class WithNoReferenceInstalled(unittest.TestCase):
    def setUp(self):
        self.studio = A.Studio()
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'capture.log'
        self.path.write_text('iBoot Panic :: abc:224\nBoard: d17ap:0xf\n', encoding='utf-8')

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_page_says_no_reference_is_installed_and_looks_nothing_up(self):
        real = ibootref.available
        ibootref.available = lambda path=None: False
        try:
            self.studio.boot_attach(str(self.path))
            boot = self.studio.boot_state(0)
        finally:
            ibootref.available = real
        self.assertFalse(boot['reference']['installed'])
        block = [row for row in boot['blocks'] if row['kind'] in ('block', 'open')][0]
        self.assertEqual(block['code_dec'], 224)
        # The lookup ran and answered "no reference installed": the page can say that
        # plainly instead of showing an empty card that looks like a missing cause.
        self.assertEqual(block['reference']['status'], 'no_reference_installed')
        self.assertEqual(block['reference']['candidates'], [])


if __name__ == '__main__':
    unittest.main()
