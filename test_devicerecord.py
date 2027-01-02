"""The device record: one local file, keyed by serial, and what it says when a phone comes back.

These tests build their own readings and their own file. Nothing here needs a phone: the record
is a function of the values the details read produces, and that is what it is given.
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import core as c
import devicerecord as r
import i18n

READING = {
    'name': 'iPhone Hamedo', 'product': 'iPhone13,2', 'version': '18.3.1', 'build': '22D72',
    'serial': 'DNPDD2620F00', 'ecid': '1234567890123456', 'model_number': 'MG6C4',
    'hardware': 'D53gAP', 'chip_id': '33025', 'board_id': '12', 'region': 'VC/A',
    'storage_total': '64000000000', 'wifi': '0E:56:C8:C0:03:09', 'bluetooth': '0E:56:C8:C0:03:0A',
    'imei': '353045112130650', 'imei2': '353045112130651', 'meid': '',
    'activation': 'Activated', 'locale': 'en_EG', 'timezone': 'Africa/Cairo',
}


class RecordBase(unittest.TestCase):
    def setUp(self):
        i18n.set_language('ru')
        self.tmp = tempfile.TemporaryDirectory()
        self.file = Path(self.tmp.name) / 'devices.json'

    def tearDown(self):
        self.tmp.cleanup()

    def read(self, **changes):
        values = dict(READING)
        for key, value in changes.items():
            values[key] = value
        return values

    def remember(self, when='2026-12-20 10:00', **changes):
        return r.remember(self.read(**changes), when=when, file_path=self.file)

    def store(self):
        return json.loads(self.file.read_text(encoding='utf-8'))


class TestTheFirstRead(RecordBase):
    def test_a_serial_with_no_record_is_a_first_read_and_not_a_warning(self):
        result = self.remember()
        self.assertEqual(result['state'], 'first')
        self.assertIn('первое чтение', result['sentence'])
        self.assertEqual(result['changes'], [])
        self.assertEqual(result['missing'], [])
        self.assertEqual(result['reads'], 1)
        self.assertTrue(self.file.is_file())

    def test_the_first_read_stores_what_it_read_and_when(self):
        self.remember()
        record = self.store()['devices']['DNPDD2620F00']
        self.assertEqual(record['first_seen'], '2026-12-20 10:00')
        self.assertEqual(record['last_seen'], '2026-12-20 10:00')
        self.assertEqual(record['reads'], 1)
        self.assertEqual(record['fields']['serial']['value'], 'DNPDD2620F00')
        self.assertEqual(record['fields']['serial']['at'], '2026-12-20 10:00')
        self.assertEqual(record['fields']['serial']['read'], 'ideviceinfo')

    def test_the_derived_name_says_it_came_from_the_table_not_from_the_phone(self):
        result = self.remember()
        record = self.store()['devices']['DNPDD2620F00']
        self.assertEqual(record['fields']['model_name']['read'], 'таблица приложения')
        self.assertTrue(record['fields']['model_name']['value'])
        self.assertEqual(result['state'], 'first')

    def test_a_read_without_a_serial_stores_nothing(self):
        result = self.remember(serial='')
        self.assertEqual(result['state'], 'no_serial')
        self.assertEqual(result['serial'], '')
        self.assertFalse(self.file.exists())
        self.assertIn('серийный номер', result['sentence'])


class TestTheSecondRead(RecordBase):
    def test_an_unchanged_phone_says_nothing_changed_and_moves_the_agreement(self):
        self.remember(when='2026-12-20 10:00')
        result = self.remember(when='2026-12-27 15:42')
        self.assertEqual(result['state'], 'same')
        self.assertEqual(result['changes'], [])
        self.assertIn('Ничего не изменилось', result['sentence'])
        self.assertIn('2026-12-20 10:00', result['sentence'])
        record = self.store()['devices']['DNPDD2620F00']
        self.assertEqual(record['last_agreed'], '2026-12-27 15:42')
        self.assertEqual(record['last_seen'], '2026-12-27 15:42')
        self.assertEqual(record['reads'], 2)

    def test_a_changed_field_names_the_old_value_its_date_and_the_new_one(self):
        self.remember(when='2026-12-20 10:00')
        result = self.remember(when='2026-12-27 15:42', model_number='MQ0G2')
        self.assertEqual(result['state'], 'changed')
        self.assertEqual(len(result['changes']), 1)
        change = result['changes'][0]
        self.assertEqual(change['field'], 'model_number')
        self.assertEqual(change['old'], 'MG6C4')
        self.assertEqual(change['new'], 'MQ0G2')
        self.assertEqual(change['old_at'], '2026-12-20 10:00')
        self.assertEqual(change['old_read'], 'ideviceinfo')
        self.assertIn('Номер модели', result['sentence'])

    def test_a_change_does_not_move_the_last_agreement(self):
        self.remember(when='2026-12-20 10:00')
        self.remember(when='2026-12-27 15:42', model_number='MQ0G2')
        record = self.store()['devices']['DNPDD2620F00']
        self.assertEqual(record['last_agreed'], '2026-12-20 10:00')
        self.assertEqual(record['fields']['model_number']['value'], 'MQ0G2')

    def test_the_change_is_kept_in_the_trail_with_its_date(self):
        self.remember(when='2026-12-20 10:00')
        self.remember(when='2026-12-27 15:42', model_number='MQ0G2')
        trail = self.store()['devices']['DNPDD2620F00']['history']
        self.assertEqual(len(trail), 1)
        self.assertEqual(trail[0]['at'], '2026-12-27 15:42')
        self.assertEqual(trail[0]['changes'][0]['old'], 'MG6C4')
        self.assertEqual(trail[0]['changes'][0]['new'], 'MQ0G2')

    def test_several_changes_are_counted_and_listed(self):
        self.remember(when='2026-12-20 10:00')
        result = self.remember(when='2026-12-27 15:42', product='iPhone18,3',
                               model_number='MG6C4', storage_total='256000000000')
        fields = {item['field'] for item in result['changes']}
        # The name is derived from the identifier, so it moves with it: three rows, two causes.
        self.assertEqual(fields, {'product', 'model_name', 'storage_total'})
        self.assertIn('3 из', result['sentence'])


class TestWhatIsNotAChange(RecordBase):
    def test_a_field_the_phone_did_not_answer_is_not_read_this_time_not_a_change(self):
        self.remember(when='2026-12-20 10:00')
        result = self.remember(when='2026-12-27 15:42', imei='')
        self.assertEqual(result['state'], 'same')
        self.assertEqual([item['field'] for item in result['missing']], ['imei'])
        self.assertIn('Не прочитано в этот раз', ' '.join(result['notes']))
        self.assertEqual(self.store()['devices']['DNPDD2620F00']['fields']['imei']['value'],
                         '353045112130650')

    def test_the_same_field_read_again_after_a_gap_is_not_a_change(self):
        self.remember(when='2026-12-20 10:00')
        self.remember(when='2026-12-27 15:42', imei='')
        result = self.remember(when='2026-12-27 16:10')
        self.assertEqual(result['state'], 'same')
        self.assertEqual(result['changes'], [])
        self.assertEqual(result['missing'], [])

    def test_a_field_the_record_never_had_appears_as_new_not_as_a_change(self):
        self.remember(when='2026-12-20 10:00', meid='')
        result = self.remember(when='2026-12-27 15:42', meid='35304511213065')
        self.assertEqual(result['state'], 'same')
        self.assertEqual([item['field'] for item in result['added']], ['meid'])
        self.assertIn('Появилось впервые', ' '.join(result['notes']))

    def test_storage_that_moved_by_a_few_megabytes_is_the_same_phone(self):
        self.remember(when='2026-12-20 10:00')
        result = self.remember(when='2026-12-27 15:42', storage_total='64010000000')
        self.assertEqual(result['state'], 'same')

    def test_storage_that_really_changed_is_a_change(self):
        self.remember(when='2026-12-20 10:00')
        result = self.remember(when='2026-12-27 15:42', storage_total='256000000000')
        self.assertEqual(result['state'], 'changed')
        self.assertEqual(result['changes'][0]['field'], 'storage_total')

    def test_a_version_change_is_marked_as_normal_and_a_board_change_is_not(self):
        self.remember(when='2026-12-20 10:00')
        software = self.remember(when='2026-12-27 15:42', version='19.0', build='23A341')
        self.assertTrue(all(item['normal'] for item in software['changes']))
        board = self.remember(when='2026-12-27 16:00', model_number='MQ0G2')
        self.assertFalse(board['changes'][0]['normal'])


class TestWhatItRefusesToSay(RecordBase):
    def test_there_is_no_score_and_no_verdict(self):
        self.remember(when='2026-12-20 10:00')
        result = self.remember(when='2026-12-27 15:42', product='iPhone18,3', model_number='MG6C4')
        self.assertNotIn('score', result)
        self.assertNotIn('verdict', result)
        text = ' '.join([result['sentence']] + result['notes'] +
                        [item.get('cause', '') for item in result['changes']]).casefold()
        for word in ('восстановлен', 'refurbished', 'подделка', 'оценка', 'балл'):
            self.assertNotIn(word, text)

    def test_every_change_lists_its_causes_instead_of_choosing_one(self):
        self.remember(when='2026-12-20 10:00')
        result = self.remember(when='2026-12-27 15:42', product='iPhone18,3',
                               model_number='MG6C4', imei='353045112130999')
        self.assertEqual(len(result['changes']), 3)
        for change in result['changes']:
            self.assertIn('причин', change['cause'])
            self.assertGreaterEqual(change['cause'].count(';'), 2)

    def test_the_board_check_compares_the_phone_with_the_app_table(self):
        same = r.checks({'product': 'iPhone13,2', 'hardware': 'D53gAP'})
        self.assertEqual(same[0]['state'], 'same')
        other = r.checks({'product': 'iPhone18,3', 'hardware': 'D53gAP'})
        self.assertEqual(other[0]['state'], 'differs')
        self.assertIn('V57AP', other[0]['text'])
        unknown = r.checks({'product': 'iPhone99,9', 'hardware': 'D53gAP'})
        self.assertEqual(unknown[0]['state'], 'no_row')

    def test_a_row_with_no_board_says_there_is_no_board_to_check(self):
        with patch.object(r.devicetable, 'by_product', return_value={'product_type': 'iPhone13,2'}):
            answer = r.checks({'product': 'iPhone13,2', 'hardware': 'D53gAP'})
        self.assertEqual(answer[0]['state'], 'no_row')
        self.assertIn('платы', answer[0]['text'])

    def test_a_reading_with_no_board_or_no_model_says_nothing_about_either(self):
        self.assertEqual(r.checks({'product': 'iPhone13,2', 'hardware': ''}), [])
        self.assertEqual(r.checks({}), [])


class TestTheList(RecordBase):
    def test_every_device_is_listed_newest_read_first(self):
        # Two phones, so the second needs its own ECID: the record matches on the ECID first
        # now, and a second read with the same one is the same phone, not a second entry.
        self.remember(when='2026-12-20 10:00')
        self.remember(when='2026-12-27 15:42', serial='F17ABCDEFGHI', ecid='9876543210987654')
        rows = r.listing(file_path=self.file)
        self.assertEqual(rows['count'], 2)
        self.assertEqual([row['serial'] for row in rows['rows']], ['F17ABCDEFGHI', 'DNPDD2620F00'])

    def test_the_search_finds_a_device_by_serial_model_name_or_model_number(self):
        self.remember(when='2026-12-20 10:00')
        for query in ('DNPDD', 'dnpdd', 'iPhone 12', 'MG6C4', '353045112130650'):
            found = r.listing(file_path=self.file, query=query)
            self.assertEqual(found['count'], 1, query)
            self.assertEqual(found['rows'][0]['serial'], 'DNPDD2620F00')

    def test_a_search_that_matches_nothing_answers_with_nothing(self):
        self.remember(when='2026-12-20 10:00')
        found = r.listing(file_path=self.file, query='iPhone 17')
        self.assertEqual(found['count'], 0)
        self.assertEqual(found['total'], 1)

    def test_an_empty_record_is_an_empty_list_and_not_an_error(self):
        found = r.listing(file_path=self.file)
        self.assertEqual(found, {'rows': [], 'count': 0, 'query': '', 'total': 0,
                                 'path': str(self.file)})


class TestForgetting(RecordBase):
    def test_one_device_can_be_removed_and_the_rest_stays(self):
        self.remember(when='2026-12-20 10:00')
        self.remember(when='2026-12-27 15:42', serial='F17ABCDEFGHI', ecid='9876543210987654')
        result = r.forget('DNPDD2620F00', file_path=self.file)
        self.assertTrue(result['removed'])
        self.assertEqual(result['total'], 1)
        self.assertEqual([row['serial'] for row in r.listing(file_path=self.file)['rows']],
                         ['F17ABCDEFGHI'])

    def test_removing_a_device_that_is_not_there_says_so(self):
        self.remember(when='2026-12-20 10:00')
        result = r.forget('NOPE', file_path=self.file)
        self.assertFalse(result['removed'])

    def test_clearing_removes_the_file_and_counts_what_was_in_it(self):
        self.remember(when='2026-12-20 10:00')
        self.remember(when='2026-12-27 15:42', serial='F17ABCDEFGHI', ecid='9876543210987654')
        result = r.clear(file_path=self.file)
        self.assertEqual(result['count'], 2)
        self.assertFalse(self.file.exists())

    def test_clearing_works_even_when_the_file_cannot_be_parsed(self):
        self.file.write_text('{not json', encoding='utf-8')
        result = r.clear(file_path=self.file)
        self.assertIsNone(result['count'])
        self.assertFalse(self.file.exists())


class TestTheFile(RecordBase):
    def test_the_record_lives_in_the_app_data_folder_by_default(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(c, 'DATA', Path(tmp)):
            self.assertEqual(r.path(), Path(tmp) / 'devices.json')
            result = r.remember(dict(READING), when='2026-12-20 10:00')
            self.assertTrue((Path(tmp) / 'devices.json').is_file())
            self.assertEqual(result['path'], str(Path(tmp) / 'devices.json'))

    def test_a_file_that_cannot_be_parsed_is_refused_and_left_alone(self):
        self.file.write_text('{not json', encoding='utf-8')
        with self.assertRaises(r.RecordError):
            r.remember(dict(READING), when='2026-12-20 10:00', file_path=self.file)
        self.assertEqual(self.file.read_text(encoding='utf-8'), '{not json')

    def test_a_file_with_the_wrong_shape_is_refused_too(self):
        self.file.write_text('{"devices": []}', encoding='utf-8')
        with self.assertRaises(r.RecordError):
            r.load(self.file)

    def test_saving_leaves_no_temporary_file_behind(self):
        self.remember(when='2026-12-20 10:00')
        leftovers = [item.name for item in self.file.parent.iterdir() if item.name != 'devices.json']
        self.assertEqual(leftovers, [])

    def test_a_hand_edited_entry_does_not_stop_a_read(self):
        self.file.write_text(json.dumps({'version': 1, 'devices': {
            'DNPDD2620F00': {'serial': 'DNPDD2620F00', 'fields': 'not-a-map', 'reads': 4}}}),
            encoding='utf-8')
        result = self.remember(when='2026-12-27 15:42')
        self.assertEqual(result['state'], 'first')
        self.assertEqual(result['reads'], 5)

    def test_an_entry_that_is_not_a_record_is_skipped_by_the_list(self):
        self.file.write_text(json.dumps({'version': 1, 'devices': {'X': 'nope'}}), encoding='utf-8')
        self.assertEqual(r.listing(file_path=self.file)['count'], 0)

    def test_nothing_here_leaves_the_computer(self):
        source = (c.BASE / 'devicerecord.py').read_text(encoding='utf-8')
        for name in ('urllib', 'socket', 'http', 'requests', 'telemetry', 'upload'):
            self.assertNotIn('import ' + name, source, name)
        self.assertNotIn('open(', source.replace('json.loads(', ''))


class TestTheTrailIsBounded(RecordBase):
    def test_the_trail_keeps_the_last_twenty_changes_only(self):
        self.remember(when='2026-12-01 10:00')
        for day in range(1, 26):
            self.remember(when='2026-12-%02d 10:00' % day, model_number='MQ0G%d' % day)
        trail = self.store()['devices']['DNPDD2620F00']['history']
        self.assertEqual(len(trail), r.HISTORY)
        self.assertEqual(trail[-1]['at'], '2026-12-25 10:00')


class TestThePartSerials(RecordBase):
    """The serials of the parts that move between phones are compared, not only stored.

    A phone whose NAND stayed put keeps its serial number through a board swap, so the serial
    is the one field that cannot show that repair. The board's, the wireless module's and the
    modem's own serials can, and the record keeps them beside the identity it already held.
    """

    PARTS = {'mlb_serial': 'F3Y03660MK4P5577', 'wifi_serial': '62532703AD',
             'battery_serial': 'F8Y0095128LM6YMA6', 'baseband_serial': 'EE16F6C9',
             'die_id': '3523153951724', 'udid': '00008101-000A1B2C3D4E5F6G',
             'iboot': 'iBoot-7459.140.15'}

    def test_the_identifiers_are_stored_with_the_read_that_produced_them(self):
        self.remember(**self.PARTS)
        fields = self.store()['devices']['DNPDD2620F00']['fields']
        for name, value in self.PARTS.items():
            self.assertEqual(fields[name]['value'], value, name)
            self.assertEqual(fields[name]['read'], 'ideviceinfo', name)
            self.assertEqual(fields[name]['at'], '2026-12-20 10:00', name)

    def test_a_swapped_board_under_the_same_serial_is_a_change_with_its_causes(self):
        self.remember(mlb_serial='F3Y03660MK4P5577')
        result = self.remember(when='2026-12-21 09:00', mlb_serial='F3Y11111MK4P0000')
        self.assertEqual(result['state'], 'changed')
        found = {item['field']: item for item in result['changes']}
        self.assertEqual(found['mlb_serial']['old'], 'F3Y03660MK4P5577')
        self.assertEqual(found['mlb_serial']['new'], 'F3Y11111MK4P0000')
        self.assertEqual(found['mlb_serial']['label'], 'Серийный номер платы')
        self.assertEqual(found['mlb_serial']['group'], 'board')
        self.assertFalse(found['mlb_serial']['normal'])
        self.assertIn('заменена деталь', found['mlb_serial']['cause'])

    def test_a_swapped_wireless_module_is_named_by_its_own_row(self):
        self.remember(wifi_serial='62532703AD')
        result = self.remember(when='2026-12-21 09:00', wifi_serial='62532703AE')
        self.assertEqual([item['field'] for item in result['changes']], ['wifi_serial'])

    def test_a_new_bootloader_version_is_a_software_change(self):
        self.remember(iboot='iBoot-7459.140.15')
        result = self.remember(when='2026-12-21 09:00', iboot='iBoot-8422.0.15')
        found = {item['field']: item for item in result['changes']}
        self.assertEqual(found['iboot']['group'], 'software')
        self.assertTrue(found['iboot']['normal'])

    def test_a_part_serial_the_phone_did_not_print_this_time_is_not_a_change(self):
        self.remember(wifi_serial='62532703AD')
        result = self.remember(when='2026-12-21 09:00')
        self.assertEqual(result['state'], 'same')
        self.assertEqual(result['changes'], [])
        self.assertEqual([item['field'] for item in result['missing']], ['wifi_serial'])

    def test_a_phone_read_before_these_fields_existed_gets_them_as_new_not_as_changes(self):
        # A record written by 1.27.0 carries none of these keys. The next read must not look
        # like a phone that changed its board, its module and its modem at once.
        self.remember()
        result = self.remember(when='2026-12-21 09:00', **self.PARTS)
        self.assertEqual(result['state'], 'same')
        self.assertEqual(result['changes'], [])
        self.assertEqual(sorted(item['field'] for item in result['added']), sorted(self.PARTS))


class TestTheMatch(RecordBase):
    """Which record a read belongs to: the ECID first, the serial second, and the banner between.

    Two real cases decide the design. A board swap carries the NAND, and the serial with it,
    onto a different chip, so the serial is the only thread back to the record. A SysCfg edit or
    an unlink leaves the board and the ECID in place and changes the serial, so the ECID is the
    only thread. Matching on either one alone breaks the other case, so both are tried.
    """

    SWAP = {'ecid': '1111111111111111', 'die_id': '3523153951724',
            'mlb_serial': 'F3Y03660MK4P5577', 'wifi_serial': '62532703AD'}
    DONOR = {'ecid': '2222222222222222', 'die_id': '9999999999999999',
             'mlb_serial': 'F3Y11111MK4P0000', 'wifi_serial': '62532703AE'}

    def test_a_board_swap_is_found_by_its_serial_and_the_chip_fields_are_the_change(self):
        self.remember(**self.SWAP)
        result = self.remember(when='2026-12-21 09:00', **self.DONOR)
        self.assertEqual(result['match']['how'], 'serial')
        self.assertEqual(result['state'], 'changed')
        fields = {item['field'] for item in result['changes']}
        for name in ('ecid', 'die_id', 'mlb_serial', 'wifi_serial'):
            self.assertIn(name, fields)
        self.assertNotIn('serial', fields)
        self.assertEqual(r.listing(file_path=self.file)['count'], 1)

    def test_a_rewritten_serial_is_found_by_its_ecid_and_the_serial_is_the_change(self):
        self.remember(serial='DNPDD2620F00', wifi_serial='62532703AD')
        result = self.remember(when='2026-12-21 09:00', serial='F17ABCDEFGHI',
                               wifi_serial='62532703AE')
        self.assertEqual(result['match']['how'], 'ecid')
        self.assertEqual(result['state'], 'changed')
        fields = {item['field'] for item in result['changes']}
        self.assertIn('serial', fields)
        self.assertIn('wifi_serial', fields)
        # Same phone, so it is one record and the record prints the serial it reads now.
        self.assertEqual(r.listing(file_path=self.file)['count'], 1)
        self.assertEqual(r.listing(file_path=self.file)['rows'][0]['serial'], 'F17ABCDEFGHI')

    def test_a_serial_match_with_another_ecid_says_so_and_judges_nothing(self):
        self.remember(**self.SWAP)
        result = self.remember(when='2026-12-21 09:00', **self.DONOR)
        catalogue = json.loads((c.BASE / 'translations.json').read_text(encoding='utf-8'))['strings']
        source = 'Совпадение по серийному номеру: ECID отличается от записанного ранее.'
        self.assertEqual(result['banner'], i18n.t(source))
        self.assertIn(source, catalogue)
        self.assertEqual(result['match']['ecid_recorded'], '1111111111111111')
        self.assertEqual(result['match']['ecid_now'], '2222222222222222')
        # A fact about the match, not a verdict about the phone.
        for word in ('поддел', 'замен', 'восстановлен'):
            self.assertNotIn(word, result['banner'])

    def test_two_reads_of_one_phone_are_not_a_match_at_all(self):
        first = self.remember(**self.SWAP)
        second = self.remember(when='2026-12-21 09:00', **self.SWAP)
        self.assertEqual(first['match']['how'], 'new')
        self.assertEqual(second['match']['how'], 'ecid')
        self.assertEqual(second['banner'], '')

    def test_a_file_written_before_the_matcher_is_read_without_loss(self):
        """1.27.0 keyed the dict by the serial and stored no ECID. Nothing is migrated or lost."""
        old = {'version': 1, 'devices': {'DNPDD2620F00': {
            'serial': 'DNPDD2620F00', 'first_seen': '2026-12-01 10:00',
            'last_seen': '2026-12-01 10:00', 'last_agreed': '2026-12-01 10:00', 'reads': 1,
            'history': [],
            'fields': {'serial': {'value': 'DNPDD2620F00', 'at': '2026-12-01 10:00',
                                  'read': 'ideviceinfo'},
                       'ecid': {'value': '1234567890123456', 'at': '2026-12-01 10:00',
                                'read': 'ideviceinfo'}}}}}
        self.file.write_text(json.dumps(old), encoding='utf-8')
        result = self.remember(when='2026-12-20 10:00')
        self.assertEqual(result['state'], 'same')
        self.assertEqual(result['match']['how'], 'ecid')
        store = self.store()
        self.assertEqual(list(store['devices']), ['DNPDD2620F00'])
        self.assertEqual(store['devices']['DNPDD2620F00']['reads'], 2)

    def test_two_phones_with_one_serial_are_two_records(self):
        """A duplicated serial: the second phone is stored under its ECID, and neither is lost."""
        self.remember(serial='DNPDD2620F00', ecid='1111111111111111')
        # The first record's serial is rewritten by its ECID match, which frees the key.
        self.remember(when='2026-12-21 09:00', serial='F17ABCDEFGHI', ecid='1111111111111111')
        second = self.remember(when='2026-12-22 09:00', serial='DNPDD2620F00',
                               ecid='2222222222222222')
        self.assertEqual(second['match']['how'], 'new')
        self.assertEqual(r.listing(file_path=self.file)['count'], 2)


class TestTheEcidBit(unittest.TestCase):
    """One bit of the ECID, seen on the bench: 0x000C51441A40001E in Normal mode against
    0x000E51441A40001E in Recovery, with the 48 bits below it identical.

    Two chips cannot share those 48 bits, so it is one chip and one bit. The record must not call
    that a board swap, must keep both forms with the read that printed each, and must still show
    a real swap - which is every other bit.
    """

    NORMAL = '3467052660555806'          # 0x000C51441A40001E, as ideviceinfo prints it
    RECOVERY = '000E51441A40001E'        # as irecovery prints it
    OTHER = '000C51441A40001F'           # one bit below the 49th: a different chip

    def setUp(self):
        i18n.set_language('ru')
        self.tmp = tempfile.TemporaryDirectory()
        self.file = Path(self.tmp.name) / 'devices.json'

    def tearDown(self):
        self.tmp.cleanup()

    def read(self, **changes):
        values = dict(READING)
        values.update(changes)
        return values

    def test_the_two_forms_of_one_chip_are_not_a_change_and_raise_no_banner(self):
        r.remember(self.read(ecid=self.NORMAL), when='2026-12-20 10:00', file_path=self.file)
        result = r.remember(self.read(ecid=self.NORMAL), when='2026-12-21 09:00',
                            file_path=self.file, confirmed_ecid=self.RECOVERY)
        self.assertEqual(result['state'], 'same')
        self.assertEqual(result['changes'], [])
        self.assertEqual(result['banner'], '')
        self.assertEqual(result['match']['how'], 'ecid')

    def test_the_record_keeps_the_bootroms_value_and_both_forms_with_their_sources(self):
        r.remember(self.read(ecid=self.NORMAL), when='2026-12-20 10:00', file_path=self.file)
        r.remember(self.read(ecid=self.NORMAL), when='2026-12-21 09:00', file_path=self.file,
                   confirmed_ecid=self.RECOVERY)
        record = json.loads(self.file.read_text(encoding='utf-8'))['devices']['DNPDD2620F00']
        self.assertEqual(record['fields']['ecid']['value'], self.RECOVERY)
        self.assertEqual(record['fields']['ecid']['read'], 'irecovery')
        seen = {item['value']: item['source'] for item in record['ecid_seen']}
        self.assertEqual(seen, {self.NORMAL: 'ideviceinfo', self.RECOVERY: 'irecovery'})

    def test_a_normal_read_after_the_bootroms_value_is_still_the_same_chip(self):
        r.remember(self.read(ecid=self.NORMAL), when='2026-12-20 10:00', file_path=self.file)
        r.remember(self.read(ecid=self.NORMAL), when='2026-12-21 09:00', file_path=self.file,
                   confirmed_ecid=self.RECOVERY)
        result = r.remember(self.read(ecid=self.NORMAL), when='2026-12-22 09:00',
                            file_path=self.file)
        self.assertEqual(result['state'], 'same')
        self.assertEqual(result['changes'], [])
        self.assertEqual(result['banner'], '')

    def test_a_chip_one_bit_lower_is_still_a_board_swap_and_still_shows(self):
        r.remember(self.read(ecid=self.NORMAL), when='2026-12-20 10:00', file_path=self.file)
        result = r.remember(self.read(ecid=self.OTHER), when='2026-12-21 09:00',
                            file_path=self.file)
        self.assertEqual(result['match']['how'], 'serial')
        self.assertEqual(result['state'], 'changed')
        self.assertIn('ecid', {item['field'] for item in result['changes']})
        self.assertTrue(result['banner'])

    def test_a_record_holding_the_hex_form_is_found_by_a_decimal_read(self):
        r.remember(self.read(ecid=self.NORMAL), when='2026-12-20 10:00', file_path=self.file)
        r.remember(self.read(ecid=self.NORMAL), when='2026-12-21 09:00', file_path=self.file,
                   confirmed_ecid=self.RECOVERY)
        # A different serial, so only the ECID can find it.
        result = r.remember(self.read(ecid=self.NORMAL, serial='F17ABCDEFGHI'),
                            when='2026-12-22 09:00', file_path=self.file)
        self.assertEqual(result['match']['how'], 'ecid')
        self.assertEqual(r.listing(file_path=self.file)['count'], 1)


class TheRecordInAnotherMode(unittest.TestCase):
    """The record is a comparison of Normal-mode readings, and it says so when it cannot be one."""

    def test_a_phone_that_is_not_booted_is_told_the_mode_instead_of_being_read(self):
        import app as A
        i18n.set_language('ru')
        studio = A.Studio()
        studio._watch = {'mode': 'dfu'}
        result = studio.device_record_check()
        self.assertFalse(result['ok'])
        self.assertEqual(result['mode'], 'dfu')
        # The sentence is a catalogue string, so it is translated like every other one: the
        # message is one of its languages, never a sentence written at the call site.
        catalogue = json.loads((c.BASE / 'translations.json').read_text(encoding='utf-8'))['strings']
        source = ('Недоступно в текущем режиме: записи сравниваются только на загруженном '
                  'телефоне.')
        self.assertIn(source, catalogue)
        self.assertIn(result['error'], set(catalogue[source].values()))


if __name__ == '__main__':
    unittest.main()


class TheBatteryAcrossVisits(RecordBase):
    """The gauge's counters are compared across visits; the live numbers are kept, not compared."""

    def test_a_cycle_count_that_moved_and_a_capacity_that_fell_are_changes_in_the_power_group(self):
        self.remember(cycle_count='412', design_capacity='2815', full_charge_capacity='2611')
        result = self.remember(when='2026-12-30 11:40', cycle_count='430', design_capacity='2815',
                               full_charge_capacity='2590')
        self.assertEqual(sorted(item['field'] for item in result['changes']),
                         ['cycle_count', 'full_charge_capacity'])
        for item in result['changes']:
            self.assertEqual(item['group'], 'power')
            # The record says what a change in this group can mean and never which one happened.
            self.assertIn('батарея', item['cause'])
        self.assertEqual(result['changes'][0]['old_text'], '412')

    def test_a_voltage_that_moved_is_stored_with_its_moment_and_never_called_a_change(self):
        self.remember(voltage_mv='4123', current_ma='1180', temperature_c='30.1')
        result = self.remember(when='2026-12-30 11:40', voltage_mv='4080', current_ma='900',
                               temperature_c='31.4')
        self.assertEqual(result['changes'], [])
        stored = self.store()['devices']['DNPDD2620F00']['fields']['voltage_mv']
        self.assertEqual(stored['value'], '4080')
        self.assertEqual(stored['at'], '2026-12-30 11:40')

    def test_the_charger_is_recorded_as_the_profile_it_negotiated(self):
        self.remember(adapter_watts='18', adapter_family='8')
        result = self.remember(when='2026-12-30 11:40', adapter_watts='5', adapter_family='4')
        self.assertEqual(sorted(item['field'] for item in result['changes']),
                         ['adapter_family', 'adapter_watts'])


