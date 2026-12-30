"""The details page: every row present, every value with the entry it came from, no invention.

The page used to answer nine rows with one sentence about a node it did not read. These tests
hold the two rules that replaced it: a row carries the value and the entry and key it was read
from, or it carries the reason no entry named it, and the two are never confused with each
other.
"""
import json
import unittest

import core as c
import details

CATALOG = json.loads((c.BASE / 'translations.json').read_text(encoding='utf-8'))['strings']

# One phone as the read layer would hand it over: the identifiers the card already had, the
# entries the probe read, and the battery counters.
FIELDS = {'name': 'iPhone', 'product': 'iPhone13,2', 'version': '27.2', 'build': '24B119',
          'serial': 'DNPDD2620F00', 'model_number': 'MGHN3', 'region': 'VC/A', 'locale': 'en_EG',
          'timezone': 'Africa/Cairo', 'activation': 'Activated', 'battery': '82',
          'storage_total': '64000000000', 'imei': '353045111597868',
          'imei2': '353045112130651', 'hardware': 'D53gAP', 'hardware_version': '8101',
          'partition': 'GUID_partition_scheme', 'wireless_technology': 'kCTWirelessTechnologyLTE',
          'telephony': 'true', 'sim_tray': 'kCTSIMSupportSIMTrayInsertedWithSIM',
          'imsi': '302610361615379', 'protocol': '2', 'baseband_activation': 'V2',
          'wifi': 'FC:66:CF:18:66:B7', 'bluetooth': 'FC:66:CF:10:AD:63',
          'carrier_id': 'com.apple.Bell_ca', 'carrier': 'Bell 73.0',
          'sim_status': 'kCTSIMSupportSIMStatusReady'}

NODES = {'storage_type': {'state': 'read', 'value': 'TLC', 'source': 'ASPStorage/default-bits-per-cell',
                          'tried': [], 'reason': ''},
         'wifi_module': {'state': 'read', 'value': 'Low Temp WiFi (US)',
                         'source': 'AppleBCMWLANCore/ModuleInfo', 'tried': [], 'reason': ''},
         'wifi_serial': {'state': 'absent', 'value': '', 'source': '',
                         'tried': ['AppleBCMWLANCore'], 'reason': 'nand_syscfg'},
         'proximity': {'state': 'read', 'value': 'FWP0304J15SMVYAC', 'source':
                       'AppleH13CamIn/ProximitySensorSerialNumString', 'tried': [], 'reason': ''},
         'ambient': {'state': 'absent', 'value': '', 'source': '', 'tried': ['AppleH13CamIn'],
                     'reason': 'not_in_nodes'},
         'dot_matrix': {'state': 'read', 'value': 'DN803132DRMN283QW', 'source':
                        'AppleH13CamIn/FrontIRStructuredLightProjectorSerialNumString',
                        'tried': [], 'reason': ''},
         'front_ir': {'state': 'read', 'value': 'DNM027736ZDN9671E', 'source':
                      'AppleH13CamIn/FrontIRCameraModuleSerialNumString', 'tried': [], 'reason': ''},
         'cover': {'state': 'absent', 'value': '', 'source': '', 'tried': ['AppleH13CamIn'],
                   'reason': 'not_in_nodes'},
         'vibrator': {'state': 'absent', 'value': '', 'source': '', 'tried': ['AppleH13CamIn'],
                      'reason': 'not_in_nodes'}}

BATTERY = {'cycle_count': 125, 'cycle_count_entry': 132,
           'cycle_source': 'AppleSmartBatteryPack.BatteryData.CycleCount',
           'design_capacity': 3254, 'full_charge_capacity': 3003, 'capacity_ratio': 92,
           'max_capacity_percent': 100}

PARTS = {'front_ir': '', 'battery': 'F8Y0095128LM6YMA6', 'display': 'LPT5N-2841',
         'board': 'F3Y03660MK4P5577'}


