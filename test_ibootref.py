"""The reference lookup is checked against the dataset's own contract.

Every test here names the rule it protects, because these are the rules the
technician gave with the dataset, not preferences: decimal only, layer is part of
the key, every candidate shown, cases kept apart, a miss says so.
"""
import json
import tempfile
import unittest
from pathlib import Path

import ibootref



def dataset():
    return ibootref.data_path()


class Installed(unittest.TestCase):
    def test_the_dataset_is_installed_beside_the_tool(self):
        self.assertTrue(ibootref.available(), 'iboot_panic_reference.json is missing')
        data = ibootref.load()
        self.assertEqual(data['schema'], 'iboot-panic-reference/1')
        self.assertEqual(len(data['records']), 243)

    def test_counts_match_the_records(self):
        data = ibootref.load()
        kinds = {}
        for record in data['records']:
            kinds[record['kind']] = kinds.get(record['kind'], 0) + 1
        self.assertEqual(kinds, {'numeric': 140, 'signature': 98, 'case': 5})


class DecimalOnly(unittest.TestCase):
    def test_the_code_is_read_as_the_decimal_it_prints(self):
        # The literal the block prints: "iBoot Panic :: 34b4db11417aa37:411".
        self.assertEqual(ibootref.code_from_text('iBoot Panic :: 34b4db11417aa37:411'), 411)
        self.assertEqual(ibootref.code_from_text('iBoot Panic :224'), 224)
        self.assertEqual(ibootref.code_from_text('iBoot Panic : 0007'), 7)

    def test_a_hex_token_is_never_read_as_a_code(self):
        # Four HEX values in the source are arithmetically wrong, so a HEX token
        # is not a key at all.
        self.assertIsNone(ibootref.code_from_text('iBoot Panic :0x209'))
        self.assertIsNone(ibootref.code_from_text('code 0xE0'))

    def test_hex_is_derived_from_the_decimal_for_display(self):
        self.assertEqual(ibootref.hex_for_display(224), '0xE0')
        self.assertEqual(ibootref.hex_for_display(206), '0xCE')  # not the printed 0x209

    def test_a_non_decimal_argument_is_refused(self):
        with self.assertRaises(TypeError):
            ibootref.lookup('224')


class LayerIsPartOfTheKey(unittest.TestCase):
    def test_the_layer_is_classified_from_the_block_it_prints(self):
        self.assertEqual(ibootref.classify_layer('iBoot Panic :: d6d8:245'), 'iBoot')
        self.assertEqual(ibootref.classify_layer('SMC PANIC - ASSERTION FAILED'), 'SMC')
        self.assertEqual(ibootref.classify_layer('SOCD report detected'), 'SOCD')
        self.assertEqual(ibootref.classify_layer('panic(cpu 2 caller 0x1): x'), 'kernel')

    def test_a_block_with_no_marker_has_no_layer(self):
        # Not guessed: the caller is told the layer is unknown.
        self.assertIsNone(ibootref.classify_layer('some plain log text'))

    def test_224_in_the_iboot_layer_is_not_224_elsewhere(self):
        iboot = ibootref.lookup(224, layer='iBoot')
        self.assertEqual(iboot['status'], 'found')
        self.assertTrue(all(c['layer'] == 'iBoot' for c in iboot['candidates']))
        labels = [c['label'] for c in iboot['candidates']]
        self.assertIn('224 NAND ERROR', labels)
        self.assertIn('Power management / PMIC sequence failure', labels)
        # The DDR-training reading sits in another layer and must not appear here.
        self.assertNotIn('DDR deskew final check fail', labels)


class EveryMeaningIsShown(unittest.TestCase):
    def test_224_prints_every_candidate_with_its_layer_and_source(self):
        result = ibootref.lookup(224)
        self.assertTrue(result['conflict'])
        self.assertGreaterEqual(len(result['candidates']), 3)
        for candidate in result['candidates']:
            self.assertTrue(candidate['label'])
            self.assertTrue(candidate['layer'])
            self.assertTrue(candidate['source_file'])
        layers = {c['layer'] for c in result['candidates']}
        self.assertGreater(len(layers), 1, 'a bare code reaches more than one layer')

    def test_no_candidate_is_chosen_or_ranked_away(self):
        result = ibootref.lookup(224, layer='iBoot')
        # Both iBoot meanings are returned; the lookup does not pick the first.
        self.assertEqual(len(result['candidates']), 2)


class CasesAreNotCauses(unittest.TestCase):
    def test_the_model_bound_case_comes_back_apart_from_the_candidates(self):
        result = ibootref.lookup(224, layer='iBoot')
        case_labels = [c['label'] for c in result['cases']]
        self.assertTrue(any('224' in label for label in case_labels))
        self.assertTrue(all(c['kind'] == 'case' for c in result['cases']))
        for case in result['cases']:
            self.assertEqual(case['model'], 'iPhone 7')
            self.assertEqual(case['board'], 'd10ap')
            self.assertNotIn(case['id'], [c['id'] for c in result['candidates']])

    def test_a_case_alone_never_becomes_the_meaning(self):
        for code in range(0, 4000):
            result = ibootref.lookup(code)
            ids = {c['id'] for c in result['candidates']}
            for case in result['cases']:
                self.assertNotIn(case['id'], ids)