class TheFieldsInTheirOrder(RecordBase):
    """A key every build prints and a key only some builds print are not the same kind of fact.

    Sorted together, a key a build simply does not print sits next to one that did, and the
    empty row reads as a part that changed. The version-dependent keys therefore sort into a
    block of their own, and the block is where the page says what it means.
    """

    def test_a_version_dependent_key_sorts_into_its_own_block(self):
        rows = r.order({'serial': {'value': 'DNPDD2620F00', 'at': '2026-12-20 10:00'},
                        'iboot': {'value': 'iBoot-11881.40.1', 'at': '2026-12-20 10:00'},
                        'version': {'value': '18.3.1', 'at': '2026-12-20 10:00'},
                        'mlb_serial': {'value': 'F8Y0095128LM6YMA6', 'at': '2026-12-20 10:00'}})
        names = [row['field'] for row in rows]
        blocks = [row['fixed'] for row in rows]
        # One block of fixed keys, then one block of version-dependent keys, never interleaved.
        self.assertEqual(blocks, sorted(blocks, reverse=True))
        first_build = blocks.index(False)
        self.assertTrue(all(not flag for flag in blocks[first_build:]))
        # The bootloader's version and the board's serial are the version-dependent ones, and
        # the iOS version beside them is not: it is in every build's answer.
        self.assertFalse(rows[names.index('iboot')]['fixed'])
        self.assertFalse(rows[names.index('mlb_serial')]['fixed'])
        self.assertTrue(rows[names.index('version')]['fixed'])
        self.assertTrue(rows[names.index('serial')]['fixed'])
        # The board serial sorts away from the fixed keys it would otherwise sit between.
        self.assertGreater(names.index('mlb_serial'), names.index('name'))

    def test_every_key_is_in_the_order_once_and_the_table_order_holds_inside_a_block(self):
        rows = r.order({})
        self.assertEqual([row['field'] for row in rows],
                         [field for field, _label, _group in r.FIELDS
                          if field not in r.VERSION_DEPENDENT] +
                         [field for field, _label, _group in r.FIELDS
                          if field in r.VERSION_DEPENDENT])
        self.assertEqual(len(rows), len(r.FIELDS))

    def test_a_device_with_no_readable_field_still_has_every_row_and_no_zero(self):
        result = r.remember({'serial': 'DNPDD2620F00'}, when='2026-12-20 10:00',
                            file_path=self.file)
        self.assertEqual(result['state'], 'first')
        self.assertEqual(result['fields'], 1)
        rows = result['order']
        self.assertEqual(len(rows), len(r.FIELDS))
        for row in rows:
            if row['field'] == 'serial':
                self.assertEqual(row['value'], 'DNPDD2620F00')
            else:
                # A field the phone did not answer is empty, never a zero and never a dash
                # carrying another reading's value.
                self.assertEqual(row['value'], '', row['field'])
                self.assertEqual(row['at'], '', row['field'])

    def test_a_version_dependent_key_that_did_not_come_back_is_not_read_as_a_changed_part(self):
        self.remember(iboot='iBoot-11881.40.1', mlb_serial='F8Y0095128LM6YMA6')
        result = self.remember(when='2026-12-30 11:40')
        self.assertEqual(result['changes'], [])
        names = [item['field'] for item in result['missing']]
        self.assertIn('iboot', names)
        self.assertIn('mlb_serial', names)
        for item in result['missing']:
            self.assertFalse(item['fixed'])
        note = ' '.join(result['notes'])
        self.assertIn('печатают не все сборки', note)
        self.assertIn('не значит, что деталь изменилась', note)

    def test_the_storage_row_prints_the_size_the_changes_table_prints(self):
        # The record keeps the raw byte count; the page reads it in gigabytes, in this table and
        # in the one above it, so the same phone is never two sizes on one screen.
        self.remember(storage_total='64000000000')
        rows = r.order(self.store()['devices']['DNPDD2620F00']['fields'])
        row = [item for item in rows if item['field'] == 'storage_total'][0]
        self.assertEqual(row['value'], '64.0 GB')

    def test_the_order_and_the_labels_are_catalogue_keys(self):
        catalogue = json.loads((c.BASE / 'translations.json').read_text(encoding='utf-8'))['strings']
        for row in r.order({}):
            self.assertIn(row['label'], catalogue, row['label'])