# The management answer: a supervised phone whose organization is not on the cable, and the
# same phone when the cloud configuration does carry it. Detection, never a change.
MDM = {'supervised': {'state': 'read', 'value': 'true',
                      'source': 'lockdown/com.apple.mobile.chaperone/DeviceIsChaperoned'},
       'organization': {'state': 'absent', 'value': '',
                        'source': 'lockdown/com.apple.mobile.cloud_configuration/CloudConfigurationDetails'},
       'organization_id': {'state': 'absent', 'value': '',
                           'source': 'lockdown/com.apple.mobile.cloud_configuration/CloudConfigurationDetails'},
       'enrollment_id': {'state': 'absent', 'value': '', 'source': 'lockdown/com.apple.mgmt.ExternalId'}}

MDM_ORG = {'supervised': {'state': 'read', 'value': 'true',
                          'source': 'lockdown/com.apple.mobile.chaperone/DeviceIsChaperoned'},
           'organization': {'state': 'read', 'value': 'Acme Manufacturing',
                            'source': 'lockdown/com.apple.mobile.cloud_configuration/CloudConfigurationDetails/OrganizationName'},
           'organization_id': {'state': 'read', 'value': 'A1B2C3D4',
                               'source': 'lockdown/com.apple.mobile.cloud_configuration/CloudConfigurationDetails/OrganizationUUID'},
           'enrollment_id': {'state': 'read', 'value': 'E-9F3A21',
                             'source': 'lockdown/com.apple.mgmt.ExternalId/ExternalId'}}

def page(**overrides):
    arguments = dict(fields=FIELDS, model_name='iPhone 12', chip='A14', battery=BATTERY,
                     parts=PARTS, udid='00008101-000A1B2C3D4E5F6G', nodes=NODES, mdm=MDM)
    arguments.update(overrides)
    return details.build(**arguments)


def rows(page):
    return {row['key']: row for group in page['groups'] for row in group['rows']}


def group_of(page, gid):
    return next(group for group in page['groups'] if group['id'] == gid)


class TheTwoRegions(unittest.TestCase):
    def test_the_sales_region_and_the_locale_region_are_two_rows(self):
        found = rows(page())
        self.assertEqual(found['sales_region']['value'], 'VC/A')
        self.assertEqual(found['region']['value'], 'en_EG')
        self.assertEqual(found['region']['label'], 'Регион')
        self.assertEqual(found['sales_region']['label'], 'Регион продажи')

    def test_the_dates_group_carries_the_locale_and_not_the_sales_region(self):
        dates = {row['key']: row for row in group_of(page(), 'dates')['rows']}
        self.assertEqual(dates['region']['value'], 'en_EG')


class TheHardwareRows(unittest.TestCase):
    def test_the_board_name_and_the_chip_version_are_two_rows(self):
        found = rows(page())
        self.assertEqual(found['hardware_model']['value'], 'D53gAP')
        self.assertEqual(found['hardware_model']['label'], 'Модель платы')
        self.assertEqual(found['hardware_version']['value'], '8101')
        self.assertEqual(found['hardware_version']['label'], 'Версия платы')
        self.assertEqual(found['hardware_version']['note'], 'lockdown/ChipID')

    def test_a_phone_without_the_chip_id_keeps_the_version_row_and_says_why(self):
        found = rows(page(fields={k: v for k, v in FIELDS.items() if k != 'hardware_version'}))
        self.assertEqual(found['hardware_version']['state'], 'refused')
        self.assertEqual(found['hardware_version']['reason'], 'no_answer')


