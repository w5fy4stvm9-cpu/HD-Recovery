import plistlib, unittest, urllib.parse
from unittest.mock import patch
import core as c
import tss

TICKET = plistlib.dumps({'@ServerVersion': '2.1.0', 'ApImg4Ticket': b'\x30\x82ticket'}, fmt=plistlib.FMT_XML)


def manifest(extra_components=None, with_update=True):
    """A small BuildManifest with the fields Apple's signing server reads."""
    component = {'Digest': b'digest', 'Info': {'RestoreRequestRules': [
        {'Conditions': {'ApRawProductionMode': True}, 'Actions': {'EPRO': True, 'ESEC': True}}]}}
    trusted = {'Trusted': True, 'Info': {'RestoreRequestRules': [{'Conditions': {'ApRequiresImage4': True}, 'Actions': {'ESEC': True}}]}}
    plain = {'Digest': b'plain', 'Info': {'IsFTAB': True}}
    no_rules = {'Digest': b'norules', 'Info': {}}
    base = {'ProductVersion': '27.2.1', 'ProductBuildVersion': '24B156', 'SupportedProductTypes': ['iPhone12,1'],
            'BuildIdentities': [
                {'Info': {'DeviceClass': 'n104ap', 'RestoreBehavior': 'Erase', 'Variant': 'Customer Erase Install (IPSW)'},
                 'ApBoardID': 0x04, 'ApChipID': 0x8030, 'ApSecurityDomain': 0x01, 'UniqueBuildID': b'unique-erase', 'Manifest': {}},
                {'Info': {'DeviceClass': 'n104ap', 'RestoreBehavior': 'Update', 'Variant': 'Customer Upgrade Install (IPSW)',
                          'RequestManifestProperties': ['Ap,Timestamp']},
                 'ApBoardID': 0x04, 'ApChipID': 0x8030, 'ApSecurityDomain': 0x01, 'Ap,Timestamp': 0,
                 'UniqueBuildID': b'unique-update',
                 'Manifest': {'KernelCache': component, 'DeviceTree': trusted, 'LLB': plain, 'iBSS': no_rules,
                              'BasebandFirmware': component, 'Cryptex1,SystemOS': component,
                              'Ap,RestoreSecurePageTableMonitor': component, **(extra_components or {})}}]}
    if not with_update:
        base['BuildIdentities'] = base['BuildIdentities'][:1]
    return base


class Response:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, *args):
        return self.body


def success(ticket=TICKET):
    return Response(('STATUS=0&MESSAGE=SUCCESS&REQUEST_STRING=' + urllib.parse.quote(ticket.decode('utf-8'))).encode())


def refused(message="This device isn't eligible for the requested build."):
    return Response(('STATUS=94&MESSAGE=' + urllib.parse.quote(message)).encode())


DEVICE = c.Device(0x1A2B3C4D5E, 'iPhone12,1', 'n104ap', 'iPhone 11')