class TheSnapshotTheRecordKeeps(RecordBase):
    """Every read is kept as a snapshot: its moment, where it came from, and what it carried."""

    def test_two_readings_are_two_snapshots_each_with_its_own_moment(self):
        self.remember(when='2026-12-20 10:00', model_number='MG6C4')
        result = self.remember(when='2026-12-30 11:40', model_number='MG6C4')
        snapshots = self.store()['devices']['DNPDD2620F00']['snapshots']
        self.assertEqual([item['at'] for item in snapshots],
                         ['2026-12-20 10:00', '2026-12-30 11:40'])
        # The first snapshot keeps what that reading carried: the second one does not rewrite it.
        self.assertEqual(snapshots[0]['fields']['serial']['value'], 'DNPDD2620F00')
        self.assertEqual(snapshots[0]['fields']['serial']['at'], '2026-12-20 10:00')
        self.assertEqual(snapshots[1]['fields']['serial']['at'], '2026-12-30 11:40')
        self.assertEqual(result['snapshot_count'], 2)

    def test_the_snapshot_keeps_the_mode_and_the_source_of_the_read(self):
        r.remember(self.read(), when='2026-12-20 10:00', mode='booted', file_path=self.file)
        snapshot = self.store()['devices']['DNPDD2620F00']['snapshots'][0]
        self.assertEqual(snapshot['mode'], 'booted')
        self.assertEqual(snapshot['source'], 'ideviceinfo')

    def test_a_value_that_moved_is_kept_in_the_snapshot_it_was_read_in(self):
        self.remember(when='2026-12-20 10:00', model_number='MG6C4')
        self.remember(when='2026-12-30 11:40', model_number='MG6C5')
        snapshots = self.store()['devices']['DNPDD2620F00']['snapshots']
        self.assertEqual(snapshots[0]['fields']['model_number']['value'], 'MG6C4')
        self.assertEqual(snapshots[1]['fields']['model_number']['value'], 'MG6C5')

    def test_the_record_keeps_the_last_ten_readings_only(self):
        for day in range(1, 14):
            self.remember(when='2026-12-%02d 10:00' % day)
        snapshots = self.store()['devices']['DNPDD2620F00']['snapshots']
        self.assertEqual(len(snapshots), r.SNAPSHOTS)
        self.assertEqual(snapshots[-1]['at'], '2026-12-13 10:00')
        self.assertEqual(snapshots[0]['at'], '2026-12-04 10:00')

    def test_the_result_lists_the_snapshots_newest_first_with_what_each_held(self):
        self.remember(when='2026-12-20 10:00')
        result = self.remember(when='2026-12-30 11:40')
        self.assertEqual([item['at'] for item in result['snapshots']],
                         ['2026-12-30 11:40', '2026-12-20 10:00'])
        for item in result['snapshots']:
            self.assertEqual(item['fields'], result['fields'])
            self.assertEqual(item['source'], 'ideviceinfo')

    def test_the_snapshots_of_one_phone_are_asked_for_by_its_serial(self):
        self.remember(when='2026-12-20 10:00')
        self.remember(when='2026-12-30 11:40')
        got = r.snapshots('DNPDD2620F00', file_path=self.file)
        self.assertTrue(got['found'])
        self.assertEqual([item['at'] for item in got['snapshots']],
                         ['2026-12-30 11:40', '2026-12-20 10:00'])
        self.assertFalse(r.snapshots('NOTAPHONE', file_path=self.file)['found'])