class TheModelFacts(unittest.TestCase):
    def test_the_three_model_facts_come_from_the_model_table(self):
        found = rows(page())
        self.assertEqual(found['screen_size']['value'], '6.1"')
        self.assertEqual(found['screen_resolution']['value'], '2532x1170')
        self.assertEqual(found['release_date']['value'], '2020-10-23')

    def test_a_model_fact_says_it_is_a_model_fact(self):
        found = rows(page())
        for key in ('screen_size', 'screen_resolution', 'release_date'):
            self.assertEqual(found[key]['note'], details.MODEL_AND_ANNOUNCED
                             if key == 'release_date' else details.MODEL_NOTE)
            self.assertEqual(found[key]['fields']['model'], 'iPhone13,2')

    def test_the_release_row_also_carries_the_announcement_date(self):
        self.assertEqual(rows(page())['release_date']['fields']['announced'], '2020-10-13')

    def test_a_model_the_table_does_not_carry_is_told_so(self):
        found = rows(page(fields=dict(FIELDS, product='iPhone99,1')))
        self.assertEqual(found['screen_size']['state'], 'refused')
        self.assertEqual(found['screen_size']['reason'], 'not_in_table')
        self.assertEqual(found['release_date']['reason'], 'not_in_table')

    def test_the_manufacturing_date_stays_refused(self):
        self.assertEqual(rows(page())['manufacture_date']['reason'], 'apple_database')


class TheBattery(unittest.TestCase):
    def test_the_row_leads_with_the_batterys_own_counter_and_names_the_other(self):
        found = rows(page())['cycles']
        self.assertEqual(found['value'], '125')
        self.assertEqual(found['note'], details.NOTES['cycles_entry'])
        self.assertEqual(found['fields']['entry'], 132)

    def test_one_counter_keeps_the_row_plain(self):
        found = rows(page(battery={'cycle_count': 132, 'cycle_source': 'AppleSmartBattery.CycleCount'}))['cycles']
        self.assertEqual(found['value'], '132')
        self.assertNotIn('entry', found['fields'])

    def test_the_phones_own_health_percentage_has_its_own_row(self):
        found = rows(page())
        self.assertEqual(found['battery_max']['value'], '100%')
        self.assertEqual(found['battery_life']['value'], '92%')
        self.assertNotEqual(found['battery_max']['label'], found['battery_life']['label'])

    def test_a_phone_that_reports_no_percentage_keeps_the_ratio_and_says_why(self):
        found = rows(page(battery={'design_capacity': 3254, 'full_charge_capacity': 3003,
                                   'capacity_ratio': 92}))['battery_max']
        self.assertEqual(found['state'], 'refused')
        self.assertEqual(found['reason'], 'no_answer')


class TheEntryRows(unittest.TestCase):
    def test_a_row_that_was_read_names_the_entry_and_key(self):
        found = rows(page())
        self.assertEqual(found['storage_type']['value'], 'TLC')
        self.assertEqual(found['storage_type']['note'], 'ASPStorage/default-bits-per-cell')
        self.assertEqual(found['proximity']['note'],
                         'AppleH13CamIn/ProximitySensorSerialNumString')

    def test_a_row_no_entry_named_keeps_the_entries_it_asked_out_of_the_cell(self):
        # The nodes are a log line now, not a sentence in a value cell: four of these rows under
        # one another put four identical paragraphs of English node names in a customer's card.
        found = rows(page())['ambient']
        self.assertEqual(found['state'], 'refused')
        self.assertEqual(found['reason'], 'not_in_nodes')
        self.assertEqual(found['note'], '')
        self.assertEqual(found['fields']['nodes'], 'AppleH13CamIn')
        self.assertEqual(found['log_detail'], {'nodes': 'AppleH13CamIn', 'reason': 'not_in_nodes'})

    def test_the_wifi_serial_says_where_that_value_lives(self):
        found = rows(page())['wifi_serial']
        self.assertEqual(found['reason'], 'nand_syscfg')

    def test_the_page_no_longer_claims_a_node_it_did_not_read(self):
        text = json.dumps(page(), ensure_ascii=False)
        self.assertNotIn('needs_node', text)


