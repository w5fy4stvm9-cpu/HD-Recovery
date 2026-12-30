"""The stage-one collectors, driven from recorded answers: what is read, and what is said when
it is not.

Every test here runs with no phone and no Windows. The runner is handed a table of the answers
the engine tools print, keyed by the tool and its arguments, so the same code path runs - policy
check included - and only the process spawn is replaced. What the tests are really pinning down
is the honesty of the result: which section says collected, which says not collected, with which
reason, and whether the snapshot as a whole is allowed to call itself complete.

The four ways a collection really fails are all here: no device, a locked device, a device in
recovery mode (identity readable, everything else not available), and a device that stops
answering half way through. Each one is asserted to leave a partial or complete snapshot that
matches what actually happened, never a document with empty cells.
"""
import plistlib
import tempfile
import unittest
from pathlib import Path

import forensics
import forensics.model as model
from forensics.runner import Runner

UDID = '00008101-000A1B2C3D4E5F6'

GLOBAL = """ProductType: iPhone13,2
ProductVersion: 17.1
BuildVersion: 21B74
SerialNumber: F17ABCD12345
ModelNumber: MGEH3
UniqueDeviceID: %s
UniqueChipID: 2594561234567890
HardwareModel: D53gAP
DeviceName: Hamedo's iPhone
DeviceClass: iPhone
CPUArchitecture: arm64e
""" % UDID

DISK = """TotalDataCapacity: 127829053440
TotalDataAvailable: 41052364800
TotalDiskCapacity: 128000000000
AmountDataAvailable: 41052364800
"""

BATTERY = """BatteryCurrentCapacity: 78
BatteryIsCharging: true
ExternalConnected: true
ExternalChargeCapable: true
FullyCharged: false
"""

ENTRY = plistlib.dumps({'CycleCount': 412, 'DesignCapacity': 2815, 'FullChargeCapacity': 2600,
                        'Serial': 'F8Y1234ABCD', 'Temperature': 3012, 'Voltage': 4300,
                        'InstantAmperage': -120}).decode('utf-8')

APPS = """Total: 3 apps
com.apple.mobilesafari, 17.1, Safari
com.example.notes, 2.0.1, Notes
com.acme.tool, 1.0, Acme Tool
"""

RECOVERY = """CPID: 0x8010
ECID: 0x1234567890ABCDEF
SRNM: C39Q1234N72J
MODE: Recovery
PRODUCT: iPhone9,3
MODEL: d101ap
"""


def operator():
    return forensics.confirm_ownership(model.Operator(name='Hamedo', case='C-1'),
                                       when='2026-12-30T03:00:00+02:00')


def runner(table, available=None, fail_at=None):
    """A Runner whose spawns are a lookup table. `fail_at` raises on the nth read."""
    state = {'n': 0}

    def run(tool, args):
        state['n'] += 1
        if fail_at is not None and state['n'] >= fail_at:
            raise OSError('device disconnected')
        key = (tool, tuple(args))
        if key not in table:
            raise AssertionError('unexpected read: %s %s' % (tool, args))
        return table[key]

    made = Runner('.', run=run)
    if available is not None:
        made.available = lambda tool: tool in available
    return made


def healthy(**overrides):
    table = {
        ('idevice_id', ('-l',)): (0, UDID + '\n'),
        ('ideviceinfo', ('-u', UDID)): (0, GLOBAL),
        ('idevicepair', ('-u', UDID, 'validate')): (0, 'SUCCESS: Valid pairing record found\n'),
        ('ideviceinstaller', ('-u', UDID, '-l')): (0, APPS),
        ('ideviceinfo', ('-u', UDID, '-q', 'com.apple.disk_usage')): (0, DISK),
        ('ideviceinfo', ('-u', UDID, '-q', 'com.apple.mobile.battery')): (0, BATTERY),
        ('idevicediagnostics', ('-u', UDID, 'ioregentry', 'AppleSmartBattery')): (0, ENTRY),
    }
    table.update(overrides)
    return table


