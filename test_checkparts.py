"""The check-parts screen: the phone's serial, our own first sighting, and no factory guess."""
import unittest
from unittest import mock

import checkparts as cp
import iornodes

MG = {'PanelSerialNumber': 'G9N1042KKBPMRY1AD', 'BatterySerialNumber': 'F5D11530YVMQ4C09W',
      'RearFacingCameraModuleSerialNumber': 'DNB1046MXP6GH1HW3P',
      'FrontFacingCameraModuleSerialNumber': 'F0W10171RF1NDDP26',
      'MLBSerialNumber': 'F3X10260DTRPV1MC', 'WiFiAddress': '3c:2e:ff:11:22:33',
      'BluetoothAddress': '3c:2e:ff:11:22:34'}
LOCKDOWN = {'WiFiAddress': '3c:2e:ff:11:22:33', 'BluetoothAddress': '3c:2e:ff:11:22:34',
            'BasebandSerialNumber': 'C7K1023ABC', 'BasebandVersion': '3.60.02',
            'BasebandChipID': '50736', 'InternationalMobileEquipmentIdentity': '351232995714718',
            'SIMStatus': 'kCTSIMSupportSIMStatusReady',
            'IntegratedCircuitCardIdentity': '8921012345678901234'}


class TestTheRows(unittest.TestCase):
    def fields(self, record):
        return {row['part']: row for row in record['rows']}

    def test_the_nine_rows_are_in_the_reports_order(self):
        rows = [row['part'] for row in cp.build(MG, LOCKDOWN)['rows']]
        self.assertEqual(rows, ['display', 'battery', 'rear_camera', 'front_camera', 'main_board',
                                'modem', 'sim', 'wifi', 'bluetooth'])

    def test_every_reported_serial_names_the_path_it_came_from(self):
        fields = self.fields(cp.build(MG, LOCKDOWN))
        self.assertEqual('MobileGestalt/MLBSerialNumber', fields['main_board']['source'])
        self.assertEqual('lockdown/WiFiAddress', fields['wifi']['source'])
        self.assertEqual('lockdown/BasebandSerialNumber', fields['modem']['source'])

    def test_the_factory_column_says_where_the_value_lives_on_every_row(self):
        for row in cp.build(MG, LOCKDOWN)['rows']:
            self.assertEqual('not-on-phone', row['factory']['state'], row['part'])
            self.assertIn(row['factory']['where'], ('vendor-archive', 'nand-syscfg'))

    def test_the_main_board_names_the_nand_syscfg_as_where_its_factory_value_lives(self):
        self.assertEqual('nand-syscfg', self.fields(cp.build(MG, LOCKDOWN))['main_board']['factory']['where'])
        self.assertEqual('vendor-archive', self.fields(cp.build(MG, LOCKDOWN))['battery']['factory']['where'])

    def test_no_row_carries_a_verdict_word(self):
        text = str(cp.build(MG, LOCKDOWN)).lower()
        for word in ('msg', 'normal', 'original', 'genuine', 'replaced', 'match'):
            self.assertNotIn(word, text, word)

    def test_a_wifi_only_model_says_the_modem_and_sim_do_not_apply(self):
        lines = dict(LOCKDOWN, NoTelephonyCapabilty='true')
        fields = self.fields(cp.build(MG, lines))
        for part in ('modem', 'sim'):
            self.assertEqual('not-applicable', fields[part]['state'])
            self.assertEqual('wifi-only', fields[part]['extra']['note'])
            self.assertEqual('', fields[part]['value'])

    def test_a_missing_key_names_what_was_tried_and_is_not_a_zero(self):
        fields = self.fields(cp.build({}, {}))
        for part in ('display', 'battery', 'rear_camera', 'front_camera', 'main_board',
                     'modem', 'sim', 'wifi', 'bluetooth'):
            self.assertEqual('not-reported', fields[part]['state'], part)
            self.assertEqual('key-not-returned', fields[part]['reason'], part)
            self.assertTrue(fields[part]['extra']['tried'], part)
            self.assertEqual('', fields[part]['value'], part)

    def test_the_camera_rows_come_from_the_camera_node_by_position(self):
        nodes = {'cameras': {'Back': 'DNB1046MXP6GH1HW3P', 'Front': 'F0W10171RF1NDDP26'}}
        fields = self.fields(cp.build({}, {}, nodes))
        self.assertEqual('DNB1046MXP6GH1HW3P', fields['rear_camera']['value'])
        self.assertEqual('F0W10171RF1NDDP26', fields['front_camera']['value'])
        self.assertIn('BackCameraModuleSerialNumString', fields['rear_camera']['source'])