class TheSimRows(unittest.TestCase):
    def test_the_tray_constant_becomes_a_word_the_catalogue_has(self):
        found = rows(page())['sim_tray']
        self.assertEqual(found['value'], details.TRAY['kCTSIMSupportSIMTrayInsertedWithSIM'])
        self.assertTrue(found['translate'])
        self.assertIn(found['value'], CATALOG)

    def test_a_tray_constant_the_table_does_not_know_is_printed_as_it_came(self):
        found = rows(page(fields=dict(FIELDS, sim_tray='kCTSIMSupportSIMTraySomethingNew')))['sim_tray']
        self.assertEqual(found['value'], 'kCTSIMSupportSIMTraySomethingNew')
        self.assertFalse(found['translate'])

    def test_call_function_is_named_for_what_it_actually_says(self):
        found = rows(page())['call_function']
        self.assertEqual(found['value'], 'Да')
        self.assertIn('TelephonyCapability', found['note'])

    def test_the_imsi_is_read_and_names_its_key(self):
        found = rows(page())['imsi']
        self.assertEqual(found['value'], '302610361615379')
        self.assertEqual(found['note'], 'lockdown/InternationalMobileSubscriberIdentity')

    def test_the_imei_2_stays_exactly_as_the_phone_reported_it(self):
        self.assertEqual(rows(page())['imei2']['value'], '353045112130651')


class TheJailbreakRow(unittest.TestCase):
    def test_it_says_not_checked_and_never_no(self):
        found = rows(page())['jailbreak']
        self.assertEqual(found['state'], 'refused')
        self.assertEqual(found['reason'], 'not_checked')
        self.assertEqual(details.REASONS['not_checked'], 'Не проверено.')
        self.assertNotIn(found['value'], ('Нет', 'No'))

    def test_the_note_names_the_check_that_would_settle_it(self):
        found = rows(page())['jailbreak']
        self.assertIn('систему на самом телефоне', found['note'])


class TheCatalogue(unittest.TestCase):
    """Every sentence the page can print is a catalogue key, in every language."""

    def assert_in_catalogue(self, page):
        for group in page['groups']:
            self.assertIn(group['title'], CATALOG, group['title'])
            for row in group['rows']:
                self.assertIn(row['label'], CATALOG, row['label'])
                if row['state'] != 'read':
                    self.assertIn(page['reasons'][row['reason']], CATALOG, row['reason'])

    def test_every_sentence_the_page_writes_is_in_the_catalogue(self):
        for name, sentence in details.NOTES.items():
            self.assertIn(sentence, CATALOG, name)
        for reason, sentence in details.REASONS.items():
            self.assertIn(sentence, CATALOG, reason)
        for value in details.TRAY.values():
            self.assertIn(value, CATALOG, value)

    def test_the_full_page_is_translated(self):
        self.assert_in_catalogue(page())

    def test_the_empty_page_is_translated(self):
        empty = {'state': 'absent', 'value': '', 'source': '', 'tried': [], 'reason': 'no_entry'}
        self.assert_in_catalogue(page(fields={}, model_name='', chip='', battery={}, parts={},
                                      nodes={key: empty for key in NODES}, udid=''))

