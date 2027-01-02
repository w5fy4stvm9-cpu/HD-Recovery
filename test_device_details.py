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

    def test_the_ecid_is_asked_for_in_the_domain_that_carries_it(self):
        """A global answer without UniqueChipID is not the end of the read.

        The card said "not available in this mode" about an identifier the phone has, because
        the only domain asked was the global one. The device domain owns the key, so it is
        asked once more before the row gives up.
        """
        calls = []

        def fake(args, env=None, timeout=60):
            call = [str(a) for a in args]
            calls.append(call)
            if '-q' in call:
                if call[call.index('-q') + 1] == 'com.apple.mobile.device':
                    return 0, '2712345678901234'
                return 0, ''
            return 0, 'DeviceName: Hamedo iPhone'

        with patch.object(x, 'normal_id', return_value='a' * 40), \
             patch.object(x, 'tool', return_value=Path('ideviceinfo.exe')), \
             patch.object(x.c, 'command', side_effect=fake):
            out = x.device_details('/engine')
        self.assertEqual(out['fields']['ecid'], '2712345678901234')
        self.assertIn('com.apple.mobile.device', [c[c.index('-q') + 1] for c in calls if '-q' in c])

    def test_an_ecid_neither_domain_reports_stays_empty(self):
        out, _ = self.read('DeviceName: Hamedo iPhone')
        self.assertEqual(out['fields']['ecid'], '')

    def test_a_refusal_is_not_read_as_a_chip_id(self):
        def fake(args, env=None, timeout=60):
            call = [str(a) for a in args]
            if '-q' in call:
                return 0, 'ERROR: Could not connect to lockdownd'
            return 0, 'DeviceName: Hamedo iPhone'

        with patch.object(x, 'normal_id', return_value='a' * 40), \
             patch.object(x, 'tool', return_value=Path('ideviceinfo.exe')), \
             patch.object(x.c, 'command', side_effect=fake):
            out = x.device_details('/engine')
        self.assertEqual(out['fields']['ecid'], '')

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


