"""Every answer the lookup gives is either a rule, a sourced row, or a refusal."""
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import i18n
import nand

DATA = json.loads((nand.DATA).read_text(encoding='utf-8'))


class TestTheRecordIsRederived(unittest.TestCase):
    def test_every_row_in_the_record_comes_back_from_its_code(self):
        for row in DATA['codes']:
            got = nand.lookup(row['code'])
            self.assertEqual(got['vendor'], row['vendor'], row['code'])
            if row.get('capacity_gb') is None:
                # A row that holds the part but no capacity is not an answer.
                self.assertEqual(got['status'], 'unresolved', row['code'])
                self.assertIsNone(got['capacity_gb'], row['code'])
                continue
            self.assertEqual(got['status'], 'resolved', row['code'])
            self.assertEqual(got['capacity_gb'], row['capacity_gb'], row['code'])

    def test_every_resolved_row_carries_its_source(self):
        for row in DATA['codes']:
            got = nand.lookup(row['code'])
            self.assertTrue(got['sources'], row['code'])
            self.assertTrue(got['confidence'], row['code'])


class TestOnePartUnderEverySpelling(unittest.TestCase):
    """A part has one row and answers under every spelling it is printed or written with."""

    def test_every_spelling_in_the_record_answers(self):
        for row in DATA['codes']:
            for alias in row.get('aliases') or []:
                got = nand.lookup(alias)
                self.assertTrue(got['sources'], alias)
                if row.get('capacity_gb') is None:
                    self.assertEqual(got['status'], 'unresolved', alias)
                    self.assertIsNone(got['capacity_gb'], alias)
                    continue
                self.assertEqual(got['status'], 'resolved', alias)
                self.assertEqual(got['capacity_gb'], row['capacity_gb'], alias)

    def test_an_alias_never_shadows_another_parts_own_number(self):
        own = {row['code'] for row in DATA['codes']}
        for row in DATA['codes']:
            for alias in row.get('aliases') or []:
                self.assertNotIn(alias, own, alias)

    def test_the_code_on_the_chip_answers_at_the_recorded_capacity(self):
        got = nand.lookup('SDSBFBG16')
        self.assertEqual(got['status'], 'resolved')
        self.assertEqual(got['capacity_gb'], 128)
        self.assertEqual(got['package'], 'BGA110 -S4E')

    def test_a_capacity_suffix_from_an_older_sheet_is_not_the_answer(self):
        # The sheet wrote this part as SDSBFBG16-192G. The owner settled it on 2026-12-19:
        # 128 GB, and the -192G is a suffix in the sheet, not a capacity on the chip.
        for code in ('SDSBFBG16-192G', 'SDSBFBGI6-192G'):
            got = nand.lookup(code)
            self.assertEqual(got['status'], 'resolved', code)
            self.assertEqual(got['capacity_gb'], 128, code)

    def test_a_bare_code_answers_from_the_full_markings_it_belongs_to(self):
        self.assertEqual(nand.lookup('TSB3227')['capacity_gb'], 128)
        self.assertEqual(nand.lookup('K6B2')['capacity_gb'], 1024)

    def test_a_merged_spelling_still_answers(self):
        for code, gb in (('THGBX4TOT8KLF0E', 128), ('THGVX1G8D4GLA0B', 32)):
            got = nand.lookup(code)
            self.assertEqual(got['status'], 'resolved', code)
            self.assertEqual(got['capacity_gb'], gb, code)

    def test_a_capacity_without_a_recorded_package_is_still_an_answer(self):
        got = nand.lookup('SDSFGJLKH')
        self.assertEqual(got['status'], 'resolved')
        self.assertEqual(got['capacity_gb'], 1024)
        self.assertEqual(got['package'], '')
        self.assertIsNone(got['fits'])