class TheManagementCard(unittest.TestCase):
    """Detection and evidence: the phone's own answer, or the place the answer lives."""

    def test_it_is_its_own_group_at_the_end_of_the_page(self):
        built = page()
        self.assertEqual(built['groups'][-1]['id'], 'mdm')
        self.assertEqual([group['id'] for group in built['groups']].count('mdm'), 1)

    def test_a_supervised_phone_says_yes_and_names_the_query(self):
        row = rows(page())['mdm_supervised']
        self.assertEqual(row['state'], 'read')
        self.assertEqual(row['value'], 'Да')
        self.assertTrue(row['translate'])
        self.assertEqual(row['note'],
                         'lockdown/com.apple.mobile.chaperone/DeviceIsChaperoned')

    def test_a_phone_that_is_not_supervised_says_no_from_its_own_answer(self):
        built = page(mdm={'supervised': {'state': 'read', 'value': 'false',
                                        'source': 'lockdown/com.apple.mobile.chaperone/DeviceIsChaperoned'}})
        row = rows(built)['mdm_supervised']
        self.assertEqual(row['state'], 'read')
        self.assertEqual(row['value'], 'Нет')

    def test_a_failed_call_is_not_turned_into_a_no(self):
        built = page(mdm={'supervised': {'state': 'failed', 'value': '',
                                        'source': 'lockdown/com.apple.mobile.chaperone',
                                        'detail': 'ERROR: no answer'}})
        row = rows(built)['mdm_supervised']
        self.assertEqual(row['state'], 'refused')
        self.assertEqual(row['reason'], 'cable_error')

    def test_the_organization_says_where_it_lives_when_the_cable_cannot_carry_it(self):
        built = page()
        row = rows(built)['mdm_organization']
        self.assertEqual(row['state'], 'refused')
        self.assertEqual(row['reason'], 'device_profiles')
        # The row read first carries the place to look; the rows under it keep the short reason.
        self.assertEqual(rows(built)['mdm_enrolled']['reason'], 'device_profiles_where')
        self.assertIn('VPN', built['reasons']['device_profiles_where'])

    def test_the_organization_fills_from_the_cloud_configuration_when_it_answers(self):
        row = rows(page(mdm=MDM_ORG))['mdm_organization']
        self.assertEqual(row['state'], 'read')
        self.assertEqual(row['value'], 'Acme Manufacturing')
        self.assertIn('CloudConfigurationDetails/OrganizationName', row['note'])

    def test_the_enrollment_id_is_copyable_when_the_phone_carries_it(self):
        row = rows(page(mdm=MDM_ORG))['mdm_enrollment_id']
        self.assertEqual(row['state'], 'read')
        self.assertEqual(row['value'], 'E-9F3A21')
        self.assertTrue(row['copy'])

    def test_no_enrollment_id_does_not_become_no_enrollment(self):
        built = page()
        self.assertEqual(rows(built)['mdm_enrolled']['state'], 'refused')
        self.assertEqual(rows(built)['mdm_enrolled']['reason'], 'device_profiles_where')
        self.assertEqual(rows(built)['mdm_enrollment_id']['reason'], 'device_profiles')

    def test_the_customer_line_names_the_organization_when_it_is_known(self):
        row = rows(page(mdm=MDM_ORG))['mdm_summary']
        self.assertEqual(row['state'], 'read')
        self.assertIn('{org}', row['value'])
        self.assertEqual(row['fields']['org'], 'Acme Manufacturing')
        self.assertTrue(row['translate'])

    def test_the_customer_line_names_the_only_route_when_the_organization_is_not_known(self):
        row = rows(page())['mdm_summary']
        self.assertIn('Apple Business Manager', row['value'])
        self.assertEqual(row['fields'], {})

    def test_an_unreadable_answer_claims_nothing(self):
        built = page(mdm={'supervised': {'state': 'failed', 'value': '', 'source': ''}})
        row = rows(built)['mdm_summary']
        self.assertIn('ничего не утверждает', row['value'])
        self.assertNotIn('{org}', row['value'])

    def test_every_management_row_keeps_its_place_on_an_empty_page(self):
        built = page(mdm={})
        keys = [row['key'] for group in built['groups'] if group['id'] == 'mdm'
                for row in group['rows']]
        self.assertEqual(keys, ['mdm_supervised', 'mdm_enrolled', 'mdm_enrollment_id',
                                'mdm_organization', 'mdm_organization_id', 'mdm_summary'])
        for row in rows(built).values():
            if row['key'].startswith('mdm_') and row['key'] != 'mdm_summary':
                self.assertEqual(row['state'], 'refused', row['key'])

    def test_the_group_count_stays_a_count_of_facts_read(self):
        # The sentence for the customer is written from what was read; counting it as a fact
        # read would make a failed read look like one row that answered.
        built = page(mdm={'supervised': {'state': 'failed', 'value': '', 'source': ''}})
        self.assertTrue(rows(built)['mdm_summary']['written'])
        read = [row for group in built['groups'] for row in group['rows']
                if row['state'] == 'read' and not row.get('written')]
        self.assertEqual(built['counts']['read'], len(read))


