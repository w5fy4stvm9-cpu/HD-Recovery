"""The fuse dump reader: what it groups, what it refuses, and what it must never do."""
import threading
import unittest
from pathlib import Path

import app
import fuseread
import pasted

CORPUS = Path(__file__).parent / 'tests/fuse_corpus'
REAL = (CORPUS / 'soc-properties-8030.txt').read_text(encoding='utf-8')

# The values that make this dump one unit's readings. They must never appear in the module: the
# rule is that we do not compare a phone against another phone, and a copy of these numbers in
# the source is how that rule would quietly stop being true.
REFERENCE_VALUES = ('490200', '11900', '38000', '26400', '36000', '277000', '74000', '8200',
                    '7400', '2500', '0xFF1D0000', 'Samsung', '1024 MB', '4096 MB', 'Thunder')


class TestTheRealDump(unittest.TestCase):
    def setUp(self):
        self.d = fuseread.read(REAL)

    def test_it_is_answered_for_8030(self):
        self.assertEqual(self.d['kind'], 'fuse')
        self.assertEqual(self.d['model'], '8030')

    def test_the_rows_worth_reading_are_the_ones_he_named(self):
        keys = [row['key'] for row in self.d['read']]
        self.assertEqual(keys, ['model', 'revision', 'fuse-rev', 'production-mode', 'secure-mode',
                                'security-epoch', 'dram-memory-vendor', 'dram-memory-density',
                                'memctlr-cfg-size'])

    def test_every_property_line_is_classified(self):
        self.assertEqual(self.d['counts'], {'read': 9, 'noise': 21, 'rest': 12, 'unknown': 0})

    def test_the_shell_prompt_is_not_a_property(self):
        # The prompt line is `[000A2DCE:3C50802E] :-) soc --properties`: a key with a bracket in
        # it, or a key called `soc`, would be that line being parsed as a property.
        keys = [row['key'] for row in self.d['read'] + self.d['noise'] + self.d['rest']]
        self.assertFalse([k for k in keys if '[' in k or k == 'soc'])
        self.assertFalse([k for k in keys if k.startswith('000')])

    def test_trailing_spaces_are_not_part_of_a_value(self):
        values = {row['key']: row['value'] for row in self.d['read'] + self.d['rest']}
        self.assertEqual(values['fuse-rev'], '12')
        self.assertEqual(values['prod-id'], '1')  # written as `prod-id:1 ` with no space
        self.assertEqual(values['security-epoch'], '1')

    def test_only_production_mode_carries_a_sentence(self):
        noted = [row['key'] for row in self.d['read'] if row.get('note')]
        self.assertEqual(noted, ['production-mode'])
        self.assertEqual([row for row in self.d['read'] if row['key'] == 'production-mode'][0]['note'],
                         fuseread.SENTENCES['production-1'])

    def test_two_memory_sizes_are_both_shown_and_neither_chosen(self):
        self.assertTrue(self.d['sizes'])
        sizes = {row['key']: row['value'] for row in self.d['read']}
        self.assertEqual(sizes['dram-memory-density'], '1024 MB')
        self.assertEqual(sizes['memctlr-cfg-size'], '4096 MB')

    def test_the_noise_families_are_the_ones_the_dump_shows(self):
        keys = {row['key'] for row in self.d['noise']}
        for key in ('io-leakage-bin-fuse', 'vdd-dcs-leakage-bin-fuse', 'soc85-ids-bin-fuse',
                    'dram-memory-revid2', 'bin-cut-info-change-flag', 'gpio-iol-4'):
            self.assertIn(key, keys)