class TestRequest(unittest.TestCase):
    def test_update_identity_chosen(self):
        self.assertEqual(tss.identity(manifest(), 'n104ap')['UniqueBuildID'], b'unique-update')
        self.assertEqual(tss.identity(manifest(), 'N104AP')['UniqueBuildID'], b'unique-update')

    def test_missing_update_identity(self):
        with self.assertRaises(ValueError):
            tss.identity(manifest(with_update=False), 'n104ap')
        with self.assertRaises(ValueError):
            tss.identity(manifest(), 'd22ap')

    def test_request_contains_device_and_ticket_tags(self):
        body = tss.request(tss.identity(manifest(), 'n104ap'), DEVICE.ecid, b'n' * 32, b's' * 20, 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee')
        self.assertIs(body['@ApImg4Ticket'], True)
        self.assertIs(body['@BBTicket'], True)
        self.assertEqual(body['ApECID'], DEVICE.ecid)
        self.assertEqual(body['UniqueBuildID'], b'unique-update')
        self.assertEqual(body['ApChipID'], 0x8030)
        self.assertEqual(body['ApBoardID'], 0x04)
        self.assertEqual(body['ApSecurityDomain'], 1)
        self.assertEqual(len(body['ApNonce']), 32)
        self.assertEqual(len(body['SepNonce']), 20)
        self.assertEqual(body['@UUID'], 'AAAAAAAA-BBBB-CCCC-DDDD-EEEEEEEEEEEE')
        self.assertEqual(body['Ap,Timestamp'], 0)
        self.assertNotIn('SerialNumber', body)

    def test_components_filtered_and_rules_applied(self):
        body = tss.request(tss.identity(manifest(), 'n104ap'), 1, b'n' * 32, b's' * 20)
        self.assertIs(body['KernelCache']['EPRO'], True)
        self.assertIs(body['KernelCache']['ESEC'], True)
        self.assertIs(body['DeviceTree']['ESEC'], True)
        self.assertEqual(body['DeviceTree']['Digest'], b'')  # trusted component, digest not in the manifest
        for skipped in ('LLB', 'iBSS', 'BasebandFirmware', 'Cryptex1,SystemOS'):
            self.assertNotIn(skipped, body)

    def test_string_chip_ids_are_numbers(self):
        m = manifest()
        m['BuildIdentities'][1]['ApChipID'] = '0x8030'
        m['BuildIdentities'][1]['ApBoardID'] = '0x04'
        body = tss.request(tss.identity(m, 'n104ap'), 1, b'n' * 32, b's' * 20)
        self.assertEqual(body['ApChipID'], 0x8030)
        self.assertEqual(body['ApBoardID'], 4)


class TestResponse(unittest.TestCase):
    def test_success_parsed(self):
        status, message, ticket = tss.parse_response(('STATUS=0&MESSAGE=SUCCESS&REQUEST_STRING=' + urllib.parse.quote(TICKET.decode())).encode().decode())
        self.assertEqual(status, 0)
        self.assertEqual(message, 'SUCCESS')
        self.assertTrue(ticket)

    def test_refusal_parsed(self):
        status, message, ticket = tss.parse_response('STATUS=94&MESSAGE=This%20device%20isn%27t%20eligible%20for%20the%20requested%20build.')
        self.assertEqual(status, 94)
        self.assertEqual(message, "This device isn't eligible for the requested build.")
        self.assertEqual(ticket, b'')

    def test_garbage_rejected(self):
        with self.assertRaises(ValueError):
            tss.parse_response('<html>not a tss answer</html>')

    def test_success_without_ticket_is_not_signed(self):
        status, message, ticket = tss.parse_response('STATUS=0&MESSAGE=SUCCESS')
        self.assertEqual((status, ticket), (0, b''))


class TestCheck(unittest.TestCase):
    def setUp(self):
        # These assertions quote the source language, and the module answers in whatever
        # language the interface is set to. Another test in the same process can leave it
        # on English, so pin it here rather than depending on the order the file runs in.
        import i18n
        self._language = i18n.get_language()
        i18n.set_language(i18n.catalog().source)

    def tearDown(self):
        import i18n
        i18n.set_language(self._language)

    def test_signed(self):
        with patch('urllib.request.urlopen', return_value=success()) as req:
            result = tss.check(manifest(), DEVICE)
        self.assertTrue(result.signed)
        self.assertEqual(result.ticket_bytes, len(b'\x30\x82ticket'))
        self.assertEqual(result.build, '24B156')
        self.assertIn('подписывает', result.describe())
        self.assertEqual(req.call_args.args[0].full_url, tss.TSS_URL)

    def test_unsigned(self):
        with patch('urllib.request.urlopen', return_value=refused()):
            result = tss.check(manifest(), DEVICE)
        self.assertFalse(result.signed)
        self.assertEqual(result.status, 94)
        self.assertIn("isn't eligible", result.message)

    def test_require_blocks_unsigned(self):
        with patch('urllib.request.urlopen', return_value=refused()):
            with self.assertRaises(ValueError) as error:
                tss.require(manifest(), DEVICE)
        self.assertIn('24B156', str(error.exception))
        self.assertIn('заблокирован', str(error.exception))

    def test_require_passes_signed(self):
        with patch('urllib.request.urlopen', return_value=success()):
            self.assertTrue(tss.require(manifest(), DEVICE).signed)

    def test_network_failure_blocks(self):
        with patch('urllib.request.urlopen', side_effect=OSError('offline')):
            with self.assertRaises(ValueError) as error:
                tss.check(manifest(), DEVICE)
        self.assertIn('Apple TSS', str(error.exception))

    def test_no_device_identifiers_beyond_ecid(self):
        with patch('urllib.request.urlopen', return_value=success()) as req:
            tss.check(manifest(), DEVICE)
        sent = plistlib.loads(req.call_args.args[0].data)
        for forbidden in ('ApSerialNumber', 'SerialNumber', 'UniqueDeviceID', 'ApUdid'):
            self.assertNotIn(forbidden, sent)


class TestFuseState(unittest.TestCase):
    """CPFM is the one descriptor field that changes a decision, and only to refuse."""

    def setUp(self):
        import i18n
        self._language = i18n.get_language()
        i18n.set_language(i18n.catalog().source)

    def tearDown(self):
        import i18n
        i18n.set_language(self._language)

    def test_the_bits_are_read_the_way_pymobiledevice3_names_them(self):
        self.assertEqual(tss.fuse_kind(0x03), 'production')
        self.assertEqual(tss.fuse_kind(0x02), 'production')
        self.assertEqual(tss.fuse_kind(0x01), 'development')
        self.assertEqual(tss.fuse_kind(0x00), 'development')
        self.assertEqual(tss.fuse_kind(None), 'unknown')
        self.assertEqual(tss.fuse_kind('0x03'), 'unknown')

    def test_a_development_fused_chip_is_named_and_nothing_is_sent(self):
        device = c.Device(0x1A2B3C4D5E, 'iPhone12,1', 'n104ap', 'iPhone 11', 0x01)
        with patch('urllib.request.urlopen') as opener:
            with self.assertRaises(ValueError) as error:
                tss.check(manifest(), device)
        self.assertEqual(opener.call_count, 0)
        self.assertIn('CPFM', str(error.exception))
        self.assertIn('0x01', str(error.exception))

    def test_require_refuses_the_same_way(self):
        device = c.Device(0x1A2B3C4D5E, 'iPhone12,1', 'n104ap', 'iPhone 11', 0x00)
        with patch('urllib.request.urlopen') as opener:
            with self.assertRaises(ValueError):
                tss.require(manifest(), device)
        self.assertEqual(opener.call_count, 0)

    def test_a_production_fused_chip_sends_exactly_what_it_sent_before(self):
        fixed = dict(apnonce=b'\x01' * 32, sepnonce=b'\x02' * 20, request_id='abcdef')
        with patch('urllib.request.urlopen', return_value=success()) as req:
            result = tss.check(manifest(), c.Device(0x1A2B3C4D5E, 'iPhone12,1', 'n104ap', 'iPhone 11', 0x03), **fixed)
        self.assertEqual(result.fuse, 'production')
        sent = plistlib.loads(req.call_args.args[0].data)
        self.assertIs(sent['ApProductionMode'], True)
        self.assertIs(sent['ApSecurityMode'], True)
        # Byte for byte the same request a phone that reported no fuse byte gets.
        with patch('urllib.request.urlopen', return_value=success()) as silent:
            self.assertEqual(tss.check(manifest(), DEVICE, **fixed).fuse, 'unknown')
        self.assertEqual(req.call_args.args[0].data, silent.call_args.args[0].data)


if __name__ == '__main__':
    unittest.main(verbosity=2)