class ThePreIntakeStrip(unittest.TestCase):
    """Two verdicts before the technician takes the device in, both from the cards below."""

    def strip(self, **kwargs):
        return page(**kwargs)['pre_intake']

    def cell(self, strip, cid):
        return next(cell for cell in strip['cells'] if cell['id'] == cid)

    def test_it_sits_above_the_groups_with_two_cells(self):
        built = page()
        self.assertEqual(built['pre_intake']['title'], 'Проверка перед приёмкой')
        self.assertEqual([cell['id'] for cell in built['pre_intake']['cells']], ['mdm', 'imei'])
        self.assertEqual([cell['target'] for cell in built['pre_intake']['cells']], ['mdm', 'egypt'])

    def test_a_supervised_phone_names_the_organization_when_it_is_known(self):
        cell = self.cell(self.strip(mdm=MDM_ORG), 'mdm')
        self.assertEqual(cell['word'], 'Под наблюдением')
        self.assertEqual(cell['tone'], 'warn')
        self.assertEqual(cell['fields']['org'], 'Acme Manufacturing')
        self.assertIn('{org}', cell['line'])

    def test_a_supervised_phone_without_the_organization_says_where_it_lives(self):
        cell = self.cell(self.strip(), 'mdm')
        self.assertEqual(cell['word'], 'Под наблюдением')
        self.assertEqual(cell['fields'], {})
        self.assertIn('профиле управления', cell['line'])

    def test_a_phone_that_is_not_supervised_is_not_a_clean_bill(self):
        mdm = {'supervised': {'state': 'read', 'value': 'false', 'source': ''}}
        cell = self.cell(self.strip(mdm=mdm), 'mdm')
        self.assertEqual(cell['word'], 'Не под наблюдением')
        self.assertEqual(cell['tone'], 'idle')
        self.assertIn('VPN', cell['line'])

    def test_a_failed_read_is_unknown_and_never_a_no(self):
        mdm = {'supervised': {'state': 'failed', 'value': '', 'source': ''}}
        cell = self.cell(self.strip(mdm=mdm), 'mdm')
        self.assertEqual(cell['word'], 'Неизвестно')
        self.assertNotIn(cell['word'], ('Не под наблюдением', 'Нет'))

    def test_a_status_the_technician_recorded_is_shown_as_his(self):
        for status, word, tone in (('registered', 'Зарегистрирован', 'good'),
                                   ('unregistered', 'Не зарегистрирован', 'bad'),
                                   ('unchecked', 'Не проверялся', 'idle')):
            cell = self.cell(self.strip(egypt={'status': status, 'saved': True}), 'imei')
            self.assertEqual(cell['word'], word, status)
            self.assertEqual(cell['tone'], tone, status)
            self.assertIn('Он не прочитан с телефона', cell['line'], status)

    def test_no_record_is_said_rather_than_guessed(self):
        cell = self.cell(self.strip(egypt={'status': '', 'saved': True}), 'imei')
        self.assertEqual(cell['word'], 'Ещё не записан')
        self.assertEqual(cell['tone'], 'idle')
        self.assertIn('не записан', cell['line'])

    def test_a_moved_number_leads_and_carries_the_ninety_days(self):
        cell = self.cell(self.strip(egypt={'status': 'registered', 'saved': True,
                                           'change': {'from': {}, 'to': {}}}), 'imei')
        self.assertEqual(cell['word'], 'Номер изменился')
        self.assertEqual(cell['tone'], 'bad')
        self.assertIn('90', cell['line'])

    def test_a_record_that_could_not_be_saved_is_not_a_verdict(self):
        cell = self.cell(self.strip(egypt={'status': 'registered', 'saved': False,
                                           'error': 'disk full'}), 'imei')
        self.assertEqual(cell['word'], 'Неизвестно')
        self.assertEqual(cell['fields']['error'], 'disk full')

    def test_every_word_and_line_is_in_the_catalogue(self):
        states = [page(), page(mdm=MDM_ORG),
                  page(mdm={'supervised': {'state': 'read', 'value': 'false', 'source': ''}}),
                  page(mdm={'supervised': {'state': 'failed', 'value': '', 'source': ''}})]
        for egypt in ({'status': ''}, {'status': 'registered'}, {'status': 'unregistered'},
                      {'status': 'unchecked'}, {'change': {'from': {}, 'to': {}}},
                      {'status': 'registered', 'saved': False, 'error': 'x'}):
            states.append(page(egypt=egypt))
        for built in states:
            strip = built['pre_intake']
            self.assertIn(strip['title'], CATALOG)
            self.assertIn(strip['open'], CATALOG)
            for cell in strip['cells']:
                self.assertIn(cell['title'], CATALOG, cell['title'])
                self.assertIn(cell['word'], CATALOG, cell['word'])
                self.assertIn(cell['line'], CATALOG, cell['line'][:40])