class TheFieldsThePageUsedToPointAt(unittest.TestCase):
    """The keys the details page shows and the global answer sometimes leaves out."""

    def read(self, out, answers=None, rc=0):
        answers = answers or {}

        def fake(args, env=None, timeout=60):
            call = [str(a) for a in args]
            if '-q' in call:
                domain = call[call.index('-q') + 1]
                key = call[call.index('-k') + 1] if '-k' in call else ''
                return 0, answers.get((domain, key), answers.get(domain, ''))
            return rc, out

        with patch.object(x, 'normal_id', return_value='a' * 40), \
             patch.object(x, 'tool', return_value=Path('ideviceinfo.exe')), \
             patch.object(x.c, 'command', side_effect=fake):
            return x.device_details('/engine')

    def test_a_key_the_global_answer_left_out_is_asked_for_in_the_cached_copy(self):
        out = self.read('DeviceName: Hamedo iPhone',
                        {'com.apple.mobile.lockdown_cache':
                         'PartitionType: GUID_partition_scheme\n'
                         'SIMTrayStatus: kCTSIMSupportSIMTrayInsertedWithSIM\n'
                         'ProtocolVersion: 2'})
        self.assertEqual(out['fields']['partition'], 'GUID_partition_scheme')
        self.assertEqual(out['fields']['sim_tray'], 'kCTSIMSupportSIMTrayInsertedWithSIM')
        self.assertEqual(out['fields']['protocol'], '2')

    def test_the_cached_copy_does_not_overwrite_what_the_global_answer_said(self):
        out = self.read('ProtocolVersion: 2',
                        {'com.apple.mobile.lockdown_cache': 'ProtocolVersion: 9'})
        self.assertEqual(out['fields']['protocol'], '2')

    def test_the_hardware_version_is_the_chip_id_in_hex(self):
        """The reference dialog's hardware version is the SoC's CPID, not the board name.

        Apple's BuildManifest for iPhone13,2 gives CPID 0x8101, and ideviceinfo prints the same
        number in decimal: 33025. The board keeps its own row as HardwareModel.
        """
        out = self.read('HardwareModel: D53gAP\nChipID: 33025')
        self.assertEqual(out['fields']['hardware'], 'D53gAP')
        self.assertEqual(out['fields']['hardware_version'], '8101')

    def test_a_chip_id_that_is_not_a_number_is_not_turned_into_one(self):
        out = self.read('HardwareModel: D53gAP\nChipID: unknown')
        self.assertEqual(out['fields']['hardware_version'], '')

    def test_the_locale_region_is_asked_for_in_the_settings_domain(self):
        out = self.read('RegionInfo: VC/A',
                        {('com.apple.international', 'Locale'): 'en_EG'})
        self.assertEqual(out['fields']['region'], 'VC/A')
        self.assertEqual(out['fields']['locale'], 'en_EG')

    def test_a_value_that_is_not_a_locale_is_not_taken_as_one(self):
        out = self.read('DeviceName: Hamedo iPhone',
                        {('com.apple.international', 'Locale'): 'ERROR: no such key',
                         ('com.apple.international', 'AppleLocale'): ''})
        self.assertEqual(out['fields']['locale'], '')

    def test_the_imsi_comes_out_of_the_carrier_block_when_the_global_answer_has_none(self):
        out = self.read('DeviceName: Hamedo iPhone\n'
                        'CarrierBundleInfoArray[1]:\n'
                        ' 0: \n'
                        '  CFBundleIdentifier: com.apple.Bell_ca\n'
                        '  CFBundleVersion: 73.0\n'
                        '  InternationalMobileSubscriberIdentity: 302610361615379\n')
        self.assertEqual(out['fields']['imsi'], '302610361615379')
        self.assertEqual(out['fields']['carrier_id'], 'com.apple.Bell_ca')

    def test_the_global_answer_still_wins_over_the_block(self):
        out = self.read('InternationalMobileSubscriberIdentity: 310410123456789\n'
                        'CarrierBundleInfoArray[1]:\n'
                        ' 0: \n'
                        '  CFBundleIdentifier: com.apple.Bell_ca\n'
                        '  InternationalMobileSubscriberIdentity: 302610361615379\n')
        self.assertEqual(out['fields']['imsi'], '310410123456789')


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

    def test_the_card_carries_the_battery_counters_it_reads(self):
        """The card called the cycle count "not available in this mode": it is readable."""
        import gauge
        answer = {'state': 'reported', 'source': 'entry:AppleSmartBattery',
                  'values': {'cycle_count': 709, 'design_capacity': 3254,
                             'full_charge_capacity': 3003, 'capacity_ratio': 92,
                             'max_capacity_percent': 100, 'temperature_unit': 'unstated',
                             'layout': 'nested', 'source': 'entry:AppleSmartBattery',
                             'missing': ['temperature', 'voltage', 'amperage']}}
        with patch.object(x, 'device_details', lambda root: {'fields': {'product': 'iPhone13,2'}, 'udid': 'u'}), \
             patch.object(gauge, 'read', return_value=answer):
            self.studio._read_details('/engine', 'booted')
        card = self.studio.state()['device_details']
        self.assertEqual(card['fields']['cycles'], '709')
        self.assertEqual(card['battery']['cycle_count'], 709)
        self.assertEqual(card['battery']['capacity_ratio'], 92)
        self.assertEqual(card['battery']['missing'], ['temperature', 'voltage', 'amperage'])

    def test_a_battery_read_that_fails_leaves_the_card_standing(self):
        """No engine, no device: the card still shows the phone, and the battery rows say why."""
        import gauge
        with patch.object(x, 'device_details', lambda root: {'fields': {'product': 'iPhone13,2'}, 'udid': 'u'}), \
             patch.object(gauge, 'read', side_effect=RuntimeError('no idevicediagnostics')):
            self.studio._read_details('/engine', 'booted')
        card = self.studio.state()['device_details']
        self.assertEqual(card['fields']['product'], 'iPhone13,2')
        self.assertEqual(card['fields']['cycles'], '')
        self.assertEqual(card['battery']['state'], 'empty')
        self.assertIn('idevicediagnostics', card['battery']['reason'])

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


# A real ideviceinfo answer from a phone with a SIM: the carrier array prints as `Key[N]:` with
# indented `0:` entries, and the ICCID, IMEI, MEID and MCC/MNC also appear at the top level.
DUMP = '''ActivationState: Activated
CarrierBundleInfoArray[1]: 
 0: 
  CFBundleIdentifier: com.apple.Bell
  CFBundleVersion: 73.0
  IntegratedCircuitCardIdentity: 89012604123456789012
  MCC: 602
  MNC: 01
  Slot: kOne
CertID: 3840149528
DeviceName: Hamedo iPhone
IntegratedCircuitCardIdentity: 89012604123456789012
InternationalMobileEquipmentIdentity: 353045111597868
MobileEquipmentIdentifier: 353045111597868
MobileSubscriberCountryCode: 602
MobileSubscriberNetworkCode: 01
ProductType: iPhone13,2
ProductVersion: 27.2
SIMStatus: kCTSIMSupportSIMStatusOperatorLocked
SerialNumber: F17ABCDEFGHI
'''