class TheEnginesOwnComparison(RecordBase):
    """The record's comparison is a function of two readings, so any two of them can be compared."""

    def test_two_readings_that_differ_in_one_field_are_one_change(self):
        self.remember(when='2026-12-20 10:00', model_number='MG6C4')
        self.remember(when='2026-12-30 11:40', model_number='MG6C5')
        got = r.compare_snapshots('DNPDD2620F00', file_path=self.file)
        self.assertTrue(got['ok'])
        self.assertEqual(len(got['changes']), 1)
        change = got['changes'][0]
        self.assertEqual(change['field'], 'model_number')
        self.assertEqual(change['old'], 'MG6C4')
        self.assertEqual(change['new'], 'MG6C5')
        self.assertEqual(change['old_at'], '2026-12-20 10:00')
        self.assertTrue(change['fixed'])
        # The causes are listed, never one of them chosen, and there is no score anywhere.
        self.assertIn('Могло измениться', change['cause'])
        self.assertNotIn('score', got)
        self.assertNotIn('verdict', got)
        self.assertEqual(got['from']['at'], '2026-12-20 10:00')
        self.assertEqual(got['to']['at'], '2026-12-30 11:40')
        self.assertIn('Отличий: 1 из', got['sentence'])

    def test_the_pair_can_be_any_two_readings_the_record_kept(self):
        self.remember(when='2026-12-20 10:00', model_number='MG6C4')
        self.remember(when='2026-12-25 10:00', model_number='MG6C4')
        self.remember(when='2026-12-30 11:40', model_number='MG6C5')
        got = r.compare_snapshots('DNPDD2620F00', '2026-12-20 10:00', '2026-12-25 10:00',
                                  file_path=self.file)
        self.assertTrue(got['ok'])
        self.assertEqual(got['changes'], [])
        self.assertEqual(got['from']['at'], '2026-12-20 10:00')
        self.assertEqual(got['to']['at'], '2026-12-25 10:00')

    def test_a_field_only_one_reading_carried_is_named_and_not_counted_as_a_change(self):
        self.remember(when='2026-12-20 10:00')
        self.remember(when='2026-12-30 11:40', meid='35304511213065')
        got = r.compare_snapshots('DNPDD2620F00', file_path=self.file)
        self.assertEqual(got['changes'], [])
        self.assertIn('meid', [item['field'] for item in got['added']])

    def test_a_moment_number_is_not_compared(self):
        self.remember(when='2026-12-20 10:00', voltage_mv='4123', adapter_current_ma='1180')
        self.remember(when='2026-12-30 11:40', voltage_mv='4080', adapter_current_ma='900')
        got = r.compare_snapshots('DNPDD2620F00', file_path=self.file)
        self.assertEqual(got['changes'], [])

    def test_one_phone_with_one_reading_has_nothing_to_compare(self):
        self.remember(when='2026-12-20 10:00')
        got = r.compare_snapshots('DNPDD2620F00', file_path=self.file)
        self.assertFalse(got['ok'])
        self.assertEqual(got['changes'], [])
        self.assertIn('меньше двух снимков', got['sentence'])

    def test_a_snapshot_compared_with_itself_says_there_is_nothing_to_compare(self):
        self.remember(when='2026-12-20 10:00')
        self.remember(when='2026-12-30 11:40')
        got = r.compare_snapshots('DNPDD2620F00', '2026-12-30 11:40', '2026-12-30 11:40',
                                  file_path=self.file)
        self.assertFalse(got['ok'])
        self.assertIn('один и тот же снимок', got['sentence'])

    def test_the_engine_on_its_own_answers_the_same_way_without_a_file(self):
        older = {'serial': {'value': 'DNPDD2620F00', 'at': '2026-12-20 10:00', 'read': 'ideviceinfo'},
                 'model_number': {'value': 'MG6C4', 'at': '2026-12-20 10:00', 'read': 'ideviceinfo'}}
        newer = {'serial': {'value': 'DNPDD2620F00', 'at': '2026-12-30 11:40', 'read': 'ideviceinfo'},
                 'model_number': {'value': 'MG6C5', 'at': '2026-12-30 11:40', 'read': 'ideviceinfo'}}
        got = r.compare(older, newer)
        self.assertEqual([item['field'] for item in got['changes']], ['model_number'])
        self.assertEqual(got['compared'], 2)

    def test_the_engines_sentences_are_catalogue_keys(self):
        """Each answer is one catalogue sentence with its values filled in, never a literal."""
        catalogue = json.loads((c.BASE / 'translations.json').read_text(encoding='utf-8'))['strings']
        nothing = 'Сравнивать нечего: в записи меньше двух снимков этого телефона.'
        same = 'Это один и тот же снимок: сравнивать его с собой нечего.'
        pair = 'Два снимка одного телефона: {first} и {second}. Отличий: {k} из {n} полей.'
        for template in (nothing, same, pair):
            self.assertIn(template, catalogue)
        self.remember(when='2026-12-20 10:00')
        self.assertEqual(r.compare_snapshots('DNPDD2620F00', file_path=self.file)['sentence'], nothing)
        self.remember(when='2026-12-30 11:40')
        self.assertEqual(r.compare_snapshots('DNPDD2620F00', '2026-12-30 11:40', '2026-12-30 11:40',
                                             file_path=self.file)['sentence'], same)
        answered = r.compare_snapshots('DNPDD2620F00', file_path=self.file)['sentence']
        self.assertTrue(answered.startswith('Два снимка одного телефона: 2026-12-20 10:00 и '))
        self.assertIn('Отличий: 0 из ', answered)
        self.assertTrue(answered.endswith('полей.'))


