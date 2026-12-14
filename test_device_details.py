"""What the card reads from a phone in Normal mode, and what it refuses to invent."""
import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import core as c
import extensions as x
import i18n
import app as A

FIELDS = {'DeviceName': 'Hamedo iPhone', 'ProductType': 'iPhone13,2', 'ProductVersion': '17.5.1',
          'BuildVersion': '21F90', 'SerialNumber': 'F17ABCDEFGHI'}


class Details(unittest.TestCase):
    def setUp(self):
        i18n.set_language('ru')
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.calls = []

    def run_with(self, answers, domains=None):
        def fake_run(root, name, args=(), timeout=30):
            self.calls.append((name, tuple(args)))
            if name == 'idevice_id':
                return 'a' * 40
            if '-k' in args:
                key = args[-1]
                if key in answers:
                    value = answers[key]
                    if isinstance(value, Exception):
                        raise value
                    return value
            return ''
        with patch.object(x, 'run', fake_run):
            return x.device_details('/engine')

    def test_it_reads_the_phones_own_fields(self):
        out = self.run_with(FIELDS)
        self.assertEqual(out['fields']['name'], 'Hamedo iPhone')
        self.assertEqual(out['fields']['product'], 'iPhone13,2')
        self.assertEqual(out['fields']['version'], '17.5.1')
        self.assertEqual(out['udid'], 'a' * 40)
        self.assertFalse(out['untrusted'])

    def test_a_field_the_phone_does_not_report_stays_empty(self):
        out = self.run_with({})
        self.assertEqual(out['fields']['serial'], '')
        self.assertEqual(out['fields']['cycles'], '')

    def test_an_untrusted_phone_is_its_own_sentence(self):
        answers = dict(FIELDS)
        answers['DeviceName'] = ValueError('Could not connect to lockdownd, error code -3: the device has not trusted this computer')
        with self.assertRaises(ValueError) as caught:
            self.run_with(answers)
        self.assertIn('доверяет', str(caught.exception))


class TheWatcher(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        c.DATA = Path(self.tmp.name)
        self.studio = A.Studio()

    def test_it_reads_once_per_phone_and_mode(self):
        calls = []
        with patch.object(x, 'device_details', lambda root: calls.append(root) or {'fields': {'name': 'x'}, 'udid': 'u'}):
            self.studio._read_details('/engine', 'booted')
            self.studio._read_details('/engine', 'booted')
            self.studio._read_details('/engine', 'booted')
        self.assertEqual(len(calls), 1)

    def test_it_never_reads_while_a_job_owns_the_device(self):
        calls = []
        self.studio._busy = True
        with patch.object(x, 'device_details', lambda root: calls.append(root) or {'fields': {}, 'udid': 'u'}):
            self.studio._read_details('/engine', 'booted')
        self.assertEqual(calls, [])

    def test_leaving_normal_mode_clears_the_rows(self):
        self.studio._details_for = ('/engine', 'booted')
        self.studio._device_details = {'state': 'ok', 'fields': {'name': 'x'}}
        self.studio._read_details('/engine', 'recovery')
        self.assertIsNone(self.studio._device_details)