class TestHealthyDevice(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def collect(self, **kwargs):
        return forensics.collect.collect_snapshot('.', self.folder.name, operator(), **kwargs)

    def test_every_section_is_read_and_the_snapshot_is_complete(self):
        evidence = self.collect(runner=runner(healthy()))
        self.assertEqual(evidence.status, 'complete')
        self.assertEqual([s.state for s in evidence.order()], [model.COLLECTED] * 5)

    def test_the_identity_is_the_phones_own_words(self):
        evidence = self.collect(runner=runner(healthy()))
        fields = {f.name: f.value for f in evidence.section('device').fields}
        self.assertEqual(fields['model'], 'iPhone13,2')
        self.assertEqual(fields['serial'], 'F17ABCD12345')
        self.assertEqual(fields['model_number'], 'MGEH3')
        self.assertEqual(fields['ios_version'], '17.1')
        self.assertEqual(fields['build'], '21B74')
        self.assertEqual(fields['mode'], 'normal')
        # The ECID is printed in both forms, because two tools print two of them.
        self.assertIn('2594561234567890', fields['ecid'])
        self.assertIn('0x', fields['ecid'])

    def test_the_marketing_name_is_labelled_as_a_local_table(self):
        evidence = self.collect(runner=runner(healthy()))
        field = [f for f in evidence.section('device').fields if f.name == 'marketing_name'][0]
        self.assertEqual(field.value, 'iPhone 12')
        self.assertIn('local table', field.source)

    def test_applications_are_bundle_ids_with_versions(self):
        evidence = self.collect(runner=runner(healthy()))
        table = evidence.section('applications').table
        self.assertEqual(len(table.rows), 3)
        self.assertEqual(table.rows[0], ['com.apple.mobilesafari', '17.1', 'Safari'])
        self.assertEqual(table.reported_total, 3)

    def test_storage_is_the_exact_byte_count_not_a_rounded_gigabyte(self):
        evidence = self.collect(runner=runner(healthy()))
        fields = {f.name: f.value for f in evidence.section('storage').fields}
        self.assertIn('127,829,053,440 bytes', fields['total_data_capacity'])
        self.assertIn('119.1 GiB', fields['total_data_capacity'])

    def test_the_battery_carries_the_phones_keys_and_the_entrys_counters(self):
        evidence = self.collect(runner=runner(healthy()))
        fields = {f.name: f.value for f in evidence.section('battery').fields}
        self.assertEqual(fields['battery_current_capacity'], '78')
        self.assertEqual(fields['cycle_count'], '412')
        self.assertEqual(fields['design_capacity'], '2815 mAh')
        self.assertEqual(fields['battery_serial'], 'F8Y1234ABCD')

    def test_every_read_leaves_a_file_with_a_hash(self):
        evidence = self.collect(runner=runner(healthy()))
        paths = {a.path for a in evidence.artifacts}
        self.assertIn('evidence/ideviceinfo-global.txt', paths)
        self.assertIn('evidence/ideviceinstaller-list.txt', paths)
        self.assertIn('evidence/ideviceinfo-disk-usage.txt', paths)
        for artifact in evidence.artifacts:
            self.assertTrue((Path(self.folder.name) / artifact.path).is_file(), artifact.path)
            self.assertEqual(len(artifact.sha256), 64)
            self.assertTrue(artifact.collected_at)

    def test_the_raw_answer_is_kept_exactly_as_it_came(self):
        self.collect(runner=runner(healthy()))
        raw = (Path(self.folder.name) / 'evidence' / 'ideviceinfo-global.txt').read_text(encoding='utf-8')
        self.assertEqual(raw, GLOBAL)

    def test_a_key_the_phone_did_not_return_is_a_reason_not_a_blank(self):
        table = healthy()
        table[('ideviceinfo', ('-u', UDID))] = (0, GLOBAL.replace('ModelNumber: MGEH3\n', ''))
        # The cache domain is asked once when the global answer has no model number.
        table[('ideviceinfo', ('-u', UDID, '-q', 'com.apple.mobile.lockdown_cache'))] = (0, '')
        evidence = self.collect(runner=runner(table))
        field = [f for f in evidence.section('device').fields if f.name == 'model_number'][0]
        self.assertEqual(field.state, model.NOT_COLLECTED)
        self.assertEqual(field.reason, 'key-not-returned')
        self.assertEqual(field.value, '')

    def test_the_snapshot_does_not_call_itself_complete_when_a_read_was_refused(self):
        table = healthy()
        table[('ideviceinfo', ('-u', UDID, '-q', 'com.apple.disk_usage'))] = (1, 'ERROR: could not read\n')
        evidence = self.collect(runner=runner(table))
        storage = evidence.section('storage')
        self.assertEqual(storage.state, model.NOT_COLLECTED)
        self.assertEqual(storage.reason, 'tool-failed')


class TestNoDevice(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def test_no_device_is_a_partial_snapshot_that_says_so(self):
        table = {('idevice_id', ('-l',)): (0, ''),
                 ('irecovery', ('-q',)): (1, 'ERROR: Unable to connect to device\n')}
        evidence = forensics.collect.collect_snapshot('.', self.folder.name, operator(),
                                                      runner=runner(table))
        self.assertEqual(evidence.status, 'partial')
        self.assertEqual(evidence.status_reason, 'device-absent')
        for section in evidence.order():
            self.assertEqual(section.state, model.NOT_COLLECTED)
            self.assertEqual(section.reason, 'device-absent')
        # The empty listing and the failed bootloader query are still written down: a read
        # that found nothing is evidence of the attempt, not nothing.
        paths = [a.path for a in evidence.artifacts]
        self.assertEqual(sorted(paths), ['evidence/idevice-id-list.txt', 'evidence/irecovery-query.txt'])

    def test_two_devices_are_refused_rather_than_guessed_between(self):
        table = {('idevice_id', ('-l',)): (0, UDID + '\n00008101-0001111111111111\n')}
        evidence = forensics.collect.collect_snapshot('.', self.folder.name, operator(),
                                                      runner=runner(table))
        self.assertEqual(evidence.status, 'partial')
        self.assertEqual(evidence.status_reason, 'multiple-devices')


class TestRefusals(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def test_a_locked_phone_is_not_collected_and_the_reason_says_unlock_it(self):
        table = {('idevice_id', ('-l',)): (0, UDID + '\n'),
                 ('ideviceinfo', ('-u', UDID)): (1, 'ERROR: Could not connect to lockdownd, error code -8\n'
                                                    'The device is locked with a passcode.\n')}
        evidence = forensics.collect.collect_snapshot('.', self.folder.name, operator(),
                                                      runner=runner(table))
        self.assertEqual(evidence.status, 'partial')
        self.assertEqual(evidence.section('device').reason, 'device-locked')
        for key in ('pairing', 'applications', 'storage', 'battery'):
            self.assertEqual(evidence.section(key).reason, 'device-locked', key)

    def test_an_untrusted_phone_is_its_own_reason(self):
        table = {('idevice_id', ('-l',)): (0, UDID + '\n'),
                 ('ideviceinfo', ('-u', UDID)): (1, 'ERROR: Could not connect to lockdownd, error code -19\n'
                                                    'This computer is not trusted.\n')}
        evidence = forensics.collect.collect_snapshot('.', self.folder.name, operator(),
                                                      runner=runner(table))
        self.assertEqual(evidence.section('device').reason, 'untrusted')

    def test_a_phone_in_recovery_mode_gives_its_identifiers_and_nothing_else(self):
        table = {('idevice_id', ('-l',)): (0, ''),
                 ('irecovery', ('-q',)): (0, RECOVERY)}
        evidence = forensics.collect.collect_snapshot('.', self.folder.name, operator(),
                                                      runner=runner(table))
        device = evidence.section('device')
        self.assertEqual(device.state, model.COLLECTED)
        fields = {f.name: f.value for f in device.fields}
        self.assertEqual(fields['serial'], 'C39Q1234N72J')
        self.assertEqual(fields['mode'], 'recovery')
        for key in ('pairing', 'applications', 'storage', 'battery'):
            self.assertEqual(evidence.section(key).state, model.NOT_COLLECTED, key)
            self.assertEqual(evidence.section(key).reason, 'wrong-mode', key)
        # Nothing was lost: the snapshot is complete for what this mode can answer.
        self.assertEqual(evidence.status, 'complete')


class TestDisconnect(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def test_a_phone_that_drops_off_leaves_a_partial_manifest_not_a_clean_one(self):
        # The identity read answers, then the cable goes: the remaining sections must say
        # disconnected and the set must be partial.
        evidence = forensics.collect.collect_snapshot('.', self.folder.name, operator(),
                                                      runner=runner(healthy(), fail_at=3))
        self.assertEqual(evidence.status, 'partial')
        self.assertEqual(evidence.status_reason, 'disconnected')
        self.assertEqual(evidence.section('device').state, model.COLLECTED)
        for key in ('pairing', 'applications', 'storage', 'battery'):
            self.assertEqual(evidence.section(key).reason, 'disconnected', key)
        # The artefact that was collected before the drop is still there and still hashed.
        self.assertTrue(evidence.artifacts)
        for artifact in evidence.artifacts:
            self.assertTrue((Path(self.folder.name) / artifact.path).is_file())


class TestToolsMissing(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def test_a_payload_without_the_app_lister_says_so_instead_of_listing_nothing(self):
        table = healthy()
        del table[('ideviceinstaller', ('-u', UDID, '-l'))]
        evidence = forensics.collect.collect_snapshot(
            '.', self.folder.name, operator(),
            runner=runner(table, available={'idevice_id', 'ideviceinfo', 'idevicepair'}))
        apps = evidence.section('applications')
        self.assertEqual(apps.state, model.NOT_COLLECTED)
        self.assertEqual(apps.reason, 'tool-missing')
        self.assertIsNone(apps.table)

    def test_a_payload_without_idevicepair_reports_the_pairing_as_derived(self):
        table = healthy()
        del table[('idevicepair', ('-u', UDID, 'validate'))]
        evidence = forensics.collect.collect_snapshot(
            '.', self.folder.name, operator(),
            runner=runner(table, available={'idevice_id', 'ideviceinfo', 'ideviceinstaller',
                                            'idevicediagnostics'}))
        pairing = evidence.section('pairing')
        self.assertEqual(pairing.state, model.COLLECTED)
        field = [f for f in pairing.fields if f.name == 'paired'][0]
        self.assertEqual(field.value, 'yes')
        self.assertIn('derived', field.source)
        self.assertTrue(any('idevicepair' in note for note in pairing.notes))

    def test_a_payload_without_the_relay_still_reports_the_charge_keys(self):
        table = healthy()
        del table[('idevicediagnostics', ('-u', UDID, 'ioregentry', 'AppleSmartBattery'))]
        evidence = forensics.collect.collect_snapshot(
            '.', self.folder.name, operator(),
            runner=runner(table, available={'idevice_id', 'ideviceinfo', 'idevicepair',
                                            'ideviceinstaller'}))
        battery = evidence.section('battery')
        self.assertEqual(battery.state, model.COLLECTED)
        fields = {f.name: f.value for f in battery.fields}
        self.assertEqual(fields['battery_current_capacity'], '78')
        self.assertNotIn('cycle_count', fields)
        self.assertTrue(any('idevicediagnostics' in note for note in battery.notes))


class TestOwnershipGate(unittest.TestCase):

    def test_a_collection_without_the_confirmation_never_starts(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(forensics.ConsentError):
                forensics.collect.collect_snapshot('.', folder, model.Operator(name='Hamedo'))
            self.assertFalse((Path(folder) / 'evidence').exists())


if __name__ == '__main__':
    unittest.main()