class TheRecordInRecoveryToo(unittest.TestCase):
    """The gate refuses in every mode that is not a booted phone, and reads nothing first."""

    def test_recovery_is_refused_and_the_phone_is_never_read(self):
        import app as A
        i18n.set_language('ru')
        studio = A.Studio()
        studio._watch = {'mode': 'recovery'}
        called = []
        with patch.object(A.x, 'device_details', lambda *a, **k: called.append(1)):
            result = studio.device_record_check()
        self.assertFalse(result['ok'])
        self.assertEqual(result['mode'], 'recovery')
        self.assertEqual(called, [])

    def test_a_booted_phone_is_read_and_the_snapshots_come_back(self):
        import app as A
        i18n.set_language('ru')
        studio = A.Studio()
        studio._watch = {'mode': 'booted'}
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        studio._write = lambda *a, **k: None
        with patch.object(A.devicerecord, 'path', lambda *a, **k: Path(tmp.name) / 'devices.json'), \
                patch.object(A.x, 'device_details', lambda *a, **k: {'fields': dict(READING),
                                                                     'udid': 'u'}):
            first = studio.device_record_check()
            second = studio.device_record_check()
        self.assertTrue(first['ok'])
        self.assertTrue(second['ok'])
        self.assertEqual(second['result']['snapshot_count'], 2)
        self.assertEqual(len(second['result']['snapshots']), 2)
        self.assertEqual(second['result']['changes'], [])
        self.assertTrue(second['result']['order'])


