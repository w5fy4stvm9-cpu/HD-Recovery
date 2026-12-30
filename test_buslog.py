# -*- coding: utf-8 -*-
"""The kernel's hardware lines out of a live log, and the count of what was held back.

The sample lines below are shaped like the ones os_trace_relay prints - timestamp, device name,
process tag, level, then the message - and the driver names are the kernel's own class names.
They are written for the test, not captured from a phone: nothing here claims a capture.
"""
import unittest

import buslog

KERNEL = 'Dec 30 12:40:11.221 iPhone kernel[0] <Notice>: '
USER = 'Dec 30 12:40:11.300 iPhone SpringBoard(SpringBoard)[52] <Notice>: '


class WhatStays(unittest.TestCase):
    def test_a_kernel_line_naming_a_driver_is_kept_with_that_name(self):
        line = KERNEL + 'AppleTristar::handleInterrupt: event 0x%08x'.replace('%08x', '00000004')
        found = buslog.hardware(line)
        self.assertIsNotNone(found)
        self.assertEqual(found[0], 'AppleTristar')
        self.assertEqual(found[1], line)

    def test_the_line_is_returned_exactly_as_it_arrived(self):
        line = KERNEL + 'AppleARMPMU::setVoltage 1180 mV'
        self.assertEqual(buslog.hardware(line)[1], line)

    def test_a_line_with_a_trailing_newline_keeps_its_text_and_loses_the_newline(self):
        line = KERNEL + 'AppleUSBHostController::reset\n'
        self.assertEqual(buslog.hardware(line)[1], line.rstrip('\n'))

    def test_every_family_in_the_table_is_recognised_by_its_own_name(self):
        # One real spelling per family, so a pattern that only matches its own label is caught.
        names = ['AppleS5L8940XPMU', 'AppleARMPMU', 'AppleH6', 'AppleUSBHostController',
                 'AppleTristar', 'AppleHydra', 'AppleAce3', 'AppleANS2', 'AppleNAND',
                 'AppleDisplay', 'AppleMipi', 'AppleSPU', 'AppleSMC', 'ApplePMGR', 'AppleI2C',
                 'AppleSPI', 'AppleUART', 'AppleThermal', 'AppleT8030', 'IOPAudio', 'PMU']
        for name in names:
            found = buslog.hardware(KERNEL + name + '::something happened')
            self.assertIsNotNone(found, name)
            self.assertEqual(found[0], name)


class WhatGoes(unittest.TestCase):
    def test_a_userland_line_is_dropped_even_when_it_names_a_driver(self):
        # The name alone is not evidence the kernel wrote it: this is the userland talking about
        # the same part, and the panel is the kernel's own lines or it is the whole log again.
        self.assertIsNone(buslog.hardware(USER + 'AppleTristar is warm'))

    def test_a_kernel_line_that_names_no_driver_is_dropped(self):
        self.assertIsNone(buslog.hardware(KERNEL + 'sandbox: deny(1) file-read-data /private'))

    def test_a_blank_line_is_dropped(self):
        self.assertIsNone(buslog.hardware(''))
        self.assertIsNone(buslog.hardware('   \n'))

    def test_the_kernel_tag_is_recognised_in_both_spellings(self):
        for tag in ('kernel', 'kernel[0]', 'kernel[1]'):
            self.assertIsNotNone(buslog.hardware('Dec 30 12:00:00 iPhone ' + tag +
                                                 ' <Notice>: AppleH6::powerOn'))


class TheCount(unittest.TestCase):
    def setUp(self):
        self.filter = buslog.Filter()

    def test_both_numbers_are_kept_so_the_panel_can_print_them(self):
        self.filter.feed(KERNEL + 'AppleANS2::read 4096 bytes')
        for _ in range(3):
            self.filter.feed(USER + 'assertion created')
        snapshot = self.filter.snapshot()
        self.assertEqual((snapshot['kept'], snapshot['dropped'], snapshot['showing']), (1, 3, 1))
        self.assertEqual(snapshot['lines'][0]['driver'], 'AppleANS2')

    def test_the_pane_keeps_a_bounded_number_of_lines_and_still_counts_every_one(self):
        filter = buslog.Filter(keep=5)
        for index in range(9):
            filter.feed(KERNEL + 'AppleSPU::tick ' + str(index))
        snapshot = filter.snapshot()
        self.assertEqual(snapshot['kept'], 9)
        self.assertEqual(snapshot['showing'], 5)
        self.assertEqual(snapshot['lines'][-1]['text'].endswith('8'), True)

    def test_clear_starts_both_counts_again(self):
        self.filter.feed(USER + 'noise')
        self.filter.clear()
        self.assertEqual(self.filter.snapshot(), {'lines': [], 'kept': 0, 'dropped': 0,
                                                  'showing': 0})


if __name__ == '__main__':
    unittest.main()
