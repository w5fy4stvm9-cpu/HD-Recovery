"""The MDM read: what the phone answers, and what this build refuses to claim.

Every test here is about detection. The module has no code that installs, removes or defeats an
enrollment, and the first test states that as a fact about the calls it makes: one tool, one
read-only query, no arguments that could change anything.
"""
import plistlib
import unittest
from unittest.mock import patch

import core as c
import extensions as x
import mdm


def answer(data):
    return plistlib.dumps(data).decode('utf-8')


class Calls:
    """A stand-in for the engine: it answers the domains it is given and records every call."""

    def __init__(self, domains=None, fail=()):
        self.domains = dict(domains or {})
        self.fail = set(fail)
        self.calls = []

    def command(self, args, env=None, timeout=60):
        args = [str(a) for a in args]
        self.calls.append(args)
        domain = args[args.index('-q') + 1] if '-q' in args else ''
        if domain in self.fail:
            return 1, 'ERROR: Could not find the requested domain'
        if domain in self.domains:
            data = self.domains[domain]
            return 0, data if isinstance(data, str) else answer(data)
        return 0, answer({})

    def read(self, udid='a' * 40):
        with patch.object(x, 'tool', return_value='ideviceinfo.exe'), \
             patch.object(c, 'command', side_effect=self.command):
            return mdm.read('/engine', udid)


class TheRead(unittest.TestCase):
    def test_it_asks_and_never_changes_anything(self):
        calls = Calls({mdm.CHAPERONE: {'DeviceIsChaperoned': False}})
        calls.read()
        self.assertTrue(calls.calls)
        for args in calls.calls:
            self.assertEqual(args[0], 'ideviceinfo.exe', args)
            self.assertIn('-q', args, args)
            # Nothing that installs, removes, prepares or pairs: a query and nothing else.
            for forbidden in ('-k', 'install', 'remove', 'prepare', 'erase', 'pair'):
                self.assertNotIn(forbidden, args, args)

    def test_a_supervised_phone_says_so_and_names_the_query(self):
        result = Calls({mdm.CHAPERONE: {'DeviceIsChaperoned': True}}).read()
        self.assertEqual(result['supervised']['state'], 'read')
        self.assertEqual(result['supervised']['value'], 'true')
        self.assertEqual(result['supervised']['source'],
                         'lockdown/com.apple.mobile.chaperone/DeviceIsChaperoned')

    def test_a_phone_that_is_not_supervised_is_read_not_inferred(self):
        result = Calls({mdm.CHAPERONE: {'DeviceIsChaperoned': False}}).read()
        self.assertEqual(result['supervised']['state'], 'read')
        self.assertEqual(result['supervised']['value'], 'false')

    def test_a_failed_call_is_a_failed_call_not_a_no(self):
        result = Calls(fail=(mdm.CHAPERONE,)).read()
        self.assertEqual(result['supervised']['state'], 'failed')
        self.assertEqual(result['supervised']['value'], '')
        self.assertIn('Could not find', result['supervised']['detail'])

    def test_a_domain_that_answers_without_the_key_is_absent_not_failed(self):
        result = Calls({mdm.CHAPERONE: {'SomethingElse': 1}}).read()
        self.assertEqual(result['supervised']['state'], 'absent')

    def test_the_cloud_configuration_carries_the_organization_and_its_id(self):
        cloud = {'CloudConfigurationDetails': {
            'OrganizationName': 'Acme Manufacturing', 'OrganizationUUID': 'A1B2-C3D4',
            'IsSupervised': True, 'IsMandatory': True}}
        result = Calls({mdm.CLOUD: cloud}).read()
        self.assertEqual(result['organization']['value'], 'Acme Manufacturing')
        self.assertEqual(result['organization']['source'],
                         'lockdown/com.apple.mobile.cloud_configuration/CloudConfigurationDetails/OrganizationName')
        self.assertEqual(result['organization_id']['value'], 'A1B2-C3D4')
        # Supervision falls back to the same record when the chaperone domain has no key.
        self.assertEqual(result['supervised']['value'], 'true')

    def test_the_enrollment_id_comes_from_the_management_domain(self):
        result = Calls({mdm.MGMT: {'ExternalId': 'E-9F3A21'}}).read()
        self.assertEqual(result['enrollment_id']['state'], 'read')
        self.assertEqual(result['enrollment_id']['value'], 'E-9F3A21')
        self.assertEqual(result['enrollment_id']['source'], 'lockdown/com.apple.mgmt.ExternalId/ExternalId')

    def test_no_enrollment_id_is_not_a_claim_of_no_enrollment(self):
        # A management profile can sit on a phone without an enrollment id, and the profile
        # list is the answer this build cannot read: the row says where the answer lives.
        result = Calls({mdm.CHAPERONE: {'DeviceIsChaperoned': False}}).read()
        self.assertEqual(result['enrollment_id']['state'], 'absent')
        self.assertEqual(result['enrollment_id']['value'], '')

    def test_a_phone_that_is_not_there_leaves_every_answer_refused(self):
        with patch.object(x, 'normal_id', side_effect=ValueError('no device')):
            result = mdm.read('/engine', '')
        for name in ('supervised', 'organization', 'organization_id', 'enrollment_id'):
            self.assertNotEqual(result[name]['state'], 'read', name)

    def test_an_answer_that_is_not_a_property_list_is_still_read(self):
        result = Calls({mdm.CHAPERONE: 'DeviceIsChaperoned: true\n'}).read()
        self.assertEqual(result['supervised']['value'], 'true')

    def test_each_domain_is_asked_once_per_page(self):
        calls = Calls({mdm.CHAPERONE: {'DeviceIsChaperoned': True}})
        calls.read()
        asked = [args[args.index('-q') + 1] for args in calls.calls if '-q' in args]
        self.assertEqual(sorted(asked), sorted(set(asked)), asked)
        self.assertEqual(set(asked), {mdm.CHAPERONE, mdm.CLOUD, mdm.MGMT})

    def test_a_warning_line_does_not_spoil_the_answer(self):
        # ideviceinfo writes its warnings to the same stream the property list comes back on.
        noisy = 'WARNING: unknown domain\n' + answer({'DeviceIsChaperoned': True})
        result = Calls({mdm.CHAPERONE: noisy}).read()
        self.assertEqual(result['supervised']['value'], 'true')