class Cellular(unittest.TestCase):
    """The About screen's cellular rows, read from the same single ideviceinfo answer."""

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

    def test_the_carrier_array_is_read_from_its_own_block(self):
        entries = x.carrier_bundles(DUMP)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]['CFBundleIdentifier'], 'com.apple.Bell')
        self.assertEqual(entries[0]['CFBundleVersion'], '73.0')

    def test_the_array_block_ends_at_the_next_top_level_key(self):
        entry = x.carrier_bundles(DUMP)[0]
        self.assertNotIn('CertID', entry)
        self.assertNotIn('DeviceName', entry)

    def test_an_answer_without_the_array_has_no_entries(self):
        self.assertEqual(x.carrier_bundles('DeviceName: Hamedo iPhone'), [])
        self.assertEqual(x.carrier_bundles(''), [])

    def test_an_entry_without_a_bundle_identifier_is_dropped(self):
        text = 'CarrierBundleInfoArray[1]: \n 0: \n  CFBundleVersion: 73.0\nCertID: 1\n'
        self.assertEqual(x.carrier_bundles(text), [])

    def test_the_carrier_row_reads_like_the_about_screen(self):
        self.assertEqual(x.carrier_label({'CFBundleIdentifier': 'com.apple.Bell',
                                          'CFBundleVersion': '73.0'}), 'Bell 73.0')
        self.assertEqual(x.carrier_label({'CFBundleIdentifier': 'com.apple.Bell'}), 'Bell')
        self.assertEqual(x.carrier_label({}), '')

    def test_the_cellular_rows_come_from_the_same_answer(self):
        out, calls = self.read(DUMP)
        fields = out['fields']
        self.assertEqual(fields['iccid'], '89012604123456789012')
        self.assertEqual(fields['meid'], '353045111597868')
        self.assertEqual(fields['network'], '602-01')
        self.assertEqual(fields['carrier'], 'Bell 73.0')
        self.assertEqual(fields['carrier_id'], 'com.apple.Bell')
        # Still one call for the whole record: the array rides in the same answer.
        self.assertEqual(sum(1 for call in calls if '-q' not in call), 1)

    def test_a_locked_sim_fills_the_carrier_lock_row(self):
        out, _ = self.read(DUMP)
        self.assertEqual(out['fields']['sim_status_code'], 'kCTSIMSupportSIMStatusOperatorLocked')
        self.assertEqual(out['fields']['carrier_lock'], x.t('Заблокирован: телефон не принимает эту сим-карту'))

    def test_a_ready_sim_does_not_claim_the_device_is_unlocked(self):
        # A reported iPhone SE printed Ready while its own About screen said SIM locked, so the
        # lock row stays closed and the reason is shown instead of an invented "unlocked".
        out, _ = self.read(DUMP.replace('kCTSIMSupportSIMStatusOperatorLocked', 'kCTSIMSupportSIMStatusReady'))
        self.assertNotIn('carrier_lock', out['fields'])
        self.assertEqual(out['fields']['sim_status'], x.t('Готова'))
        self.assertIn('carrier_lock', out['closed'])

    def test_an_unknown_sim_constant_is_printed_as_the_phone_printed_it(self):
        self.assertEqual(x.sim_state('kCTSIMSupportSIMStatusDetermining'),
                         ('kCTSIMSupportSIMStatusDetermining', ''))
        self.assertEqual(x.sim_state(''), ('', ''))

    def test_every_closed_row_carries_its_reason(self):
        out, _ = self.read(DUMP)
        for key in ('eid', 'seid', 'carrier_lock'):
            self.assertTrue(out['closed'][key].strip(), key)
        self.assertIn('MobileGestalt', out['closed']['eid'])
        self.assertIn('CommCenter', out['closed']['carrier_lock'])

    def test_a_phone_with_no_sim_has_no_cellular_rows(self):
        out, _ = self.read('DeviceName: Hamedo iPhone\nProductType: iPhone13,2\n')
        for key in ('iccid', 'iccid2', 'meid', 'imei2', 'network', 'carrier', 'sim_status'):
            self.assertNotIn(key, out['fields'], key)
        # The rows this program cannot read are still named, whatever the phone carries.
        self.assertIn('eid', out['closed'])

    def test_a_second_imei_is_shown_only_when_the_phone_reports_one(self):
        out, _ = self.read(DUMP + 'InternationalMobileEquipmentIdentity2: 353045111599999\n')
        self.assertEqual(out['fields']['imei2'], '353045111599999')
        plain, _ = self.read(DUMP)
        self.assertNotIn('imei2', plain['fields'])

    def test_the_optional_rows_are_named_so_a_read_is_not_called_partial(self):
        # A single-SIM phone has no second IMEI and no second ICCID; neither absence is a
        # reading the phone withheld, so neither may turn the card into a partial read.
        for key in ('iccid', 'iccid2', 'meid', 'imei2', 'network', 'carrier', 'carrier_lock'):
            self.assertIn(key, x.OPTIONAL_KEYS)