class TestHisDecisionsOf20261219(unittest.TestCase):
    """Each of these was a disagreement between the record and his sheet, and he settled it."""

    def test_k8b2_is_two_terabytes_and_the_2024_was_a_typo(self):
        self.assertEqual(nand.lookup('K8B2')['capacity_gb'], 2048)

    def test_a_combined_capacity_is_not_read_into_a_part(self):
        # GQ read 320 because a 256+64 combination had been written into the table; the part is 256.
        self.assertEqual(nand.lookup('HN3GQBT5CAX368')['capacity_gb'], 256)
        self.assertEqual(nand.lookup('HN3GQBA5CAX268')['capacity_gb'], 256)

    def test_tsb4228_is_192_and_tsb4227_is_the_128_part(self):
        self.assertEqual(nand.lookup('TSB4228')['capacity_gb'], 192)
        self.assertEqual(nand.lookup('TSB4227')['capacity_gb'], 128)

    def test_sdseegkh_is_an_s5e_part(self):
        self.assertEqual(nand.lookup('SDSEEGGKH')['package'], 'BGA110 -S5E')

    def test_i6_answers_as_an_alias_and_never_as_its_own_part(self):
        self.assertNotIn('SDSBFBGI6', {row['code'] for row in DATA['codes']})
        for code in ('SDSBFBGI6', 'SDSBFBGI6-192G'):
            got = nand.lookup(code)
            self.assertEqual(got['status'], 'resolved', code)
            self.assertEqual(got['capacity_gb'], 128, code)

    def test_a_blank_chip_code_answers_from_its_plain_part(self):
        for plain in ('H23QEG8I26ADQ', 'H23B8T85K7AFJ', 'H23BFG8127AED'):
            whole, blank = nand.lookup(plain), nand.lookup(plain + '-BC')
            self.assertEqual(whole['status'], 'resolved', plain)
            self.assertEqual(whole['capacity_gb'], blank['capacity_gb'], plain)
            self.assertEqual(whole['package'], blank['package'], plain)

    def test_the_part_that_had_no_package_answers_at_his_settled_capacity(self):
        # He settled it on 2026-12-19: the fifth character F is 64 GB in the H23 table, and the
        # sheet's programmer reading wins over a three-letter reading when the row is consistent.
        for code in ('H23BFG8127AEQ', 'H23BFG8127AEQ-BC'):
            got = nand.lookup(code)
            self.assertEqual(got['status'], 'resolved', code)
            self.assertEqual(got['capacity_gb'], 64, code)
            self.assertEqual(got['package'], 'BGA110 -S4E', code)

    def test_a_part_whose_capacity_is_not_established_says_so(self):
        got = nand.lookup('SDMVGJLKH')
        self.assertEqual(got['status'], 'unresolved')
        self.assertIsNone(got['capacity_gb'])
        self.assertIn('programmer', got['detail'])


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

    def test_a_code_from_the_video_is_no_longer_in_the_record(self):
        # He struck it on 2026-12-19: a twelve-character reading off a video frame is not a
        # documented marking. It is gone from the record, and what answers now is the device
        # code itself (5A4), which is what any K5A4 marking answers.
        self.assertNotIn('K5A4CF0085TA', {(row.get('code') or '') for row in DATA['unresolved']})
        got = nand.lookup('K5A4CF0085TA')
        self.assertEqual(got['capacity_source'], 'device_code')
        self.assertEqual(got['device_code'], '5A4')

    def test_the_misread_spelling_is_gone_and_the_real_one_answers_the_sheets_package(self):
        self.assertNotIn('K5A4V85947TA', {(row.get('code') or '') for row in DATA['unresolved']})
        got = nand.lookup('K5A4V95947TA')
        self.assertEqual(got['status'], 'resolved')
        self.assertEqual(got['capacity_gb'], 256)
        self.assertEqual(got['package'], 'BGA315 -S5E')

    def test_a_package_suffix_keeps_the_generation_it_belongs_to(self):
        # BGA315 -S5E must still be matched to the BGA315 generation, or the answer loses its
        # model list and the suffix would surface later as a conflict against A15/A16 boards.
        got = nand.lookup('K5A4V95947TA')
        self.assertTrue(got['fits'])
        self.assertTrue(got['fits']['models'])
        self.assertEqual(got['fits']['package'], 'BGA315 -S5E')

    def test_the_part_he_settled_at_128_is_an_answer_again(self):
        got = nand.lookup('SDMVGKLK2')
        self.assertEqual(got['status'], 'resolved')
        self.assertEqual(got['capacity_gb'], 128)
        self.assertEqual(got['package'], 'BGA315')

    def test_one_part_is_left_unestablished(self):
        # Counted, not asserted by name: every code the record still files as unresolved.
        left = []
        for row in DATA['unresolved']:
            code = (row.get('code') or '').strip()
            # The record also files prose in this list ("'G' as the 5th character"), so only a
            # part number is counted, the same rule the suggestion field uses.
            if not re.fullmatch(r'[0-9A-Z]{4,24}', code):
                continue
            if nand.lookup(code)['status'] == 'unresolved':
                left.append(code)
        self.assertEqual(left, ['SDMVGJLKH'])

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
        # K5A4V95947TA now has a row of its own, so only the other marking answers this way.
        got = nand.lookup('K5A4CF0985TA')
        self.assertEqual(got['status'], 'resolved')
        self.assertEqual(got['capacity_gb'], 256)
        self.assertEqual(got['capacity_source'], 'device_code')

    def test_the_package_and_models_belong_to_the_generation_not_the_chip(self):
        a = nand.lookup('K5A4RB6302CA12304')
        b = nand.lookup('K5A4CG1685')
        self.assertEqual(a['package'], b['package'])
        self.assertEqual(a['fits']['models'], b['fits']['models'])