class TestFirstSeen(unittest.TestCase):
    def fields(self, history, values=None):
        return {row['part']: row for row in
                cp.build(MG if values is None else values, LOCKDOWN, None, history)['rows']}

    def test_a_phone_never_seen_here_says_there_is_no_record(self):
        self.assertEqual('no-record', self.fields({})['battery']['first']['state'])

    def test_the_first_sighting_carries_the_date(self):
        history = {'seen': '2026-12-01', 'last': '2026-12-10', 'serials': {}}
        first = self.fields(history)['battery']['first']
        self.assertEqual('first', first['state'])
        self.assertEqual('2026-12-10', first['when'])

    def test_an_unchanged_serial_says_same_with_the_date(self):
        history = {'seen': '2026-12-01', 'last': '2026-12-10',
                   'serials': {'battery': MG['BatterySerialNumber']}}
        first = self.fields(history)['battery']['first']
        self.assertEqual('same', first['state'])
        self.assertEqual('2026-12-10', first['when'])

    def test_a_changed_serial_prints_what_it_was_before(self):
        history = {'seen': '2026-12-01', 'last': '2026-12-10', 'serials': {'battery': 'OLD123'}}
        first = self.fields(history)['battery']['first']
        self.assertEqual('changed', first['state'])
        self.assertEqual('OLD123', first['before'])

    def test_a_part_not_reported_now_keeps_the_earlier_serial(self):
        history = {'seen': '2026-12-01', 'last': '2026-12-10', 'serials': {'battery': 'OLD123'}}
        fields = self.fields(history, values={})
        self.assertEqual('not-reported-now', fields['battery']['first']['state'])
        self.assertEqual('OLD123', fields['battery']['first']['before'])


class TestTheRawTable(unittest.TestCase):
    def raw(self, values=MG, lines=LOCKDOWN, nodes=None):
        return cp.build(values, lines, nodes)['raw']

    def test_only_the_rows_that_returned_a_string_are_listed(self):
        raw = self.raw(values={}, lines={})
        self.assertEqual([], raw)

    def test_every_read_row_appears_with_the_key_it_came_from(self):
        raw = self.raw()
        keys = [item['key'] for item in raw]
        self.assertIn('MLBSerialNumber', keys)
        self.assertIn('WiFiAddress', keys)
        self.assertEqual('MobileGestalt/MLBSerialNumber',
                         [item['source'] for item in raw if item['key'] == 'MLBSerialNumber'][0])

    def test_the_cellular_row_lists_every_key_it_answered_not_just_the_first(self):
        raw = self.raw()
        keys = [item['key'] for item in raw]
        for key in ('BasebandSerialNumber', 'BasebandVersion', 'BasebandChipID',
                    'InternationalMobileEquipmentIdentity', 'SIMStatus',
                    'IntegratedCircuitCardIdentity'):
            self.assertIn(key, keys)

    def test_the_index_is_hex_and_runs_in_order(self):
        raw = self.raw()
        self.assertEqual(['%02X' % i for i in range(len(raw))], [item['index'] for item in raw])

    def test_the_table_is_the_strings_the_phone_returned_not_a_register_dump(self):
        for item in self.raw():
            self.assertEqual({'index', 'key', 'value', 'source'}, set(item))

    def test_a_value_is_never_invented_for_a_row_that_did_not_answer(self):
        raw = self.raw(values={}, lines={'SIMStatus': 'kCTSIMSupportSIMStatusReady'})
        self.assertEqual(['SIMStatus'], [item['key'] for item in raw])


class TestRecordGathersTheSources(unittest.TestCase):
    def test_record_reads_mobilegestalt_lockdown_and_the_nodes(self):
        with mock.patch('extensions.part_serials', lambda root: ('udid', {'state': 'reported', 'values': MG})), \
                mock.patch.object(cp.radiosrecord, 'info', lambda root: {'rc': 0, 'text':
                                  'WiFiAddress: 3c:2e:ff:11:22:33\nBasebandSerialNumber: C7K1023ABC\n'}), \
                mock.patch.object(iornodes, 'display', lambda root: {'state': 'reported', 'node': 'AppleCLCD2',
                                                                    'values': {'panel': 'PANEL1'}}), \
                mock.patch.object(iornodes, 'entry', lambda root, node: {'state': 'reported',
                                                                        'values': {'Serial': 'BATT1'}}), \
                mock.patch.object(iornodes, 'cameras', lambda root: {'state': 'reported',
                                                                    'values': {'Back': 'CAM1'}}):
            record = cp.record('/engine', history={'seen': '2026-12-01', 'last': '2026-12-10',
                                                   'serials': {}})
        fields = {row['part']: row for row in record['rows']}
        self.assertEqual('PANEL1', fields['display']['value'])
        self.assertEqual('BATT1', fields['battery']['value'])
        self.assertEqual('CAM1', fields['rear_camera']['value'])
        self.assertEqual('C7K1023ABC', fields['modem']['value'])


class TestReadOnly(unittest.TestCase):
    def test_the_module_has_no_write_path(self):
        with open(cp.__file__.replace('.pyc', '.py'), encoding='utf-8') as handle:
            source = handle.read()
        for word in ('WriteFile', 'write(', 'open(', 'send', 'erase'):
            self.assertNotIn(word, source, word)


if __name__ == '__main__':
    unittest.main()
