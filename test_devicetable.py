"""The chip and board table comes from Apple, and a chip is never turned back into one model."""
import json
import unittest
from extensions import panic_analysis
import devicetable
import iboot
import panicsensors

IPS = '\n'.join([
    '{"bug_type":"210","os_version":"iPhone OS 17.4 (21E219)","product":"iPhone15,2","socId":"8120"}',
    json.dumps({'panicString': 'panic(cpu 2 caller 0xfffffff0288b4b14): SMC PANIC - ASSERTION FAILED: '
                'target/d73/target.cpp:245\nSMC BSC failure\nsensor array : 4194304'})])


class TestTable(unittest.TestCase):
    def test_the_table_is_apple_rows_with_their_provenance(self):
        rows = devicetable.rows()
        self.assertGreaterEqual(len(rows), 40)   # the older phones on his bench are in it too
        for row in rows:
            self.assertRegex(row['product_type'], r'^iPhone\d{1,2},\d{1,2}$')
            self.assertRegex(row['chip'], r'^0x[0-9A-Fa-f]{4}$')
            self.assertRegex(row['board'], r'^0x[0-9A-Fa-f]{2}$')
            # every row says which IPSW it came from and when it was read
            self.assertIn('updates.cdn-apple.com', row['ipsw_url'])
            self.assertTrue(row['build'])
            self.assertTrue(row['fetched_at'])
            # and the board name a panic string prints, from the same identities
            self.assertTrue(row['device_class'], row['product_type'])
            for name in row['device_class']:
                self.assertRegex(name, r'^[a-z]\d{2,3}[a-z]{0,3}ap$')
        self.assertTrue(devicetable.generated_at())

    def test_the_old_phones_are_in_the_table(self):
        for model in ('iPhone8,1', 'iPhone9,3', 'iPhone10,3', 'iPhone11,8', 'iPhone12,8'):
            self.assertIsNotNone(devicetable.by_product(model), model)

    def test_a_model_apple_has_not_read_is_not_guessed(self):
        self.assertIsNone(devicetable.by_product('iPhone99,9'))
        self.assertIsNone(devicetable.by_product(''))

    def test_one_chip_is_several_models_and_never_one(self):
        models = devicetable.by_chip('0x8120')
        self.assertEqual([row['product_type'] for row in models],
                         ['iPhone15,2', 'iPhone15,3', 'iPhone15,4', 'iPhone15,5'])
        self.assertEqual(devicetable.by_chip('8120'), models)
        self.assertEqual(devicetable.by_chip('0xFFFF'), [])


class TestBoardMap(unittest.TestCase):
    def test_a_board_a_panic_prints_finds_the_model_apple_puts_it_with(self):
        hits = devicetable.by_board('d73')
        self.assertEqual([row['product_type'] for row in hits], ['iPhone15,2'])
        self.assertEqual(hits[0]['device_class'], 'd73ap')
        self.assertIn('updates.cdn-apple.com', hits[0]['ipsw_url'])

    def test_the_suffix_apple_appends_does_not_matter(self):
        for name in ('d73', 'd73ap', 'D73AP', ' d73 '):
            self.assertEqual([row['product_type'] for row in devicetable.by_board(name)], ['iPhone15,2'], name)

    def test_a_board_apple_has_never_named_is_not_guessed(self):
        self.assertEqual(devicetable.by_board('zzz'), [])
        self.assertEqual(devicetable.by_board(''), [])

    def test_the_panic_carries_the_models_apple_puts_with_its_board(self):
        answer = panic_analysis('{"panicString":"SMC PANIC - ASSERTION FAILED: target/d73/target.cpp:245 sensor array : 0x40000"}')
        self.assertEqual(answer['board'], 'd73')
        self.assertEqual([row['product_type'] for row in answer['board_models']], ['iPhone15,2'])


class TestCaptureFacts(unittest.TestCase):
    def test_soc_id_and_board_come_out_of_the_report(self):
        answer = panic_analysis(IPS)
        self.assertEqual(answer['soc_id'], '0x8120')
        self.assertEqual(answer['board'], 'd73')

    def test_the_board_is_read_from_the_rel_name_when_the_path_is_absent(self):
        text = json.dumps({'panicString': 'SMC PANIC - ASSERTION FAILED: '
                           'AppleSMCFirmware-1136.0.54.0.1.d73.REL:12 sensor array : 0x40000'})
        self.assertEqual(panic_analysis(text)['board'], 'd73')

    def test_the_model_row_is_apple_and_says_so(self):
        device = panic_analysis(IPS)['device']
        self.assertEqual(device['product_type'], 'iPhone15,2')
        self.assertEqual(device['chip'], '0x8120')
        self.assertIn('updates.cdn-apple.com', device['ipsw_url'])

    def test_a_quoted_sensor_array_is_read(self):
        self.assertEqual(panicsensors.route('"sensor array":"0x400000"')['sensor'], [4194304])

    def test_a_decimal_code_is_the_same_code_as_its_hex(self):
        a = panicsensors.route('sensor array : 4194304')['sensor']
        b = panicsensors.route('sensor array : 0x400000')['sensor']
        self.assertEqual(a, b)

    def test_the_chip_is_carried_beside_the_answer_and_picks_no_series(self):
        answer = panicsensors.analyse('sensor array : 0x40000', '', '0x8120')
        self.assertEqual(answer['chip'], '0x8120')
        self.assertEqual(answer['series'], '')          # a chip is not a model