class TestAMissingRecordIsNotAnAnswer(unittest.TestCase):
    """1.21.0 was published without the record, and every read answered with a traceback.

    The page showed `[Errno 2] No such file or directory: ..._MEI000020d42\data\
    nand_lookup.json`, which names a temporary folder a technician has never heard of and
    says nothing about what to do. The answer now says the installation is incomplete, in
    the language he chose, and gives the path it looked in.
    """

    def check(self, path):
        with patch.object(nand, 'DATA', Path(path)):
            return nand.lookup('SDMVGKLK8')

    def test_a_record_that_did_not_ship_says_so_with_its_path(self):
        got = self.check(Path(tempfile.gettempdir()) / 'hd-recovery-no-such-nand.json')
        self.assertEqual(got['status'], 'unavailable')
        self.assertIsNone(got['capacity_gb'])
        self.assertEqual(got['reason'], nand.MISSING_DATA)
        self.assertIn('hd-recovery-no-such-nand.json', got['missing_path'])

    def test_a_record_that_cannot_be_read_is_named_the_same_way(self):
        broken = Path(tempfile.mkdtemp()) / 'nand_lookup.json'
        broken.write_text('{ not json', encoding='utf-8')
        got = self.check(broken)
        self.assertEqual(got['status'], 'unavailable')
        self.assertEqual(got['missing_path'], str(broken))

    def test_the_sentence_he_sees_is_in_the_catalogue(self):
        # A reason outside translations.json reaches an Arabic page in Russian.
        self.assertIn(nand.MISSING_DATA, i18n.catalog().strings)
        gaps = [code for code in i18n.catalog().codes
                if code != i18n.catalog().source
                and not str(i18n.catalog().strings[nand.MISSING_DATA].get(code, '')).strip()]
        self.assertEqual(gaps, [], f'languages without the missing-record sentence: {gaps}')


class TestTheFieldSuggestsWhatTheRecordHolds(unittest.TestCase):
    """The field answers from the first character, so a part is recognised before it is read."""

    def test_a_prefix_comes_before_a_match_in_the_middle(self):
        prefix = nand.suggest('K5A4')
        middle = nand.suggest('RB6302')
        self.assertTrue(prefix and middle)
        self.assertTrue(prefix[0]['code'].startswith('K5A4'))
        self.assertIn('RB6302', middle[0]['code'])

    def test_every_suggestion_carries_what_tells_two_parts_apart(self):
        rows = nand.suggest('K5A4')
        self.assertTrue(rows)
        for row in rows:
            self.assertTrue(row['code'])
            self.assertIn('capacity_gb', row)
            self.assertIn('package', row)

    def test_a_confirmed_part_comes_before_one_the_record_only_lists(self):
        # The first row is the one a technician will take, so it is the one with an answer.
        rows = nand.suggest('K5A4')
        kinds = [row['kind'] for row in rows]
        self.assertIn('code', kinds)
        self.assertEqual(kinds, sorted(kinds, key=lambda kind: kind == 'unconfirmed'))

    def test_the_list_is_capped(self):
        self.assertLessEqual(len(nand.suggest('K', 8)), 8)
        self.assertLessEqual(len(nand.suggest('K', 500)), 20)

    def test_case_and_spaces_in_what_he_types_do_not_matter(self):
        self.assertEqual([row['code'] for row in nand.suggest('k5a4rb6')],
                         [row['code'] for row in nand.suggest('K5A4 RB6')])

    def test_nothing_typed_suggests_nothing(self):
        self.assertEqual(nand.suggest('   '), [])

    def test_nothing_is_offered_that_the_record_does_not_hold(self):
        known = {(row.get('code') or '').replace(' ', '').upper() for row in DATA['codes']}
        known |= {(row.get('code') or '').replace(' ', '').upper() for row in DATA['unresolved']}
        known |= {(row.get('apn') or '').upper() for row in (DATA.get('apple_apn_map') or {}).get('rows', [])}
        rows = nand.suggest('SDM') + nand.suggest('5A4') + nand.suggest('335S0')
        self.assertTrue(rows)
        for row in rows:
            self.assertIn(row['code'], known)

    def test_a_record_that_did_not_ship_suggests_nothing_instead_of_raising(self):
        with patch.object(nand, 'DATA', Path(tempfile.gettempdir()) / 'hd-recovery-no-such-nand.json'):
            nand._INDEX.clear()
            self.assertFalse(nand.available())
            self.assertEqual(nand.suggest('K5A4'), [])
        nand._INDEX.clear()
