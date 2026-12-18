"""The rate search: it must find a printing phone, and refuse to guess when nothing prints.

The fake port below produces what a real rig produces: clean iBoot text at one rate, and
the printable-looking garbage a wrong rate makes at the others.
"""
import unittest

import baudprobe

CLEAN = (b':: iBoot for d17ap, Copyright 2007-2020, Apple Inc.\r\n'
         b'::\tLocal boot, Board 0xf (d17ap)/Rev 0xf\r\n'
         b'::\tUSB_SERIAL_NUMBER: CPID:8110 ECID:000E7056282B60A6\r\n'
         b'battery voltage 3570 mV\r\n')
# A wrong rate: mostly printable, no marker, and the tell-tale replacement characters.
MOJIBAKE = ('\ufffd\ufffd\u2500\u2500\u2500 \u256d\u256e\ufffd\ufffd ab\u00c3\u00a9\u00c3\u00a9'
            ' \u2502\u2502\ufffd zz\u00c2\u00b5\u00c2\u00b5').encode('utf-8')


class FakePort:
    def __init__(self, data):
        self.data = data
        self.closed = False

    def read(self, size=4096):
        out, self.data = self.data[:size], self.data[size:]
        return out

    def close(self):
        self.closed = True


def opener(table):
    def open_port(port, rate):
        return FakePort(table.get(rate, b''))
    return open_port


class Scoring(unittest.TestCase):
    def test_clean_iboot_text_scores_on_its_markers(self):
        result = baudprobe.score(CLEAN.decode('utf-8', 'replace'))
        self.assertIn('iboot', result['markers'])
        self.assertIn('board tag', result['markers'])
        self.assertIn('cpid', result['markers'])
        self.assertGreater(result['printable'], 0.95)
        self.assertGreater(result['score'], baudprobe.THRESHOLD)

    def test_printable_garbage_does_not_score(self):
        # This is the case printability alone would get wrong.
        result = baudprobe.score(MOJIBAKE.decode('utf-8', 'replace'))
        self.assertEqual(result['markers'], [])
        self.assertGreater(result['garbage'], 0)
        self.assertLess(result['score'], baudprobe.THRESHOLD)

    def test_an_empty_read_scores_zero(self):
        self.assertEqual(baudprobe.score('')['score'], 0.0)


class OnePass(unittest.TestCase):
    def test_it_finds_the_rate_the_phone_is_printing_at(self):
        table = {rate: MOJIBAKE for rate in baudprobe_rates()}
        table[19200] = CLEAN
        result = baudprobe.probe(opener(table), 'COM5', baudprobe_rates(), read_seconds=0.05)
        self.assertTrue(result['found'])
        self.assertEqual(result['best'], 19200)
        self.assertEqual(len(result['scores']), len(baudprobe_rates()))

    def test_when_nothing_prints_it_says_so_and_names_no_rate(self):
        table = {rate: MOJIBAKE for rate in baudprobe_rates()}
        result = baudprobe.probe(opener(table), 'COM5', baudprobe_rates(), read_seconds=0.05)
        self.assertFalse(result['found'])
        self.assertIsNone(result['best'])
        self.assertLess(result['best_score'], baudprobe.THRESHOLD)

    def test_every_rate_is_closed_even_when_it_raises(self):
        ports = []

        def open_port(port, rate):
            if rate == 9600:
                raise OSError('busy')
            item = FakePort(CLEAN if rate == 115200 else b'')
            ports.append(item)
            return item

        result = baudprobe.probe(open_port, 'COM5', baudprobe_rates(), read_seconds=0.02)
        self.assertEqual(result['best'], 115200)
        self.assertTrue(all(item.closed for item in ports))
        failed = [row for row in result['scores'] if row['rate'] == 9600][0]
        self.assertIn('busy', failed['error'])

    def test_the_rate_it_reports_is_the_one_it_opened(self):
        table = {rate: b'' for rate in baudprobe_rates()}
        table[460800] = CLEAN
        opened = []

        def open_port(port, rate):
            opened.append(rate)
            return FakePort(table.get(rate, b''))

        result = baudprobe.probe(open_port, 'COM5', baudprobe_rates(), read_seconds=0.02)
        self.assertEqual(result['best'], 460800)
        self.assertEqual(sorted(opened), sorted(baudprobe_rates()))


def baudprobe_rates():
    return (9600, 19200, 38400, 57600, 115200, 230400, 460800, 921600)


if __name__ == '__main__':
    unittest.main()
