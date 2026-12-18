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


ALL = '\n'.join(f'{key}: {value}' for key, value in FIELDS.items())


class Details(unittest.TestCase):
    def setUp(self):
        i18n.set_language('ru')

    def read(self, out, rc=0, udid='a' * 40):
        calls = []

        def fake(args, env=None, timeout=60):
            calls.append([str(a) for a in args])
            if '-q' in calls[-1]:
                return 0, ''
            return rc, out

        with patch.object(x, 'normal_id', return_value=udid), \
             patch.object(x, 'tool', return_value=Path('ideviceinfo.exe')), \
             patch.object(x.c, 'command', side_effect=fake):
            return x.device_details('/engine'), calls

    def test_it_reads_the_phones_own_fields(self):
        out, calls = self.read(ALL)
        self.assertEqual(out['fields']['name'], 'Hamedo iPhone')
        self.assertEqual(out['fields']['product'], 'iPhone13,2')
        self.assertEqual(out['fields']['version'], '17.5.1')
        self.assertEqual(out['udid'], 'a' * 40)
        self.assertFalse(out['untrusted'])
        # The whole record is one call, not one process per field.
        self.assertEqual(sum(1 for call in calls if '-q' not in call), 1)

    def test_storage_is_the_file_system_figure_not_the_available_estimate(self):
        """Free space is AmountDataAvailable, on the same volume as the capacity.

        TotalDataAvailable counts the space the phone would have to reclaim, so a phone with
        280 MB free read 33.4 GB free and a full phone looked half empty.
        """
        answers = {'AmountDataAvailable': '280000000', 'TotalDataAvailable': '33400000000',
                   'TotalDataCapacity': '64000000000', 'BatteryCurrentCapacity': '60'}
        calls = []

        def fake(args, env=None, timeout=60):
            calls.append([str(a) for a in args])
            if '-q' in calls[-1]:
                return 0, answers.get(calls[-1][-1], '')
            return 0, 'DeviceName: Hamedo iPhone'

        with patch.object(x, 'normal_id', return_value='a' * 40), \
             patch.object(x, 'tool', return_value=Path('ideviceinfo.exe')), \
             patch.object(x.c, 'command', side_effect=fake):
            out = x.device_details('/engine')
        self.assertEqual(out['fields']['storage_free'], '280000000')
        self.assertEqual(out['fields']['storage_total'], '64000000000')
        self.assertEqual(out['fields']['storage_reclaimable'], '33400000000')
        asked = [call[-1] for call in calls if '-q' in call]
        self.assertIn('AmountDataAvailable', asked)
        self.assertIn('TotalDataCapacity', asked)
        self.assertNotIn('TotalDiskCapacity', asked)

    def test_a_field_the_phone_does_not_report_stays_empty(self):
        out, _ = self.read('DeviceName: Hamedo iPhone')
        self.assertEqual(out['fields']['name'], 'Hamedo iPhone')
        self.assertEqual(out['fields']['serial'], '')
        self.assertEqual(out['fields']['cycles'], '')

    def test_an_untrusted_phone_is_its_own_sentence(self):
        with self.assertRaises(ValueError) as caught:
            self.read('ERROR: Could not connect to lockdownd, error code -3: the device has not trusted this computer', rc=1)
        self.assertIn('доверяет', str(caught.exception))
        self.assertEqual(getattr(caught.exception, 'code', ''), 'untrusted')

    def test_a_locked_phone_is_its_own_sentence(self):
        with self.assertRaises(ValueError) as caught:
            self.read('ERROR: Please unlock your device', rc=1)
        self.assertIn('заблокирован', str(caught.exception))
        self.assertEqual(getattr(caught.exception, 'code', ''), 'locked')

    def test_a_locked_screen_is_recognised_from_the_lockdown_code(self):
        # -17 is LOCKDOWN_E_PASSWORD_PROTECTED in libimobiledevice's lockdown.h.
        with self.assertRaises(ValueError) as caught:
            self.read('ERROR: Could not connect to lockdownd, error code -17', rc=1)
        self.assertEqual(getattr(caught.exception, 'code', ''), 'locked')

    def test_a_refused_pairing_is_recognised_from_its_code(self):
        # -18 is LOCKDOWN_E_USER_DENIED_PAIRING, -21 LOCKDOWN_E_INVALID_HOST_ID.
        for code in ('-18', '-21'):
            with self.assertRaises(ValueError) as caught:
                self.read('ERROR: Could not connect to lockdownd, error code '+code, rc=1)
            self.assertEqual(getattr(caught.exception, 'code', ''), 'untrusted')

    def test_a_bare_lockdown_error_is_not_called_a_trust_problem(self):
        # -8 is LOCKDOWN_E_MUX_ERROR: a cable, not a pairing. The words and the code are kept.
        with self.assertRaises(ValueError) as caught:
            self.read('ERROR: Could not connect to lockdownd, error code -8', rc=1)
        self.assertEqual(getattr(caught.exception, 'code', ''), 'unavailable')
        self.assertIn('-8', str(caught.exception))

    def test_any_other_refusal_keeps_the_phones_own_words(self):
        with self.assertRaises(ValueError) as caught:
            self.read('ERROR: something the phone said', rc=1)
        self.assertIn('something the phone said', str(caught.exception))
        self.assertEqual(getattr(caught.exception, 'code', ''), 'unavailable')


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

    def test_a_failed_read_is_retried_and_never_cached_as_an_answer(self):
        calls = []

        def boom(root):
            calls.append(root)
            raise x.DeviceReadError('Телефон заблокирован.', 'locked')

        with patch.object(x, 'device_details', boom):
            self.studio._read_details('/engine', 'booted')
            self.studio._read_details('/engine', 'booted')  # inside the retry delay
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.studio.state()['device_details']['state'], 'untrusted')
        # A failed read is not recorded as done: otherwise unlocking the phone changed nothing.
        self.assertIsNone(self.studio._details_for)
        with patch.object(x, 'device_details', lambda root: {'fields': {'name': 'x'}, 'udid': 'u'}):
            self.studio._details_retry_at = 0.0
            self.studio._read_details('/engine', 'booted')
        self.assertEqual(self.studio.state()['device_details']['fields']['name'], 'x')

    def test_a_fault_the_read_did_not_expect_is_named_instead_of_swallowed(self):
        # The card used to go empty when the read raised something outside the expected
        # list: the exception died in the watcher's catch and nothing said why.
        def broken(root):
            raise KeyError('fields')
        with patch.object(x, 'device_details', broken):
            self.studio._read_details('/engine', 'booted')
        details = self.studio.state()['device_details']
        self.assertEqual(details['state'], 'unavailable')
        self.assertIn('fields', details['message'])
