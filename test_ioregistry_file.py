"""The IORegistry file: readable text, every entry the page reads, named so two dumps never collide."""
import plistlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import core as c
import extensions as x

ENTRY = {'CycleCount': 132, 'BatteryData': {'DesignCapacity': 3254, 'FullChargeCapacity': 2960},
         'Serial': 'F8Y0095128LM6YMA6', 'Charging': False, 'InstantAmperage': -12,
         'BasebandSerialNumber': b'\xee\x16\xf6\xc9'}
WHOLE = {'Root': {'IOObjectClass': 'IORegistryEntry',
                  'IODeviceTree': {'AppleSPU@1000001f': {'prox': 'AppleSPUHIDInterface'}}},
         'IOPlatformExpertDevice': {'model': 'D53gAP', 'serial-number': 'DNPDD2620F00'}}


def answer(data):
    return plistlib.dumps(data).decode('utf-8')


class TheFile(unittest.TestCase):
    def write(self, whole=WHOLE, entry=ENTRY, serial='DNPDD2620F00', extra=('AppleH13CamIn',),
              fail=()):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

        def run(root, name, args=(), timeout=30):
            if 'ioreg' in list(args):
                if 'ioreg' in fail:
                    raise ValueError('idevicediagnostics: no answer in 300 s')
                return answer(whole) if whole is not None else ''
            if 'ioregentry' in list(args) and 'ioregentry' in fail:
                raise ValueError('idevicediagnostics: no answer in 120 s')
            return answer(entry) if entry is not None else ''

        with patch.object(c, 'DATA', Path(self.tmp.name)), \
             patch.object(x, 'normal_id', return_value='a' * 40), \
             patch.object(x, 'run', side_effect=run):
            return x.ioregistry_file('/engine', serial, extra)

    def read(self, info):
        return Path(info['path']).read_text(encoding='utf-8')

    def test_it_is_text_with_one_key_per_line_not_json(self):
        text = self.read(self.write())
        self.assertNotIn('{', text.split('\n', 6)[-1])
        self.assertIn('CycleCount = 132', text)

    def test_a_nested_value_keeps_the_depth_it_had(self):
        text = self.read(self.write())
        self.assertIn('\n  DesignCapacity = 3254', text)
        self.assertIn('\n      prox = AppleSPUHIDInterface', text)

    def test_every_entry_the_page_reads_is_in_the_file_by_name(self):
        info = self.write()
        text = self.read(info)
        for node in ('AppleSmartBattery', 'ASPStorage', 'AppleBCMWLANCore', 'AppleSPU',
                     'ApplePearlSEPDriver', 'AppleH13CamIn'):
            self.assertIn('=== entry: %s' % node, text)
        self.assertIn('=== ioreg (the whole registry) ===', text)

    def test_the_camera_node_the_page_read_is_the_one_that_is_written(self):
        text = self.read(self.write(extra=('AppleH13CamIn',)))
        self.assertIn('=== entry: AppleH13CamIn', text)
        self.assertNotIn('=== entry: AppleH20CamIn', text)

    def test_a_value_is_never_truncated(self):
        long_value = 'x' * 5000
        text = self.read(self.write(entry={'Big': long_value}))
        self.assertIn(long_value, text)

    def test_the_types_are_said_rather_than_flattened(self):
        text = self.read(self.write())
        self.assertIn('Charging = false', text)
        self.assertIn('InstantAmperage = -12', text)
        self.assertIn('<4 bytes>', text)

    def test_one_failing_call_is_written_in_the_file_and_the_rest_still_lands(self):
        # The whole-registry request is the one known to fail on newer iOS; a technician who
        # asked for the registry should still get the entries that answered, and the reason
        # the other part is missing should be in the file rather than only in a dialog.
        info = self.write(fail=('ioreg',))
        text = self.read(info)
        self.assertIn('(the call did not answer: idevicediagnostics: no answer in 300 s)', text)
        self.assertIn('CycleCount = 132', text)
        self.assertIn('=== entry: AppleSmartBattery', text)

    def test_a_phone_that_answers_with_nothing_leaves_no_file_and_says_why(self):
        # An empty answer is not a dump: writing a file of "no answer" lines and calling it a
        # success would tell a technician he has the registry when he has nothing.
        with self.assertRaises(ValueError):
            self.write(whole=None, entry=None)
        self.assertEqual(sorted(Path(self.tmp.name).rglob('*.txt')), [])

    def test_the_name_carries_the_serial_and_the_moment(self):
        info = self.write(serial='DNPDD2620F00')
        self.assertTrue(info['name'].startswith('ioregistry-DNPDD2620F00-'), info['name'])
        self.assertTrue(info['name'].endswith('.txt'))
        self.assertEqual(len(info['name'].split('-')[-1].split('.')[0]), 6)

    def test_a_phone_with_no_serial_read_still_gets_a_name(self):
        self.assertTrue(self.write(serial='')['name'].startswith('ioregistry-nophone-'))

    def test_two_dumps_of_one_phone_do_not_overwrite_each_other(self):
        first = self.write()
        with patch.object(x.time, 'strftime', lambda fmt: '20990101-000000'):
            second = self.write()
        self.assertNotEqual(first['path'], second['path'])
        self.assertTrue(Path(first['path']).is_file() and Path(second['path']).is_file())

    def test_the_size_it_reports_is_the_size_of_the_file(self):
        info = self.write()
        self.assertEqual(info['bytes'], Path(info['path']).stat().st_size)

    def test_a_file_that_cannot_be_written_raises_instead_of_landing_half_written(self):
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(c, 'DATA', Path(tmp)), \
             patch.object(x, 'normal_id', return_value='a' * 40), \
             patch.object(x, 'run', return_value=answer(ENTRY)), \
             patch.object(Path, 'write_text', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                x.ioregistry_file('/engine', 'SERIAL', ())
        leftovers = list(Path(tmp).rglob('*.part'))
        self.assertEqual(leftovers, [])
