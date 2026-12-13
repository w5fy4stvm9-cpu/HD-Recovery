"""The serial source, tested where it can be: the parts that are not a Windows call."""
import unittest
import serialport


class TestWhatThePageAsks(unittest.TestCase):
    def test_baud_default_and_common_rates(self):
        self.assertEqual(serialport.BAUD_DEFAULT, 115200)
        self.assertIn(115200, serialport.BAUD_RATES)

    def test_a_baud_field_only_accepts_a_real_rate(self):
        self.assertEqual(serialport.parse_baud('115200'), 115200)
        self.assertEqual(serialport.parse_baud(' 9600 '), 9600)
        for bad in ('', 'abc', '5', '-1', '115200.5', '99999999'):
            self.assertEqual(serialport.parse_baud(bad), 0, bad)

    def test_ports_sort_by_their_number(self):
        names = ['COM10', 'COM9', 'COM2']
        self.assertEqual(sorted(names, key=serialport.port_number), ['COM2', 'COM9', 'COM10'])

    def test_a_held_port_and_a_missing_port_read_differently(self):
        self.assertEqual(serialport.describe_error(5), 'port_busy')     # ERROR_ACCESS_DENIED
        self.assertEqual(serialport.describe_error(2), 'port_missing')  # ERROR_FILE_NOT_FOUND
        self.assertEqual(serialport.describe_error(31), 'port_failed')

    def test_the_port_cannot_write(self):
        """Read only on the wire is a property of the class, not a promise in a comment."""
        for name in ('write', 'writelines', 'send'):
            self.assertFalse(hasattr(serialport.Port, name), name)

    def test_no_ports_on_a_machine_without_them(self):
        self.assertEqual(serialport.ports(), [])
