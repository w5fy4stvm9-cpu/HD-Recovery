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

BATTERY = {'cycle_count': 132, 'cycle_count_pack': 125,
           'cycle_source': 'AppleSmartBattery.CycleCount',
           'design_capacity': 3254, 'full_charge_capacity': 3003, 'capacity_ratio': 92,
           'max_capacity_percent': 100}

PARTS = {'front_ir': '', 'battery': 'F8Y0095128LM6YMA6', 'display': 'LPT5N-2841',
         'board': 'F3Y03660MK4P5577'}


def page(**overrides):
    arguments = dict(fields=FIELDS, model_name='iPhone 12', chip='A14', battery=BATTERY,
                     parts=PARTS, udid='00008101-000A1B2C3D4E5F6G', nodes=NODES)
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
    def test_the_row_shows_the_count_it_always_showed_and_names_the_other_one(self):
        found = rows(page())['cycles']
        self.assertEqual(found['value'], '132')
        self.assertEqual(found['note'], details_note('Узел батареи'))
        self.assertEqual(found['fields']['pack'], 125)

    def test_one_counter_keeps_the_row_plain(self):
        found = rows(page(battery=dict(BATTERY, cycle_count_pack=132)))['cycles']
        self.assertEqual(found['value'], '132')
        self.assertNotIn('pack', found['fields'])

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


def details_note(prefix):
    for key in CATALOG:
        if key.startswith(prefix):
            return key
    raise AssertionError(prefix)


class TheEntryRows(unittest.TestCase):
    def test_a_row_that_was_read_names_the_entry_and_key(self):
        found = rows(page())
        self.assertEqual(found['storage_type']['value'], 'TLC')
        self.assertEqual(found['storage_type']['note'], 'ASPStorage/default-bits-per-cell')
        self.assertEqual(found['proximity']['note'],
                         'AppleH13CamIn/ProximitySensorSerialNumString')

    def test_a_row_no_entry_named_lists_the_entries_it_asked(self):
        found = rows(page())['ambient']
        self.assertEqual(found['state'], 'refused')
        self.assertEqual(found['reason'], 'not_in_nodes')
        self.assertEqual(found['note'], details.TRIED_NOTE)
        self.assertEqual(found['fields']['nodes'], 'AppleH13CamIn')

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