class StepsBelongToTheRecord(unittest.TestCase):
    def test_the_dataset_carries_steps_on_the_records_that_have_them(self):
        records = ibootref.load()['records']
        self.assertEqual(sum(1 for r in records if r.get('repair')), 92)
        self.assertEqual(sum(1 for r in records if not r.get('repair')), 151)

    def test_code_79_keeps_its_two_meanings_and_only_one_carries_steps(self):
        # The case the technician named: a NAND reading with no steps and a baseband
        # reading with baseband steps, on the same decimal code.
        result = ibootref.lookup(79, layer='iBoot')
        by_label = {c['label']: c for c in result['candidates']}
        nand = by_label['79 NAND ERROR']
        baseband = by_label['Baseband / Modem communication failure']
        self.assertIsNone(nand['steps'])
        self.assertTrue(baseband['steps'])
        self.assertIn('baseband', baseband['steps'].lower())
        # The step never appears on the sibling candidate.
        self.assertNotIn('baseband', (nand['steps'] or '').lower())

    def test_a_step_cites_the_cell_it_came_from(self):
        result = ibootref.lookup(79, layer='iBoot')
        baseband = [c for c in result['candidates'] if c['steps']][0]
        source = baseband['repair']['source']
        self.assertEqual(source['file'], 'iboot panic 15:16:17.xlsx')
        self.assertTrue(source['sheet'] and source['row'] and source['column'])
        self.assertEqual(baseband['repair']['kind'], 'diagnostic_and_repair_action')

    def test_a_candidate_without_steps_gets_no_generic_one(self):
        for candidate in ibootref.lookup(224)['candidates']:
            if candidate['repair'] is None:
                self.assertIsNone(candidate['steps'])


class AMissSaysSo(unittest.TestCase):
    def test_a_code_no_file_carries_is_not_in_reference(self):
        result = ibootref.lookup(987654)
        self.assertEqual(result['status'], 'not_in_reference')
        self.assertEqual(result['candidates'], [])
        self.assertEqual(result['cases'], [])
        self.assertIn(result['registry_note'], ('registry_has_no_entry', 'no_file_carries_it'))

    def test_a_code_the_registry_has_nothing_for_is_named_as_such(self):
        data = ibootref.load()
        self.assertTrue(data['codes_without_registry_entry'])
        # The list holds codes the registry sheet has no entry for; at least one of
        # them has no meaning record either, and that one must say which nothing it is.
        for code in data['codes_without_registry_entry'][:5]:
            result = ibootref.lookup(code)
            self.assertEqual(result['registry_note'], 'registry_has_no_entry')
        self.assertEqual(ibootref.lookup(987654)['registry_note'], 'no_file_carries_it')

    def test_there_is_no_nearest_match(self):
        near = ibootref.lookup(225)
        self.assertNotIn(225, [c.get('code_dec') for c in near['candidates']])


class NoReferenceInstalled(unittest.TestCase):
    def test_without_the_file_the_lookup_is_inert_and_says_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            absent = Path(tmp) / 'iboot_panic_reference.json'
            self.assertFalse(ibootref.available(absent))
            result = ibootref.lookup(224, layer='iBoot', path=absent)
            self.assertEqual(result['status'], 'no_reference_installed')
            self.assertEqual(result['candidates'], [])
            self.assertEqual(result['cases'], [])
            self.assertEqual(ibootref.rules_for('iBoot Panic :224', path=absent), [])

    def test_an_unknown_schema_is_refused_rather_than_half_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'iboot_panic_reference.json'
            path.write_text(json.dumps({'schema': 'something-else/9', 'records': []}), encoding='utf-8')
            with self.assertRaises(ibootref.NoReference):
                ibootref.load(path)


class Rules(unittest.TestCase):
    def test_a_rule_is_shown_only_when_its_trigger_is_in_the_block(self):
        # A rule is keyed by its trigger phrase, so it appears only when the block
        # carries that phrase verbatim.
        rule = ibootref.load()['rules'][0]
        found = ibootref.rules_for('log line: %s and more' % rule['trigger'])
        self.assertEqual([r['id'] for r in found], [rule['id']])
        self.assertEqual(ibootref.rules_for('nothing to match here'), [])

    def test_the_stage_map_answers_a_cpid_or_nothing(self):
        row = ibootref.banner_conflict('n104ap', '8015')
        self.assertIsNotNone(row)
        self.assertIn('A11', row['generation'])
        self.assertIsNone(ibootref.banner_conflict('n104ap', '9999'))


if __name__ == '__main__':
    unittest.main()