class TestIbootAgainstApple(unittest.TestCase):
    def test_8020_is_a12_only_according_to_apple(self):
        resolved = iboot.resolve_model('0x8020')
        # the whole XS / XR family carries this chip, and Apple's file names all four
        self.assertEqual(resolved['apple_models'], ['iPhone11,2', 'iPhone11,4', 'iPhone11,6', 'iPhone11,8'])
        self.assertEqual(resolved['chips'], ['A12'])
        # the sheet's contradicting reading is recorded as corrected, not shown as an equal
        self.assertIn('A14', {row['chip'] for row in resolved['corrected']})
        self.assertEqual(resolved['readings'], [])

    def test_a_capture_states_its_chip_with_soc_id(self):
        self.assertEqual(iboot.derive_model('{"socId":"8120"}'), '0x8120')
        self.assertEqual(iboot.derive_model('CPID:8015'), '0x8015')
        self.assertEqual(iboot.derive_model('nothing here'), '')


class TestChipNames(unittest.TestCase):
    """Every chip name names where it came from, and a name nobody can source stays empty."""

    def test_the_names_the_sheet_and_the_table_agree_on(self):
        for chip, name in (('0x8000', 'A9'), ('0x8003', 'A9'), ('0x8010', 'A10 Fusion'),
                           ('0x8015', 'A11'), ('0x8120', 'A16')):
            entry = devicetable.chip_name(chip)
            self.assertIsNotNone(entry, chip)
            self.assertEqual(entry['name'], name, chip)
            self.assertTrue(entry['confirmed'], chip)

    def test_a9_is_one_name_for_two_dies_and_each_says_which(self):
        samsung = devicetable.chip_name('0x8000')
        tsmc = devicetable.chip_name('0x8003')
        self.assertEqual(samsung['name'], tsmc['name'])
        self.assertIn('S8000', samsung['source'])
        self.assertIn('S8003', tsmc['source'])

    def test_every_name_carries_the_source_it_was_read_from(self):
        for chip, entry in devicetable.names().items():
            self.assertRegex(chip, r'^0x[0-9a-f]{4}$')
            self.assertTrue(entry.get('name'), chip)
            self.assertTrue(entry.get('source'), chip)
            # a published name says which public table published it
            if entry.get('confirmed'):
                self.assertIn('theapplewiki.com/wiki/CHIP', entry['source'], chip)

    def test_a_name_only_his_sheet_gives_is_not_entered_at_all(self):
        """His sheet calls 0x8160 'A20 Pro' and marks it Future; no public table names it."""
        self.assertIsNone(devicetable.chip_name('0x8160'))
        self.assertEqual(devicetable.by_product('iPhone19,2')['chip_name'], '')
        self.assertIsNone(devicetable.by_product('iPhone19,2')['chip_name_confirmed'])

    def test_a_tag_two_chips_share_keeps_both_names(self):
        self.assertEqual(devicetable.chip_name('0x8140')['name'], 'A18 / A18 Pro')
        self.assertEqual(devicetable.chip_name('0x8150')['name'], 'A19 / A19 Pro')

    def test_a_tag_no_source_names_stays_empty(self):
        self.assertIsNone(devicetable.chip_name('0x8999'))
        self.assertIsNone(devicetable.chip_name(''))
        self.assertEqual(devicetable.by_chip('0x8999'), [])

    def test_every_row_takes_its_name_from_the_name_file(self):
        for row in devicetable.rows():
            entry = devicetable.chip_name(row['chip'])
            self.assertEqual(row['chip_name'], entry['name'] if entry else '', row['product_type'])
            self.assertEqual(row['chip_name_source'], entry['source'] if entry else '', row['product_type'])
            self.assertEqual(row['chip_name_confirmed'], entry['confirmed'] if entry else None,
                             row['product_type'])

    def test_the_phones_on_his_bench_are_named(self):
        self.assertEqual(devicetable.by_product('iPhone8,1')['chip_name'], 'A9')
        self.assertEqual(devicetable.by_product('iPhone9,1')['chip_name'], 'A10 Fusion')
        self.assertEqual(devicetable.by_product('iPhone19,2')['chip_name'], '')

    def test_the_answer_carries_the_source_and_never_a_bare_name(self):
        resolved = iboot.resolve_model('0x8010')
        self.assertEqual(resolved['apple'][0]['chip_name'], 'A10 Fusion')
        self.assertIn('T8010', resolved['apple'][0]['chip_name_source'])
        self.assertTrue(resolved['apple'][0]['chip_name_confirmed'])
        unnamed = iboot.resolve_model('0x8160')
        self.assertEqual(unnamed['apple'][0]['chip_name'], '')
        self.assertIsNone(unnamed['apple'][0]['chip_name_confirmed'])

    def test_a_cpid_apple_has_no_model_for_still_carries_its_named_chip(self):
        resolved = iboot.resolve_model('0x8003')
        self.assertEqual(resolved['apple_models'], [])
        self.assertEqual(resolved['chip_name'], 'A9')
        self.assertIn('S8003', resolved['chip_name_source'])
        self.assertFalse(resolved.get('reason'))   # the name is an answer, not a gap


if __name__ == '__main__':
    unittest.main()
