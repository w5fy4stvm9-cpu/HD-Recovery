"""The model pick-list: what it offers, what it refuses, and what it never invents."""
import json
import tempfile
import unittest
from pathlib import Path

import models as m

DATA = {'models': [
    {'tier': 1, 'model': 'iPhone XR', 'board': 'N841AP', 'model_number': 'A1984',
     'chip': 'A12', 'cpid': '0x8020', 'ibss': 'iBSS.n841.RELEASE.im4p', 'diag': 'diag.n841.im4p',
     'warning': 'diag image is the XS family image'},
    {'tier': 2, 'model': 'iPad Pro 11 inch (1st gen)', 'board': 'D321AP', 'model_number': 'A1980',
     'chip': 'A12X', 'cpid': '0x8027', 'ibss': '', 'diag': '', 'warning': ''},
]}

# Two rows and one caveat in the shape the kit publishes: the columns and the `A` reference.
DOC = """
## Tier 1: full path, 11 models

| Model | Board and model number | Caveat |
|---|---|---|
| iPhone XR | `N841AP` · iPhone11,8 | A |
| iPad (9th generation) | `J181AP` / `J182AP` · iPad12,1 / iPad12,2 | |

**A, iPhone XR.** The diag image is the XS family image.

## Tier 2: pwn only, 4 families across 12 model numbers

| Model | Model numbers | Chip |
|---|---|---|
| iPad Pro 11-inch (1st generation) | iPad8,1 to iPad8,4 | t8027, CPID `0x8027` |

## Tier 3: not covered

| Family | What is not covered | Why |
|---|---|---|
| iPhone | everything else | outside the target chips |
"""


class TestTheDataFile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, payload):
        p = self.dir / 'supported-models.json'
        p.write_text(json.dumps(payload), encoding='utf-8')
        return p

    def test_a_missing_file_is_said_out_loud_and_offers_nothing(self):
        result = m.load(self.dir / 'nothing.json')
        self.assertFalse(result['ok'])
        self.assertEqual('missing', result['error'])
        self.assertEqual([], result['models'])

    def test_a_file_that_is_not_json_offers_nothing(self):
        p = self.dir / 'supported-models.json'
        p.write_text('{not json', encoding='utf-8')
        self.assertEqual('unreadable', m.load(p)['error'])

    def test_a_tier_one_row_resolves_to_its_board_chip_and_files(self):
        result = m.load(self.write(DATA))
        row = m.resolve(result, 'iPhone XR|N841AP')
        self.assertTrue(row['selectable'])
        self.assertEqual('A12', row['chip'])
        self.assertEqual('iBSS.n841.RELEASE.im4p', row['bootchain'][0]['ibss'])
        self.assertEqual('diag.n841.im4p', row['bootchain'][0]['diag'])

    def test_a_tier_two_row_is_listed_but_not_selectable(self):
        result = m.load(self.write(DATA))
        row = m.resolve(result, 'iPad Pro 11 inch (1st gen)|D321AP')
        self.assertFalse(row['selectable'])
        self.assertEqual('pwn-only', row['reason'])
        self.assertEqual('pwn-only', m.choose(result, row['key'])['error'])

    def test_a_tier_one_row_with_no_board_cannot_be_chosen(self):
        p = self.write({'models': [{'tier': 1, 'model': 'iPhone 11', 'ibss': 'iBSS.n104.im4p'}]})
        row = m.resolve(m.load(p), 'iPhone 11|#0')
        self.assertFalse(row['selectable'])
        self.assertEqual('no-board', row['reason'])

    def test_a_tier_one_row_with_a_file_missing_says_which_file(self):
        p = self.write({'models': [{'tier': 1, 'model': 'iPhone 11', 'board': 'N104AP',
                                    'ibss': 'iBSS.n104.im4p'}]})
        row = m.resolve(m.load(p), 'iPhone 11|N104AP')
        self.assertFalse(row['selectable'])
        self.assertEqual(['N104AP'], row['files_missing'])
        self.assertEqual('files-missing', row['reason'])

    def test_a_model_that_is_not_in_the_list_cannot_be_chosen_by_its_nearest_name(self):
        result = m.load(self.write(DATA))
        self.assertIsNone(m.resolve(result, 'iPhone XS'))
        self.assertEqual('unknown-model', m.choose(result, 'iPhone XS')['error'])

    def test_a_row_with_no_model_name_is_dropped_rather_than_shown_blank(self):
        p = self.write({'models': [{'tier': 1, 'board': 'N841AP'}]})
        self.assertEqual([], m.load(p)['models'])

    def test_a_duplicate_key_marks_the_second_row_instead_of_hiding_the_collision(self):
        p = self.write({'models': [dict(DATA['models'][0]), dict(DATA['models'][0])]})
        rows = m.load(p)['models']
        self.assertTrue(rows[0]['selectable'])
        self.assertFalse(rows[1]['selectable'])
        self.assertEqual('duplicate', rows[1]['reason'])

    def test_the_counts_come_from_the_file_not_from_a_constant(self):
        self.assertEqual({'1': 1, '2': 1}, m.load(self.write(DATA))['tier_counts'])

    def test_the_file_is_read_from_the_app_data_folder(self):
        self.assertEqual(Path('/data') / 'supported-models.json', m.path('/data'))


