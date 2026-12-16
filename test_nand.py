"""Every answer the lookup gives is either a rule, a sourced row, or a refusal."""
import json
import unittest

import nand

DATA = json.loads((nand.DATA).read_text(encoding='utf-8'))


class TestTheRecordIsRederived(unittest.TestCase):
    def test_every_row_in_the_record_comes_back_from_its_code(self):
        for row in DATA['codes']:
            got = nand.lookup(row['code'])
            self.assertEqual(got['status'], 'resolved', row['code'])
            self.assertEqual(got['capacity_gb'], row['capacity_gb'], row['code'])
            self.assertEqual(got['vendor'], row['vendor'], row['code'])

    def test_every_resolved_row_carries_its_source(self):
        for row in DATA['codes']:
            got = nand.lookup(row['code'])
            self.assertTrue(got['sources'], row['code'])
            self.assertTrue(got['confidence'], row['code'])


class TestOneFamilyIsNotAnother(unittest.TestCase):
    def test_a_device_code_is_read_in_its_own_family_only(self):
        # 5A4 is 256 GB in S5E and means nothing in S6E; 8A7 is the S6E code for 256 GB.
        self.assertEqual(nand.lookup('K5A4')['capacity_gb'], 256)
        self.assertEqual(nand.lookup('K5A4')['family'], 'kioxia_s5e_bics5_mcp')
        self.assertEqual(nand.lookup('K8A7')['capacity_gb'], 256)
        self.assertEqual(nand.lookup('K8A7')['family'], 'kioxia_s6e_bics8_mcp')

    def test_the_first_four_characters_answer_the_bench_question(self):
        got = nand.lookup('K5A4')
        self.assertEqual(got['capacity_source'], 'device_code_partial')
        self.assertEqual(got['device_code'], '5A4')


class TestNothingIsGuessed(unittest.TestCase):
    def test_a_code_shape_no_rule_covers_is_refused_with_the_reason(self):
        got = nand.lookup('XYZ12345')
        self.assertEqual(got['status'], 'unknown')
        self.assertIsNone(got['capacity_gb'])
        self.assertEqual(got['reason'], nand.NO_RULE)

    def test_a_table_family_refuses_a_row_it_does_not_hold(self):
        for code in ('TSB9999', 'KICM299'):
            got = nand.lookup(code)
            self.assertEqual(got['status'], 'unknown', code)
            self.assertIsNone(got['capacity_gb'], code)
            self.assertEqual(got['reason'], nand.NOT_IN_TABLE, code)

    def test_a_code_from_the_video_is_not_answered_as_if_verified(self):
        got = nand.lookup('K5A4CF0085TA')
        self.assertEqual(got['status'], 'unresolved')
        self.assertIsNone(got['capacity_gb'])
        self.assertEqual(got['would_be_gb'], 256)
        self.assertTrue(got['detail'])

    def test_an_empty_field_asks_for_a_code_rather_than_answering(self):
        got = nand.lookup('   ')
        self.assertEqual(got['status'], 'unknown')
        self.assertIsNone(got['capacity_gb'])


class TestTheApnBridge(unittest.TestCase):
    def test_an_apn_resolves_through_the_vendor_part_number(self):
        rows = (DATA.get('apple_apn_map') or {}).get('rows', [])
        self.assertTrue(rows)
        for apn in rows:
            got = nand.lookup(apn['apn'])
            self.assertEqual(got['status'], 'resolved', apn['apn'])
            self.assertEqual(got['capacity_gb'], apn['gb'], apn['apn'])
            self.assertEqual(got['capacity_source'], 'apn', apn['apn'])
            self.assertEqual(got['vendor_pn'], apn['vendor_pn'], apn['apn'])
            self.assertTrue(got['sources'], apn['apn'])

    def test_an_apn_not_in_the_map_is_refused(self):
        got = nand.lookup('335S09999')
        self.assertEqual(got['status'], 'unknown')
        self.assertIsNone(got['capacity_gb'])


class TestTheRejectedRuleStaysOut(unittest.TestCase):
    def test_samsung_is_read_at_the_fourth_character_not_the_seventh(self):
        # KLADG8VW = 128 GB and KLAEG8KW = 256 GB by their 4th character. The community
        # "7th letter" rule (V=128, K=256) is not in the tables and must not come back.
        self.assertEqual(nand.lookup('KLADG8VW')['capacity_gb'], 128)
        self.assertEqual(nand.lookup('KLAEG8KW')['capacity_gb'], 256)

    def test_the_legacy_hynix_fifth_character_has_no_g(self):
        self.assertNotIn('G', nand.H2_5TH)
        self.assertEqual(nand.H2_5TH.get('1'), 128)


class TestFittingIsNotAPromise(unittest.TestCase):
    def test_a_package_generation_is_reported_with_its_models_and_confidence(self):
        got = nand.lookup('K5A4RB6302CA12304')
        self.assertEqual(got['package'], 'BGA315')
        self.assertTrue(got['fits']['models'])
        self.assertTrue(got['fits']['confidence'])
        self.assertNotIn('guarantee', json.dumps(got['fits']).lower())


class TestTheBenchList(unittest.TestCase):
    def test_a_bare_device_code_lists_the_full_markings_that_carry_it(self):
        got = nand.lookup('K5A4')
        self.assertEqual(got['capacity_source'], 'device_code_partial')
        same = got.get('same') or []
        self.assertTrue(same)
        for row in same:
            self.assertEqual(row['status'], 'resolved')
            self.assertEqual(row['capacity_gb'], 256)
            self.assertTrue(row['sources'])

    def test_a_twelve_character_marking_is_read_by_its_device_code(self):
        for code in ('K5A4CF0985TA', 'K5A4V95947TA'):
            got = nand.lookup(code)
            self.assertEqual(got['status'], 'resolved', code)
            self.assertEqual(got['capacity_gb'], 256, code)
            self.assertEqual(got['capacity_source'], 'device_code', code)

    def test_the_package_and_models_belong_to_the_generation_not_the_chip(self):
        a = nand.lookup('K5A4RB6302CA12304')
        b = nand.lookup('K5A4CG1685')
        self.assertEqual(a['package'], b['package'])
        self.assertEqual(a['fits']['models'], b['fits']['models'])