class TestTheRefusals(unittest.TestCase):
    def test_another_model_is_named_and_not_decoded(self):
        d = fuseread.read(REAL.replace('model: 8030', 'model: 8020'))
        self.assertEqual(d['kind'], 'other-model')
        self.assertEqual(d['model'], '8020')
        self.assertNotIn('read', d)

    def test_a_dump_without_a_model_line_says_so(self):
        d = fuseread.read(REAL.replace('\tmodel: 8030\n', ''))
        self.assertEqual(d['kind'], 'no-model')

    def test_a_panic_report_is_not_a_fuse_dump(self):
        text = 'panic(cpu 0 caller 0xfffffff0): "Gate used is invalid"\nDebugger message: panic\n'
        self.assertFalse(fuseread.looks_like(text))
        self.assertEqual(fuseread.read(text)['kind'], 'not-fuse')
        self.assertEqual(pasted.detect(text), 'panic-text')

    def test_plain_junk_is_unknown_and_not_an_empty_table(self):
        self.assertEqual(pasted.detect('hello, this is a note about the phone'), 'unknown')
        self.assertEqual(fuseread.read('hello, this is a note about the phone')['kind'], 'not-fuse')

    def test_empty_text(self):
        self.assertEqual(fuseread.read('   ')['kind'], 'empty')

    def test_production_mode_other_than_0_or_1_is_not_interpreted(self):
        for value in ('0', '7'):
            d = fuseread.read(REAL.replace('production-mode: 1', f'production-mode: {value}'))
            row = [r for r in d['read'] if r['key'] == 'production-mode'][0]
            expected = {'0': fuseread.SENTENCES['production-0']}.get(value, fuseread.SENTENCES['production-other'])
            self.assertEqual(row['note'], expected)

    def test_a_key_we_do_not_know_is_shown_not_dropped(self):
        d = fuseread.read(REAL + '\n\tsome-new-key: 42\n')
        self.assertIn({'key': 'some-new-key', 'value': '42'}, d['unknown'])

    def test_property_lines_without_the_command_line_are_still_a_dump(self):
        body = '\n'.join(line for line in REAL.splitlines() if 'soc --properties' not in line)
        self.assertTrue(fuseread.looks_like(body))
        self.assertEqual(fuseread.read(body)['kind'], 'fuse')


class TestItNeverCompares(unittest.TestCase):
    def test_no_value_from_the_dump_is_in_the_module(self):
        source = Path('fuseread.py').read_text(encoding='utf-8')
        found = [value for value in REFERENCE_VALUES if value in source]
        self.assertEqual(found, [], f'these values from the reference dump are in fuseread.py: {found}')

    def test_no_sentence_is_a_judgement(self):
        # The source may talk about pass and fail in a comment; what the card prints may not.
        shown = list(fuseread.SENTENCES.values()) + list(fuseread.LABELS.values())
        for sentence in shown:
            low = sentence.lower()
            for word in ('исправ', 'неисправ', 'годен', 'брак', 'pass', 'fail', 'ошибк'):
                self.assertNotIn(word, low, f'{word} in a sentence the card prints: {sentence}')


class TestTheButtonRoutesIt(unittest.TestCase):
    def test_a_pasted_dump_is_read_as_a_fuse_dump(self):
        self.assertEqual(pasted.detect(REAL), 'fuse-dump')
        out = pasted.read(REAL)
        self.assertEqual(out['kind'], 'fuse-dump')
        self.assertEqual(out['fuse']['kind'], 'fuse')

    def test_the_payload_carries_the_rows_and_not_the_raw_text(self):
        s = app.Studio.__new__(app.Studio)
        s._lock = threading.RLock(); s._paste = None; s._language = 'ru'
        self.assertEqual(s.paste_check(REAL)['kind'], 'fuse-dump')
        payload = s._paste_payload()
        self.assertEqual(payload['fuse']['counts']['read'], 9)
        self.assertNotIn(REAL, str(payload))

    def test_another_model_reaches_the_card_as_another_model(self):
        s = app.Studio.__new__(app.Studio)
        s._lock = threading.RLock(); s._paste = None; s._language = 'ru'
        self.assertEqual(s.paste_check(REAL.replace('model: 8030', 'model: 8020'))['kind'], 'fuse-dump')
        self.assertEqual(s._paste_payload()['fuse']['kind'], 'other-model')


if __name__ == '__main__':
    unittest.main()
