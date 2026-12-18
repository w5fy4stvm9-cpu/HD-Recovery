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

    def test_a_bridge_is_named_by_its_vendor(self):
        info = serialport.describe('0403', '6001')
        self.assertTrue(info['bridge'])
        self.assertEqual(info['vendor'], 'FTDI')

    def test_every_vendor_we_name_is_a_bridge_and_nothing_else_is(self):
        for vid in serialport.VENDORS:
            if vid == serialport.APPLE_VID:
                continue
            self.assertTrue(serialport.describe(vid, '0001')['bridge'], vid)
        self.assertFalse(serialport.describe('ffff', '0001')['bridge'])

    def test_an_apple_device_on_a_com_port_is_not_a_bridge(self):
        # A phone never presents itself as a COM port, so this must never read as a cable.
        info = serialport.describe(serialport.APPLE_VID, '12a8')
        self.assertFalse(info['bridge'])
        self.assertEqual(info['label'], 'Apple')

    def test_an_unknown_port_says_it_is_not_a_bridge(self):
        info = serialport.port_info('COM99', table={})
        self.assertFalse(info['bridge'])
        self.assertEqual(info['label'], '')

    def test_a_known_port_is_answered_from_the_table(self):
        table = {'COM7': serialport.describe('0403', '6001')}
        self.assertTrue(serialport.port_info('COM7', table=table)['bridge'])
        self.assertFalse(serialport.port_info('COM8', table=table)['bridge'])

    def test_no_adapter_list_on_a_machine_without_them(self):
        self.assertEqual(serialport.adapters(), {})

    def test_a_com_name_that_does_not_exist_reads_as_missing(self):
        # Windows returns 6 for this, not 2, and the technician's sentence must be the
        # one about the port not being there.
        self.assertEqual(serialport.describe_error(serialport.ERROR_INVALID_HANDLE), 'port_missing')
        self.assertEqual(serialport.describe_error(serialport.ERROR_FILE_NOT_FOUND), 'port_missing')
        self.assertEqual(serialport.describe_error(serialport.ERROR_ACCESS_DENIED), 'port_busy')
        self.assertEqual(serialport.describe_error(1234), 'port_failed')
