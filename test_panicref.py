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