class TheChargersOwnNumbers(RecordBase):
    """AdapterDetails is the charger's report, and a phone on battery has none of it."""

    def test_the_chargers_current_and_voltage_are_kept_with_their_moment_and_never_compared(self):
        self.remember(adapter_watts='20', adapter_current_ma='1180', adapter_voltage_mv='9000')
        result = self.remember(when='2026-12-30 11:40', adapter_watts='20',
                               adapter_current_ma='900', adapter_voltage_mv='9050')
        self.assertEqual(result['changes'], [])
        fields = self.store()['devices']['DNPDD2620F00']['fields']
        self.assertEqual(fields['adapter_current_ma']['value'], '900')
        self.assertEqual(fields['adapter_current_ma']['at'], '2026-12-30 11:40')
        self.assertEqual(fields['adapter_voltage_mv']['value'], '9050')

    def test_a_phone_on_battery_stores_no_charger_number_and_no_zero(self):
        self.remember(adapter_watts='20', adapter_current_ma='1180', adapter_voltage_mv='9000')
        result = self.remember(when='2026-12-30 11:40')
        # Nothing is written for a charger that is not there: no zero, and the old numbers keep
        # the moment they were read instead of being carried over as this reading's.
        fields = self.store()['devices']['DNPDD2620F00']['fields']
        self.assertEqual(fields['adapter_watts']['at'], '2026-12-20 10:00')
        self.assertEqual(fields['adapter_current_ma']['at'], '2026-12-20 10:00')
        for name in ('adapter_watts', 'adapter_family', 'adapter_current_ma', 'adapter_voltage_mv'):
            self.assertNotEqual(fields.get(name, {}).get('value'), '0', name)
        self.assertEqual(result['changes'], [])
        self.assertIn('adapter_watts', [item['field'] for item in result['missing']])
        self.assertIn('Не прочитано в этот раз', ' '.join(result['notes']))
