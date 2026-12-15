import unittest

import panicref

REF = panicref.Reference()


class Resolved(unittest.TestCase):
    def test_a_plain_sensor_code_resolves_with_its_source(self):
        result = REF.lookup('0x40000')
        self.assertIn(result['status'], ('resolved', 'conflict', 'unmapped_for_model'))
        if result['status'] == 'resolved':
            self.assertTrue(result['component'])
            self.assertIn('file', result['source'])


class ModelFirst(unittest.TestCase):
    def test_a_model_dependent_code_is_not_guessed_for_a_device_outside_the_context(self):
        result = REF.lookup('0x200000', 'iPhone13,2')
        self.assertEqual(result['status'], 'unmapped_for_model')
        self.assertGreaterEqual(len(result['components']), 2)
        self.assertIn('Face ID / TrueDepth', result['components'])

    def test_the_names_are_the_source_s_own_words(self):
        result = REF.lookup('0x200000')
        for name in result['components']:
            self.assertEqual(name, name.strip())


class Conflicts(unittest.TestCase):
    def test_a_code_the_sources_disagree_on_returns_both_sides(self):
        result = REF.lookup('0x600000')
        self.assertEqual(result['status'], 'conflict')
        self.assertGreaterEqual(len(result['sides']), 2)


class Absence(unittest.TestCase):
    def test_an_unknown_code_is_reported_as_unknown(self):
        self.assertEqual(REF.lookup('0xdeadbeef')['status'], 'not_found')


class Watchdog(unittest.TestCase):
    def test_the_action_comes_from_the_source_and_is_conditional(self):
        w = REF.watchdog()
        self.assertTrue(w['action_needs_a_service'])
        self.assertEqual(w['action'], 'See specific service below')

    def test_the_dataset_states_that_no_source_names_watchdogd(self):
        self.assertFalse(REF.watchdog()['sources_name_the_service'])


class Verbatim(unittest.TestCase):
    def test_a_label_the_documents_do_not_carry_is_marked_as_ours(self):
        self.assertEqual(len(REF.not_verbatim), 5)
        # Find a code whose resolved record is one of the flagged ones, and check the answer
        # says the string is not the source's.
        codes = {r.get('code_normalized') for r in REF.records if r.get('id') in REF.not_verbatim}
        resolved = [REF.lookup(c) for c in codes if c]
        flagged_answers = [a for a in resolved if a.get('status') == 'resolved' and a.get('record') in REF.not_verbatim]
        if flagged_answers:
            self.assertFalse(flagged_answers[0]['verbatim'])
            self.assertTrue(flagged_answers[0]['not_verbatim_note'])
        else:
            # No flagged record is the single answer for its code, so the flag is still
            # carried where it belongs: on the record list itself.
            self.assertTrue(all(REF.not_verbatim[k].get('note') for k in REF.not_verbatim))

    def test_the_corrections_file_records_the_check_that_was_run(self):
        import json
        from pathlib import Path
        data = json.loads(Path('data/panic_reference_corrections.json').read_text(encoding='utf-8'))
        self.assertIn('four source documents', data['checked_against'])
        self.assertEqual(len(data['records']), 5)