class HardwareAddresses(unittest.TestCase):
    """The addresses print in the casing the phone's About screen uses."""

    def setUp(self):
        i18n.set_language('ru')

    def read(self, out, rc=0, udid='a' * 40):
        def fake(args, env=None, timeout=60):
            return (0, '') if '-q' in [str(a) for a in args] else (rc, out)
        with patch.object(x, 'normal_id', return_value=udid), \
             patch.object(x, 'tool', return_value=Path('ideviceinfo.exe')), \
             patch.object(x.c, 'command', side_effect=fake):
            return x.device_details('/engine')

    def test_the_addresses_are_upper_case(self):
        # ideviceinfo prints the bytes in lower case; the phone shows them in upper case.
        out = self.read('WiFiAddress: c4:61:8b:34:3c:c0\nBluetoothAddress: fc:66:cf:18:66:b7\n')
        self.assertEqual(out['fields']['wifi'], 'C4:61:8B:34:3C:C0')
        self.assertEqual(out['fields']['bluetooth'], 'FC:66:CF:18:66:B7')

    def test_an_address_the_phone_does_not_report_stays_empty(self):
        out = self.read('DeviceName: iPhone\n')
        self.assertEqual(out['fields']['wifi'], '')
        self.assertEqual(c.mac(''), '')
        self.assertEqual(c.mac(None), '')


    def test_the_slot_kind_is_read_from_the_phones_own_keys(self):
        # IMEI 2 and ICCID 2 belong to slot 2; the phone says whether that slot is the eSIM.
        out = self.read(DUMP + 'SIM1IsEmbedded: false\nSIM2IsEmbedded: true\n')
        self.assertEqual(out['fields']['sim1'], 'physical')
        self.assertEqual(out['fields']['sim2'], 'esim')

    def test_a_phone_that_does_not_say_keeps_the_slot_and_claims_no_kind(self):
        out = self.read(DUMP)
        self.assertNotIn('sim1', out['fields'])
        self.assertNotIn('sim2', out['fields'])

    def test_a_slot_kind_is_not_a_partial_read(self):
        out = self.read(DUMP)
        for key in ('sim1', 'sim2'):
            self.assertIn(key, x.OPTIONAL_KEYS)


class TestDeviceInfoAnswersWithOneShape(unittest.TestCase):
    """device_info is one function with two branches, and a caller must not have to know which.

    The recovery branch answers with the loader's names, product and board; the normal branch
    answered with the phone's own names only, so the firmware page's model read found nothing
    on a booted phone.
    """

    def test_a_phone_in_normal_mode_answers_with_product_and_board(self):
        values = {'ProductType': 'iPhone13,2', 'ProductVersion': '27.2',
                  'BuildVersion': '24B119', 'HardwareModel': 'D53gAP'}

        def fake(root, name, args, timeout=60):
            if '-k' in args:
                return values.get(args[args.index('-k') + 1], '')
            return ''

        with patch.object(x, 'normal_id', return_value='a' * 40), \
             patch.object(x, 'run', side_effect=fake):
            info = x.device_info('/engine')
        self.assertEqual(info['mode'], 'Normal')
        self.assertEqual(info['product'], 'iPhone13,2')
        self.assertEqual(info['board'], 'D53gAP')
        self.assertEqual(info['ProductType'], 'iPhone13,2')