class ThePartSerialRows(unittest.TestCase):
    """The serials of the parts that move between phones, and where each one is read.

    The page read three of these values and did not print them, and it answered a fourth with
    a sentence that said the value is not on the phone - while the phone prints it in the same
    answer the card is built from. A row here carries the phone's own word, or the reason the
    source answered without it.
    """

    def test_the_die_id_is_its_own_row_beside_the_chip_id(self):
        found = rows(page(fields={**FIELDS, 'die_id': '3523153951724'}))
        self.assertEqual(found['die_id']['value'], '3523153951724')
        self.assertEqual(found['die_id']['note'], 'lockdown/DieID')
        self.assertEqual(found['die_id']['label'], 'DieID')
        # Not a second name for ECID: the two are different rows with different values.
        self.assertNotEqual(found['die_id']['label'], found['ecid']['label'])

    def test_a_phone_that_does_not_print_the_die_id_keeps_the_row(self):
        found = rows(page())
        self.assertEqual(found['die_id']['state'], 'refused')
        self.assertEqual(found['die_id']['reason'], 'no_answer')

    def test_the_bootloader_version_is_its_own_row_beside_the_ios_version(self):
        found = rows(page(fields={**FIELDS, 'iboot': 'iBoot-7459.140.15'}))
        self.assertEqual(found['iboot']['value'], 'iBoot-7459.140.15')
        self.assertEqual(found['iboot']['label'], 'Версия iBoot')
        self.assertEqual(found['iboot']['note'], 'lockdown/FirmwareVersion')
        self.assertNotEqual(found['iboot']['label'], found['firmware']['label'])

    def test_the_chip_platform_is_printed_when_the_phone_reports_it(self):
        found = rows(page(fields={**FIELDS, 'hardware_platform': 't8030'}))
        self.assertEqual(found['platform']['value'], 't8030')
        self.assertEqual(found['platform']['note'], 'lockdown/HardwarePlatform')

    def test_a_phone_without_the_platform_keeps_the_row_and_says_why(self):
        found = rows(page())
        self.assertEqual(found['platform']['state'], 'refused')
        self.assertEqual(found['platform']['reason'], 'no_answer')

    def test_the_wifi_serial_comes_from_the_phones_own_key_before_any_node(self):
        found = rows(page(fields={**FIELDS, 'wifi_serial': '62532703AD'}))
        self.assertEqual(found['wifi_serial']['state'], 'read')
        self.assertEqual(found['wifi_serial']['value'], '62532703AD')
        self.assertEqual(found['wifi_serial']['note'], 'lockdown/WirelessBoardSerialNumber')

    def test_the_board_serial_falls_back_to_the_lockdown_answer(self):
        """MobileGestalt closed at 17.4; the phone still prints the board serial itself.

        The row answered "MobileGestalt is closed" over a value the global lockdown answer
        carries on the builds that print it, and the cache of values the phone has already
        given out carries on the others.
        """
        found = rows(page(parts={}, fields={**FIELDS, 'mlb_serial': 'F3Y03660MK4P5577'}))
        self.assertEqual(found['board_serial']['state'], 'read')
        self.assertEqual(found['board_serial']['value'], 'F3Y03660MK4P5577')
        self.assertEqual(found['board_serial']['note'], 'lockdown/MLBSerialNumber')

    def test_the_parts_read_still_wins_when_it_answered(self):
        found = rows(page(fields={**FIELDS, 'mlb_serial': 'F3Y00000MK4P0000'}))
        self.assertEqual(found['board_serial']['value'], PARTS['board'])

    def test_with_no_board_serial_anywhere_the_row_still_says_where_it_lives(self):
        found = rows(page(parts={}))
        self.assertEqual(found['board_serial']['state'], 'refused')
        self.assertEqual(found['board_serial']['reason'], 'mg_closed')