class TestTheDocument(unittest.TestCase):
    def test_the_two_tables_are_read_with_their_tiers(self):
        result = m.parse_document(DOC)
        self.assertEqual({'1': 2, '2': 1}, result['tier_counts'])

    def test_a_model_with_two_boards_keeps_both(self):
        row = m.resolve(m.parse_document(DOC), 'iPad (9th generation)|J181AP/J182AP')
        self.assertEqual(['J181AP', 'J182AP'], row['boards'])
        self.assertEqual(['iPad12,1', 'iPad12,2'], row['model_numbers'])

    def test_the_caveat_letter_is_resolved_to_the_note_under_the_table(self):
        row = m.resolve(m.parse_document(DOC), 'iPhone XR|N841AP')
        self.assertEqual('A', row['warnings'][0]['code'])
        self.assertIn('XS family image', row['warnings'][0]['text'])

    def test_a_document_row_is_selectable_and_says_the_list_carries_no_file_names(self):
        row = m.resolve(m.parse_document(DOC), 'iPhone XR|N841AP')
        self.assertTrue(row['selectable'])
        self.assertEqual('files-not-in-list', row['reason'])
        self.assertFalse(row['carries_files'])

    def test_the_tier_three_table_is_not_offered_at_all(self):
        models = m.parse_document(DOC)['models']
        self.assertFalse([row for row in models if 'everything else' in row['model']])
        self.assertEqual(3, len(models))

    def test_the_chip_and_cpid_of_a_tier_two_row_are_kept_as_published(self):
        row = m.resolve(m.parse_document(DOC), 'iPad Pro 11-inch (1st generation)|#2')
        self.assertEqual('t8027, CPID `0x8027`', row['chip'])
        self.assertEqual('0x8027', row['cpid'])
        self.assertEqual('iPad8,1 to iPad8,4', row['model_numbers_text'])

    def test_the_data_file_wins_over_the_document_when_both_are_there(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'supported-models.json').write_text(json.dumps(DATA), encoding='utf-8')
            (Path(tmp) / 'supported-models.md').write_text(DOC, encoding='utf-8')
            result = m.load_any(tmp)
            self.assertEqual('data', result['kind'])
            self.assertEqual('iBSS.n841.RELEASE.im4p',
                             m.resolve(result, 'iPhone XR|N841AP')['bootchain'][0]['ibss'])

    def test_the_document_is_used_when_no_data_file_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'supported-models.md').write_text(DOC, encoding='utf-8')
            self.assertEqual('document', m.load_any(tmp)['kind'])

    def test_nothing_at_all_offers_nothing_at_all(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = m.load_any(tmp)
            self.assertFalse(result['ok'])
            self.assertEqual([], result['models'])


KIT = {'schema': 'ios-diag-bootkit.supported-models', 'schema_version': 1, 'bench_verified': False,
       'counts': {'tier1_models': 1, 'tier1_boards': 2, 'tier2_models': 1, 'tier2_model_numbers': 4},
       'tiers': [{'tier': 1, 'name': 'Full path', 'name_ar': 'المسار الكامل',
                  'meaning': 'both images', 'meaning_ar': 'الصورتين موجودين',
                  'can_promise': 'attempts, not proven', 'can_promise_ar': 'بيحاول، مش متأكد'}],
       'not_covered': 'everything else', 'not_covered_ar': 'الباقي كله',
       'models': [
           {'id': 'ipad-9', 'tier': 1, 'model': 'iPad (9th generation)',
            'boards': ['J181AP', 'J182AP'], 'model_numbers': ['iPad12,1', 'iPad12,2'],
            'chip': 't8030', 'cpid': 32800, 'bench_verified': False,
            'bootchain': [{'board': 'J181AP', 'soc': 't8030',
                           'ibss': 'resources/bootchain/t8030/J181AP/ibss.raw',
                           'diag': 'resources/bootchain/t8030/J181AP/diag.img4'},
                          {'board': 'J182AP', 'soc': 't8030',
                           'ibss': 'resources/bootchain/t8030/J182AP/ibss.raw',
                           'diag': 'resources/bootchain/t8030/J182AP/diag.img4'}],
            'warning_codes': ['C'],
            'warnings': [{'code': 'C', 'label': 'folders named after the iPad 7',
                          'label_ar': 'الفولدرات باسم iPad 7',
                          'text': 'The folders carry the iPad 7 board names.',
                          'text_ar': 'الفولدرات بأسماء بوردات iPad 7.',
                          'boards': ['J181AP', 'J182AP']}]},
           {'id': 'ipad-pro-11-1', 'tier': 2, 'model': 'iPad Pro 11-inch (1st generation)',
            'boards': [], 'model_numbers': ['iPad8,1', 'iPad8,2', 'iPad8,3', 'iPad8,4'],
            'chip': 't8027', 'cpid': 32807, 'bench_verified': False, 'bootchain': [],
            'warning_codes': ['T'],
            'warnings': [{'code': 'T', 'label': 'pwn only, no boot image',
                          'label_ar': 'pwn فقط، مفيش صورة إقلاع',
                          'text': 'Pwn only.', 'text_ar': 'pwn فقط.', 'boards': []}]},
       ]}


class TestTheKitData(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'supported-models.json'
        self.path.write_text(json.dumps(KIT, ensure_ascii=False), encoding='utf-8')
        self.result = m.load(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_each_board_carries_its_own_two_files(self):
        row = m.resolve(self.result, 'iPad (9th generation)|J181AP/J182AP')
        self.assertEqual(['J181AP', 'J182AP'], [b['board'] for b in row['bootchain']])
        self.assertEqual('resources/bootchain/t8030/J182AP/diag.img4', row['bootchain'][1]['diag'])

    def test_a_board_with_half_a_pair_makes_the_row_unselectable_and_names_the_board(self):
        broken = json.loads(json.dumps(KIT))
        broken['models'][0]['bootchain'][1]['diag'] = ''
        path = Path(self.tmp.name) / 'broken.json'
        path.write_text(json.dumps(broken), encoding='utf-8')
        row = m.resolve(m.load(path), 'iPad (9th generation)|J181AP/J182AP')
        self.assertFalse(row['selectable'])
        self.assertEqual(['J182AP'], row['files_missing'])
        self.assertEqual('files-missing', row['reason'])

    def test_the_arabic_warning_travels_beside_the_english(self):
        row = m.resolve(self.result, 'iPad (9th generation)|J181AP/J182AP')
        self.assertEqual('الفولدرات باسم iPad 7', row['warnings'][0]['label_ar'])
        self.assertEqual('الفولدرات بأسماء بوردات iPad 7.', row['warnings'][0]['text_ar'])

    def test_the_chip_id_is_kept_as_a_number_and_as_hex(self):
        row = m.resolve(self.result, 'iPad (9th generation)|J181AP/J182AP')
        self.assertEqual('32800', row['cpid'])
        self.assertEqual('0x8020', row['cpid_hex'])

    def test_the_tier_descriptions_and_counts_come_from_the_data(self):
        self.assertEqual('المسار الكامل', self.result['tiers_meta'][0]['name_ar'])
        self.assertEqual(2, self.result['counts']['tier1_boards'])
        self.assertEqual({'1': 1, '2': 1}, self.result['tier_counts'])
        self.assertEqual('الباقي كله', self.result['not_covered_ar'])

    def test_a_tier_two_row_with_no_boards_is_still_only_pwn(self):
        row = m.resolve(self.result, 'iPad Pro 11-inch (1st generation)|#1')
        self.assertFalse(row['selectable'])
        self.assertEqual('pwn-only', row['reason'])

    def test_nothing_in_the_data_is_marked_bench_verified(self):
        self.assertFalse(self.result['bench_verified'])


if __name__ == '__main__':
    unittest.main()