class TestAVersionThatArrivesWithoutItsSeparator(unittest.TestCase):
    """The phone's own answer from the domain that owns the key, never a rebuilt number.

    The global answer can carry the version without its dot. Asking the domains that own the
    key is still a reading; inventing the dot would be a guess, and a wrong dot turns 27.2 into
    2.72 on a bench tool.
    """

    def test_a_dotted_answer_from_the_owning_domain_is_taken(self):
        import extensions as x
        dump = 'ProductType: iPhone13,2\nProductVersion: 272\nBuildVersion: 24B119\n'
        calls = []

        def fake(cmd, env, timeout):
            calls.append(cmd)
            if '-q' in cmd:
                return 0, '27.2\n'
            return 0, dump

        with patch.object(x.c, 'command', fake), patch.object(x, 'normal_id', lambda root: 'u' * 40), \
                patch.object(x.c, 'env_for', lambda root: {}), patch.object(x, 'tool', lambda root, name: name):
            got = x.device_details('/tmp')
        self.assertEqual(got['fields']['version'], '27.2')
        self.assertEqual(got['fields']['version_source'], 'com.apple.mobile.build')
        self.assertTrue(any('-q' in c for c in calls))

    def test_an_answer_without_a_dot_is_left_as_it_arrived(self):
        import extensions as x
        dump = 'ProductType: iPhone13,2\nProductVersion: 272\nBuildVersion: 24B119\n'

        with patch.object(x.c, 'command', lambda cmd, env, timeout: (0, dump)), \
                patch.object(x, 'normal_id', lambda root: 'u' * 40), \
                patch.object(x.c, 'env_for', lambda root: {}), patch.object(x, 'tool', lambda root, name: name):
            got = x.device_details('/tmp')
        self.assertEqual(got['fields']['version'], '272')
        self.assertNotIn('version_source', got['fields'])


class ThePartIdentifiers(unittest.TestCase):
    """Four identity keys the details page and the record need, from the same one answer.

    DieID, MLBSerialNumber, WirelessBoardSerialNumber and FirmwareVersion are printed by the
    phone in the global answer the card already reads, so keeping them costs no second call. A
    build that does not print one leaves the field empty and the row says the source answered
    without it, which is a different sentence from "this phone does not have the part".
    """

    GLOBAL = '\n'.join(('DeviceName: iPhone', 'ProductType: iPhone13,2', 'SerialNumber: F17ABCDEFGHI',
                        'DieID: 3523153951724', 'MLBSerialNumber: F3Y03660MK4P5577',
                        'WirelessBoardSerialNumber: 62532703AD',
                        'FirmwareVersion: iBoot-7459.140.15'))

    def read(self, out, cache=''):
        calls = []

        def fake(args, env=None, timeout=60):
            call = [str(a) for a in args]
            calls.append(call)
            if '-q' in call:
                if call[call.index('-q') + 1] == 'com.apple.mobile.lockdown_cache':
                    return 0, cache
                return 0, ''
            return 0, out

        with patch.object(x, 'normal_id', return_value='a' * 40), \
             patch.object(x, 'tool', return_value=Path('ideviceinfo.exe')), \
             patch.object(x.c, 'command', side_effect=fake):
            return x.device_details('/engine'), calls

    def test_the_four_identifiers_come_from_the_one_global_answer(self):
        out, calls = self.read(self.GLOBAL)
        self.assertEqual(out['fields']['die_id'], '3523153951724')
        self.assertEqual(out['fields']['mlb_serial'], 'F3Y03660MK4P5577')
        self.assertEqual(out['fields']['wifi_serial'], '62532703AD')
        self.assertEqual(out['fields']['iboot'], 'iBoot-7459.140.15')
        # One answer, not one process per key: the card still reads the phone once.
        self.assertEqual(sum(1 for call in calls if '-q' not in call), 1)

    def test_the_udid_is_a_field_so_the_record_can_hold_it(self):
        out, _ = self.read(self.GLOBAL)
        self.assertEqual(out['fields']['udid'], 'a' * 40)
        self.assertEqual(out['udid'], 'a' * 40)

    def test_a_build_without_the_board_serial_is_asked_in_the_cached_copy(self):
        out, calls = self.read('DeviceName: iPhone\nProductType: iPhone13,2',
                               cache='MLBSerialNumber: F3Y03660MK4P5577')
        self.assertEqual(out['fields']['mlb_serial'], 'F3Y03660MK4P5577')
        asked = [call[call.index('-q') + 1] for call in calls if '-q' in call]
        self.assertIn('com.apple.mobile.lockdown_cache', asked)

    def test_the_cached_copy_does_not_overwrite_the_global_answer(self):
        out, _ = self.read(self.GLOBAL, cache='MLBSerialNumber: F3Y00000MK4P0000')
        self.assertEqual(out['fields']['mlb_serial'], 'F3Y03660MK4P5577')

    def test_a_build_that_prints_none_of_them_leaves_them_empty(self):
        out, _ = self.read('DeviceName: iPhone\nProductType: iPhone13,2')
        for field in ('die_id', 'mlb_serial', 'wifi_serial', 'iboot'):
            self.assertEqual(out['fields'][field], '', field)