class TheModeGate(unittest.TestCase):
    """A phone that is not booted: every row says the mode it needs, and none reads as a fault.

    Recovery and DFU have no lockdown, so not one row of this page can be answered there. The
    page keeps every row and its label - so the technician sees what he will get back when the
    phone boots - and each row says it is not available in the current mode. "The phone did not
    report this" and "the phone is not in a mode that can report it" are different sentences,
    and only the second one is true here.
    """

    def not_booted(self, mode='recovery'):
        return details.build(fields={}, mode=mode)

    def test_every_row_keeps_its_place_and_its_label(self):
        booted, unread = page(), self.not_booted()
        self.assertEqual([group['id'] for group in booted['groups']],
                         [group['id'] for group in unread['groups']])
        self.assertEqual([[row['key'] for row in group['rows']] for group in booted['groups']],
                         [[row['key'] for row in group['rows']] for group in unread['groups']])
        self.assertEqual([[row['label'] for row in group['rows']] for group in booted['groups']],
                         [[row['label'] for row in group['rows']] for group in unread['groups']])

    def test_no_row_reads_as_a_missing_value_or_a_failed_read(self):
        for group in self.not_booted('dfu')['groups']:
            for row in group['rows']:
                self.assertEqual(row['state'], 'refused', row['key'])
                self.assertEqual(row['reason'], 'not_in_mode', row['key'])
                self.assertEqual(row['value'], '', row['key'])

    def test_the_sentence_is_the_mode_and_it_is_in_the_catalogue(self):
        built = self.not_booted()
        for group in built['groups']:
            for row in group['rows']:
                self.assertEqual(built['reasons'][row['reason']], details.REASONS['not_in_mode'])
                self.assertIn(built['reasons'][row['reason']], CATALOG)

    def test_nothing_is_counted_as_read(self):
        self.assertEqual(self.not_booted()['counts']['read'], 0)

    def test_the_page_does_not_ask_the_phone_at_all_when_it_is_not_booted(self):
        import app as A
        asked = []
        original = A.x.device_details

        def refuse(root):
            asked.append(root)
            raise AssertionError('the details page read the phone in a mode that cannot answer')

        A.x.device_details = refuse
        try:
            studio = A.Studio()
            studio._watch = {'mode': 'recovery'}
            built = studio.details_page()
        finally:
            A.x.device_details = original
        self.assertEqual(asked, [])
        self.assertEqual({row['reason'] for group in built['groups'] for row in group['rows']},
                         {'not_in_mode'})
