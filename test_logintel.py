"""The three kinds, the table, and the rules that make them structural.

The point of this file is not coverage. It is that the four things the family promises are
checked by the build and not by care:

  * a line cannot be printed as the wrong kind, because only the constructors make claims and
    each one refuses the kind without the fields that make it true;
  * a link cannot exist without a row that names its source, and a conditional row cannot
    ship without a verification step;
  * nothing in the package can carry a probability, because there is no field for one and no
    identifier that names one;
  * no row can go quietly stale: its source_version carries the hash of the file it came
    from, and this file recomputes that hash.
"""
import ast
import json
import re
import tempfile
import unittest
from pathlib import Path

import i18n
from logintel import claim as C
from logintel import links as L
from logintel import render as R

BASE = Path(__file__).resolve().parent
PACKAGE = BASE / 'logintel'
ARABIC = re.compile(r'[\u0600-\u06FF]')


def fixture_table(path, rows):
    path.write_text(json.dumps({'meta': {'name': L.NAME}, 'rows': rows}, ensure_ascii=False),
                    encoding='utf-8')
    return path


def a_row(rule, **extra):
    row = {
        'rule_id': rule,
        'log_domain': ['panic'],
        'match_pattern': {'kind': 'token', 'text': '0x200000', 'min_len': 2},
        'board_scope': {'kind': 'all', 'tokens': [], 'note': ''},
        'claim_tier': 'FACT_TABLE',
        'mapped_target': {'kind': 'domain', 'name': 'Face ID', 'series': '', 'kind_source': 'generator'},
        'source_ref': {'file': 'reference.docx', 'sheet': '', 'locator': 'row 2', 'level': 'row',
                       'label': 'Reference', 'meaning': ''},
        'source_version': {'file': 'data/panic_reference.json', 'version': '1', 'sha256': '0'},
        'verification_step': '', 'do_not_assume': '', 'priority': 100, 'exclude': [],
        'requires': [], 'verified_on': [], 'provenance': 'documented',
        'link_status': L.LINK_STATUS,
    }
    row.update(extra)
    return row


class Fixture(unittest.TestCase):
    """A table of three rows, so the constructors and the order have something to refuse."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / 'table.json'
        fixture_table(self.path, [
            a_row('R-ALL'),
            a_row('R-EXACT', board_scope={'kind': 'exact', 'tokens': ['iPhone14,2'], 'note': ''}),
            a_row('R-UNSOURCED', source_ref={'file': '', 'sheet': '', 'locator': '', 'level': 'file',
                                             'label': '', 'meaning': ''}),
        ])
        L.use(str(self.path), str(Path(self.folder.name) / 'q.json'))

    def tearDown(self):
        L.use(None)
        self.folder.cleanup()

    def reading(self):
        return C.reading('panic(cpu 0 caller 0xfffffff01a2b3c4d): "i2c0::timeout"',
                         'panic-full-2026-12-28.ips line 12')


class TheThreeKinds(Fixture):
    def test_a_reading_carries_the_text_and_the_place(self):
        item = self.reading()
        self.assertEqual(item.kind, C.READING)
        self.assertIn('i2c0::timeout', item.quote)
        self.assertIn('line 12', item.where)

    def test_a_reading_without_a_quote_or_a_place_is_refused(self):
        with self.assertRaises(C.ClaimError):
            C.reading('', 'file line 1')
        with self.assertRaises(C.ClaimError):
            C.reading('panic', '')

    def test_a_link_needs_a_row_that_exists(self):
        with self.assertRaises(L.UnknownRow):
            C.link('0x200000', 'Face ID', 'domain', L.NAME, 'R-NOT-THERE', 'Reference',
                   rests_on=[self.reading()])

    def test_a_link_refuses_a_row_with_no_source(self):
        with self.assertRaises(C.ClaimError):
            C.link('0x200000', 'Face ID', 'domain', L.NAME, 'R-UNSOURCED', 'Reference',
                   rests_on=[self.reading()])

    def test_a_link_stands_on_at_least_one_reading(self):
        with self.assertRaises(C.ClaimError):
            C.link('0x200000', 'Face ID', 'domain', L.NAME, 'R-ALL', 'Reference', rests_on=[])

    def test_a_link_carries_the_sources_own_word_and_no_number(self):
        item = C.link('0x200000', 'Face ID', 'domain', L.NAME, 'R-ALL', 'Reference',
                      rests_on=[self.reading()])
        self.assertEqual(item.source_label, 'Reference')
        self.assertEqual(item.confidence, '')
        with self.assertRaises(C.ClaimError):
            C.link('0x200000', 'Face ID', 'domain', L.NAME, 'R-ALL', '', rests_on=[self.reading()])

    def test_a_certainty_goes_on_the_line_and_a_provenance_word_does_not(self):
        """The last slot on the line carries one judgement. A certainty the source states is
        that judgement; a word about where the row came from is not, and a technician who
        read "source" there would take it for a level of certainty."""
        reading = self.reading()
        sure = C.link('0x200000', 'Face ID', 'domain', L.NAME, 'R-ALL', 'Высокая', 'Высокая',
                      rests_on=[reading])
        from_where = C.link('0x200000', 'Face ID', 'domain', L.NAME, 'R-ALL', 'источник',
                            rests_on=[reading])
        catalog = i18n.catalog()
        for code in catalog.codes:
            certain = R.rows([sure], code)[0]['text']
            plain = R.rows([from_where], code)[0]['text']
            self.assertIn(catalog.t('Высокая', code), certain, (code, certain))
            self.assertNotIn('источник', plain, (code, plain))
            self.assertNotIn(catalog.t('источник', code), plain, (code, plain))
        # Both still carry the source's word, so the tooltip can show it.
        self.assertEqual(from_where.source_label, 'источник')
        # A certainty that is not the source's own word is refused rather than invented.
        with self.assertRaises(C.ClaimError):
            C.link('0x200000', 'Face ID', 'domain', L.NAME, 'R-ALL', 'источник', 'Высокая',
                   rests_on=[reading])

    def test_a_link_line_shows_no_file_name_and_no_row_id(self):
        """What a technician reads on the line is the code, what it maps to and, when the
        source states one, how sure it says it is. The table's file name and our row id are
        how we got there: on the line they read like a fault code he is meant to look up, so
        they are not on it, in any of the seven languages. The claim still carries both for
        the tooltip."""
        item = C.link('0x200000', 'Face ID', 'domain', L.NAME, 'R-ALL', 'Высокая', 'Высокая',
                      rests_on=[self.reading()])
        self.assertEqual((item.table, item.rule), (L.NAME, 'R-ALL'))
        catalog = i18n.catalog()
        for code in catalog.codes:
            sentence = R.rows([item], code)[0]['text']
            for unwanted in (L.NAME, '.json', 'R-ALL'):
                self.assertNotIn(unwanted, sentence, (code, sentence))
            self.assertIn(catalog.t('Высокая', code), sentence, (code, sentence))

    def test_the_table_says_what_kind_of_word_each_row_carries(self):
        """Every row's source word is classified as a certainty, a provenance note or a
        description of the row, and the classification is in the data so it can be read and
        corrected there. A word the generator does not know is 'other', never a certainty."""
        raw = json.loads(Path(L.DATA).read_text(encoding='utf-8'))
        kinds = {row['source_ref'].get('label_kind') for row in raw['rows']}
        self.assertTrue(kinds <= {'confidence', 'provenance', 'other', 'none'}, kinds)
        unclassified = [row['rule_id'] for row in raw['rows']
                        if not row['source_ref'].get('label_kind')]
        self.assertEqual(unclassified, [])
        # And no row claims a certainty the source never stated.
        invented = [row['rule_id'] for row in raw['rows']
                    if row['source_ref'].get('label_kind') == 'confidence'
                    and not (row['source_ref'].get('label') or '').strip()]
        self.assertEqual(invented, [])

    def test_a_hypothesis_needs_a_reading_under_it(self):
        with self.assertRaises(C.ClaimError):
            C.hypothesis('Это совпадает с правилом {rule} из таблицы', {'rule': 'R-ALL'}, [],
                         'measure i2c0 on the board', 'the bus answers in a second read')

    def test_a_hypothesis_needs_a_step_that_would_confirm_it(self):
        with self.assertRaises(C.ClaimError):
            C.hypothesis('Это совпадает с правилом {rule} из таблицы', {'rule': 'R-ALL'},
                         [self.reading()], '', 'the bus answers in a second read')

    def test_a_hypothesis_needs_what_would_kill_it(self):
        with self.assertRaises(C.ClaimError):
            C.hypothesis('Это совпадает с правилом {rule} из таблицы', {'rule': 'R-ALL'},
                         [self.reading()], 'measure i2c0', '')

    def test_a_hypothesis_is_built_when_all_three_are_there(self):
        item = C.hypothesis('Это совпадает с правилом {rule} из таблицы', {'rule': 'R-ALL'},
                            [self.reading()], 'measure i2c0 on the board',
                            'the bus answers in a second read')
        self.assertEqual(item.kind, C.HYPOTHESIS)
        self.assertEqual(item.verification, 'measure i2c0 on the board')
        self.assertTrue(item.rests_on)

    def test_there_is_no_field_for_a_sentence_or_a_probability(self):
        names = {field for field in C.Claim.__dataclass_fields__}
        for banned in ('text', 'sentence', 'percent', 'probability', 'score', 'confidence_number'):
            self.assertNotIn(banned, names)

    def test_the_same_claim_built_twice_has_the_same_id(self):
        first = C.link('0x200000', 'Face ID', 'domain', L.NAME, 'R-ALL', 'Reference',
                       rests_on=[self.reading()])
        second = C.link('0x200000', 'Face ID', 'domain', L.NAME, 'R-ALL', 'Reference',
                        rests_on=[self.reading()])
        self.assertEqual(first.id(), second.id())


class TheRenderer(Fixture):
    def claims(self):
        reading = self.reading()
        return [reading,
                C.link('0x200000', 'Face ID', 'domain', L.NAME, 'R-ALL', 'Reference', rests_on=[reading]),
                C.hypothesis('Это совпадает с правилом {rule} из таблицы', {'rule': 'R-ALL'},
                             [reading], 'measure i2c0', 'the bus answers')]

    def test_the_badge_is_the_kind_and_comes_from_the_claim(self):
        rows = R.rows(self.claims())
        self.assertEqual([row['kind'] for row in rows], [C.READING, C.LINK, C.HYPOTHESIS])

    def test_every_kind_carries_only_its_own_fields(self):
        reading, link, hypothesis = R.rows(self.claims())
        self.assertIn('quote', reading)
        self.assertNotIn('target', reading)
        self.assertIn('rule', link)
        self.assertNotIn('verification', link)
        self.assertIn('verification', hypothesis)
        self.assertNotIn('target', hypothesis)

    def test_nothing_but_a_claim_reaches_the_renderer(self):
        with self.assertRaises(C.ClaimError):
            R.rows([{'kind': 'reading', 'text': 'i2c0 timeout'}])

    def test_every_line_renders_in_every_language_without_a_hole(self):
        catalog = i18n.catalog()
        for code in catalog.codes:
            for row in R.rows(self.claims(), code):
                self.assertNotIn('{', row['text'], (code, row['key']))
                self.assertTrue(row['text'].strip())

    def test_the_counts_add_up(self):
        self.assertEqual(R.kinds(self.claims()), {C.READING: 1, C.LINK: 1, C.HYPOTHESIS: 1})


class TheSentences(unittest.TestCase):
    def test_every_frame_is_one_kind_and_one_kind_only(self):
        # Five frames for three kinds: a link has one with the source's certainty and one
        # without, because a link whose source states no certainty has no judgement to show, and
        # a reading has one for a quoted line and one for a number the file printed.
        self.assertEqual(len(C.SENTENCES), 5)
        self.assertEqual(set(C.SENTENCES.values()), set(C.KINDS))

    def test_every_frame_is_in_the_catalogue_in_all_seven_languages(self):
        catalog = i18n.catalog()
        for key in C.SENTENCES:
            self.assertIn(key, catalog.strings)
            for code in catalog.codes:
                self.assertTrue(str(catalog.strings[key].get(code, '')).strip()
                                or code == catalog.source, (key, code))
        self.assertEqual(catalog.missing(), [])


class TheWordlessRowsThatCanSpeak(unittest.TestCase):
    """The 24 rows with no certainty word and a step: no link line ever, a hypothesis when the
    step is readable. The tag stays true of the row; the hypothesis is what the row can feed."""

    @classmethod
    def setUpClass(cls):
        cls.raw = json.loads(Path(L.DATA).read_text(encoding='utf-8'))

    def rows(self):
        return [row for row in self.raw['rows']
                if row.get('link_status') == L.NO_CONFIDENCE_TAG and row.get('verification_step')]

    def test_each_step_is_readable_in_all_seven_languages(self):
        catalog = i18n.catalog()
        for row in self.rows():
            if row.get('verification_kind') != 'step':
                continue
            key = row['verification_step']
            self.assertIn(key, catalog.strings, row['rule_id'])
            for code in catalog.codes:
                self.assertTrue(str(catalog.strings[key].get(code, '')).strip(), (row['rule_id'], code))

    def test_a_sentence_that_only_describes_is_never_a_step(self):
        statements = [row for row in self.rows() if row.get('verification_kind') == 'statement']
        self.assertEqual(len(statements), 1)
        self.assertIn(statements[0]['verification_step'], ('May indicate interposer board '
                                                          'separation on newer models',))

    def test_a_wordless_row_with_a_step_can_stand_as_a_hypothesis_and_never_as_a_link(self):
        row = next(item for item in self.rows() if item.get('verification_kind') == 'step')
        reading = C.reading('panic(cpu 0 caller 0x0): 0x600000', '1')
        made = C.hypothesis('Это совпадает с правилом {rule} из таблицы', {'rule': row['rule_id']},
                            [reading], row['verification_step'], 'Отменит: проверка на стенде.')
        self.assertEqual(made.kind, C.HYPOTHESIS)
        with self.assertRaises(C.ClaimError):
            C.link('0x600000', row['mapped_target']['name'], row['mapped_target']['kind'],
                   L.NAME, row['rule_id'], '', rests_on=[reading])


class TheTableOnDisk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.table = L.Table()
        cls.raw = json.loads(Path(L.DATA).read_text(encoding='utf-8'))
        cls.quarantine = json.loads(Path(L.QUARANTINE).read_text(encoding='utf-8'))

    def test_the_table_is_not_empty(self):
        self.assertGreater(len(self.table.rows), 1000)

    def test_rule_ids_are_unique(self):
        ids = [row['rule_id'] for row in self.table.rows]
        self.assertEqual(len(ids), len(set(ids)))

    def test_every_row_names_a_source_file(self):
        missing = [row['rule_id'] for row in self.table.rows
                   if not (row.get('source_ref') or {}).get('file')]
        self.assertEqual(missing, [])

    def test_a_row_with_no_word_from_its_source_cannot_stand_as_a_link(self):
        """His rule: a row whose source put no word on it never produces a link line. It is
        not thrown away - it keeps NO_CONFIDENCE_TAG in the table, so the build report can
        print the true size of the knowledge and nobody re-enters it by mistake - but the
        constructor refuses it, so the line can never be our reading dressed as the source's."""
        wordless = [row for row in self.table.rows
                    if row['link_status'] == L.NO_CONFIDENCE_TAG]
        self.assertTrue(wordless)
        row = wordless[0]
        self.assertEqual((row['source_ref'].get('label') or '').strip(), '')
        with self.assertRaises(C.ClaimError):
            C.link('x', row['mapped_target']['name'], row['mapped_target']['kind'],
                   L.NAME, row['rule_id'], '', rests_on=[C.reading('a line', '1')])

    def test_every_row_says_whether_it_can_stand_as_a_link(self):
        for row in self.raw['rows']:
            self.assertIn(row['link_status'], (L.LINK_STATUS, L.NO_CONFIDENCE_TAG), row['rule_id'])
            wordless = not (row['source_ref'].get('label') or '').strip()
            self.assertEqual(row['link_status'] == L.NO_CONFIDENCE_TAG, wordless, row['rule_id'])
        counts = self.raw['meta']['link_status']
        for status in (L.LINK_STATUS, L.NO_CONFIDENCE_TAG):
            self.assertEqual(counts[status],
                             sum(1 for row in self.raw['rows'] if row['link_status'] == status))

    def test_every_conditional_row_ships_with_a_verification_step(self):
        missing = [row['rule_id'] for row in self.table.rows
                   if row['claim_tier'] == 'CONDITIONAL_HINT' and not row.get('verification_step')]
        self.assertEqual(missing, [])

    def test_no_pattern_carries_arabic(self):
        # The pattern matches the log's own English text whatever the interface language is.
        found = [(row['rule_id'], row['match_pattern']['text']) for row in self.table.rows
                 if ARABIC.search(row['match_pattern']['text'])]
        self.assertEqual(found, [])

    def test_every_pattern_is_long_enough_to_mean_something(self):
        short = [row['rule_id'] for row in self.table.rows
                 if len(row['match_pattern']['text']) < int(row['match_pattern'].get('min_len') or 0)]
        self.assertEqual(short, [])

    def test_every_target_is_a_kind_this_build_knows(self):
        unknown = sorted({row['mapped_target']['kind'] for row in self.table.rows}
                         - set(C.TARGET_KINDS))
        self.assertEqual(unknown, [])

    def test_every_scope_is_a_kind_this_build_knows(self):
        unknown = sorted({row['board_scope']['kind'] for row in self.table.rows} - set(L.SCOPES))
        self.assertEqual(unknown, [])

    def test_every_tier_is_one_of_the_two(self):
        self.assertEqual(sorted({row['claim_tier'] for row in self.table.rows}), sorted(L.TIERS))

    def test_no_row_carries_a_probability_field(self):
        banned = ('percent', 'percentage', 'probability', 'score', 'chance', 'weight')
        for row in self.table.rows:
            for key in row:
                self.assertNotIn(key.lower(), banned, row['rule_id'])

    def test_a_row_whose_source_changed_is_flagged(self):
        # The row carries the hash of the file it came from. When that file changes, the row
        # is stale until the generator runs again, and this is what says so.
        stale = []
        for row in self.table.rows:
            version = row.get('source_version') or {}
            path = BASE / str(version.get('file') or '')
            if not path.is_file():
                stale.append((row['rule_id'], 'missing'))
                continue
            # The hash is taken the way the generator takes it: CRLF folded to LF, so a
            # Windows checkout does not call every row stale on line endings alone.
            if L.source_sha256(path) != version.get('sha256'):
                stale.append((row['rule_id'], 'hash'))
        self.assertEqual(stale[:5], [])

    def test_every_row_in_the_quarantine_says_why_it_is_there(self):
        rows = self.quarantine.get('rows') or []
        self.assertTrue(rows)
        for row in rows:
            self.assertTrue(row.get('quarantine_reason'), row.get('rule_id'))

    def test_the_quarantine_holds_every_conditional_row_without_a_step(self):
        rows = self.quarantine.get('rows') or []
        reasons = {row['quarantine_reason'] for row in rows}
        self.assertIn('no-verification-step', reasons)

    def test_the_meta_counts_match_the_rows(self):
        meta = self.raw['meta']
        self.assertEqual(meta['rows'], len(self.table.rows))
        self.assertEqual(meta['documented'] + meta['candidate'], len(self.table.rows))
        self.assertEqual(meta['quarantined'], len(self.quarantine.get('rows') or []))


class TheOrder(Fixture):
    def test_a_row_whose_conditions_were_met_comes_first(self):
        fixture_table(self.path, [
            a_row('R-PLAIN'),
            a_row('R-CONDITIONAL', requires=[{'kind': 'log_names', 'value': 'seal_system_volume'}]),
        ])
        L.use(str(self.path))
        found = L.table().find('panic', '0x200000 seal_system_volume',
                               facts={'named': ['seal_system_volume']})
        self.assertEqual([hit['row']['rule_id'] for hit in found['matched']],
                         ['R-CONDITIONAL', 'R-PLAIN'])

    def test_a_condition_that_was_not_met_puts_the_row_last(self):
        fixture_table(self.path, [
            a_row('R-CONDITIONAL', requires=[{'kind': 'log_names', 'value': 'seal_system_volume'}]),
            a_row('R-PLAIN'),
        ])
        L.use(str(self.path))
        found = L.table().find('panic', '0x200000')
        self.assertEqual([hit['row']['rule_id'] for hit in found['matched']],
                         ['R-PLAIN', 'R-CONDITIONAL'])

    def test_an_exact_board_beats_all(self):
        fixture_table(self.path, [a_row('R-ALL'),
                                  a_row('R-EXACT', board_scope={'kind': 'exact',
                                                                'tokens': ['iPhone14,2'], 'note': ''})])
        L.use(str(self.path))
        found = L.table().find('panic', '0x200000', board='iPhone14,2')
        self.assertEqual([hit['row']['rule_id'] for hit in found['matched']], ['R-EXACT', 'R-ALL'])

    def test_a_candidate_row_sits_below_a_documented_one(self):
        fixture_table(self.path, [a_row('R-CANDIDATE', provenance='candidate'),
                                  a_row('R-DOCUMENTED')])
        L.use(str(self.path))
        found = L.table().find('panic', '0x200000')
        self.assertEqual([hit['row']['rule_id'] for hit in found['matched']],
                         ['R-DOCUMENTED', 'R-CANDIDATE'])

    def test_a_verified_row_sits_above_both(self):
        fixture_table(self.path, [a_row('R-CANDIDATE', provenance='candidate'),
                                  a_row('R-VERIFIED', verified_on=[{'board': 'iPhone14,2', 'date': '2026-12-30'}])])
        L.use(str(self.path))
        found = L.table().find('panic', '0x200000')
        self.assertEqual([hit['row']['rule_id'] for hit in found['matched']],
                         ['R-VERIFIED', 'R-CANDIDATE'])

    def test_unresolved_is_not_all(self):
        fixture_table(self.path, [a_row('R-UNRESOLVED',
                                        board_scope={'kind': 'unresolved', 'tokens': [], 'note': 'context A'})])
        L.use(str(self.path))
        found = L.table().find('panic', '0x200000', board='iPhone14,2')
        self.assertEqual(found['matched'], [])
        self.assertEqual([hit['row']['rule_id'] for hit in found['unresolved']], ['R-UNRESOLVED'])

    def test_an_exact_row_with_no_board_known_is_unresolved_not_absent(self):
        fixture_table(self.path, [a_row('R-EXACT', board_scope={'kind': 'exact',
                                                                 'tokens': ['iPhone14,2'], 'note': ''})])
        L.use(str(self.path))
        found = L.table().find('panic', '0x200000')
        self.assertEqual(found['matched'], [])
        self.assertEqual([hit['row']['rule_id'] for hit in found['unresolved']], ['R-EXACT'])

    def test_a_row_can_exclude_a_line_that_also_contains_something_else(self):
        fixture_table(self.path, [a_row('R-EXCLUDES', exclude=[{'kind': 'token', 'text': 'baseband'}])])
        L.use(str(self.path))
        self.assertEqual(L.table().find('panic', '0x200000 baseband panic')['matched'], [])
        self.assertEqual(len(L.table().find('panic', '0x200000 panic')['matched']), 1)

    def test_a_condition_this_build_cannot_check_is_not_met(self):
        fixture_table(self.path, [a_row('R-ODD', requires=[{'kind': 'something_new', 'value': 'x'}])])
        L.use(str(self.path))
        found = L.table().find('panic', '0x200000')
        self.assertEqual(found['matched'][0]['row']['rule_id'], 'R-ODD')
        self.assertFalse(L.table().requires_met(L.table().rows[0], {}))


class NoProbabilityAnywhere(unittest.TestCase):
    """The words are banned in the package's source, not only in the table."""

    BANNED = re.compile(r'percent|probabilit|probability|chance|weight', re.I)

    def test_no_identifier_in_the_package_names_a_probability(self):
        found = []
        for path in sorted(PACKAGE.glob('*.py')):
            tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Name) and self.BANNED.search(node.id):
                    found.append((path.name, node.id))
                elif isinstance(node, ast.arg) and self.BANNED.search(node.arg):
                    found.append((path.name, node.arg))
                elif isinstance(node, ast.keyword) and node.arg and self.BANNED.search(node.arg):
                    found.append((path.name, node.arg))
        self.assertEqual(found, [])

    def test_no_string_in_the_package_renders_a_percentage(self):
        found = []
        for path in sorted(PACKAGE.glob('*.py')):
            tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    if '%' in node.value and re.search(r'\d', node.value):
                        found.append((path.name, node.value[:40]))
        self.assertEqual(found, [])


class TheLiveRestoreLog(Fixture):
    """The panel during a restore: what it reads, and what it says when it cannot keep up."""

    LOG = ('22:14:01.118 <Notice>: Checkpoint started id: 0x68B (seal_system_volume)\n'
           '22:14:02.006 <Notice>: Checkpoint completed id: 0x68B result=0\n'
           '22:14:09.771 <Error>: Checkpoint FAILURE id: 0x1503 result=-1: update_rose_postseal\n'
           '22:14:10.004 <Notice>: Unable to fetch Baseband TSS\n'
           '22:14:11.500 <Notice>: Congratulations! Flashing completed successfully\n')

    def setUp(self):
        super().setUp()
        from logintel import restorelive
        self.module = restorelive
        self.folder2 = tempfile.TemporaryDirectory()
        self.log = Path(self.folder2.name) / 'restore.log'
        # The panel reads the real table; a test that wants a fixture points it again below.
        L.use(None)

    def tearDown(self):
        self.folder2.cleanup()
        super().tearDown()

    def live(self, board='iPhone14,2'):
        return self.module.Live(self.log, board=board)

    def test_it_reads_what_was_appended_and_keeps_the_line_number(self):
        self.log.write_text(self.LOG, encoding='utf-8')
        card = self.live().tick()
        self.assertEqual(card['state'], 'live')
        readings = [row for row in card['claims'] if row['kind'] == C.READING]
        self.assertTrue(readings)
        self.assertTrue(any(row['where'] == '3' for row in readings))

    def test_a_line_still_being_written_is_not_a_line(self):
        self.log.write_text('Checkpoint started id: 0x68B (seal', encoding='utf-8')
        card = self.live().tick()
        self.assertGreater(card['carry'], 0)
        self.assertEqual(card['counts'][C.READING], 0)

    def test_the_stop_point_becomes_a_link_that_names_its_rule(self):
        self.log.write_text(self.LOG, encoding='utf-8')
        card = self.live().tick()
        rules = [row['rule'] for row in card['claims'] if row['kind'] == C.LINK]
        self.assertIn('CP-1503', rules)
        link = next(row for row in card['claims'] if row.get('rule') == 'CP-1503')
        self.assertEqual(link['kind'], C.LINK)
        self.assertTrue(link['source_label'])

    def test_a_row_that_does_not_claim_this_board_is_not_used(self):
        self.log.write_text(self.LOG, encoding='utf-8')
        card = self.live(board=None).tick()
        rules = [row['rule'] for row in card['claims'] if row['kind'] == C.LINK]
        self.assertNotIn('CP-1503', rules)

    def test_a_hypothesis_needs_a_row_with_a_verification_step(self):
        fixture_table(self.path, [a_row('R-STEP', claim_tier='CONDITIONAL_HINT',
                                        verification_step='measure i2c0 on the board',
                                        log_domain=['restore'],
                                        match_pattern={'kind': 'token', 'text': '0x1503',
                                                       'min_len': 2})])
        L.use(str(self.path))
        self.log.write_text(self.LOG, encoding='utf-8')
        card = self.live().tick()
        made = [row for row in card['claims'] if row['kind'] == C.HYPOTHESIS]
        self.assertEqual(len(made), 1)
        self.assertEqual(made[0]['verification'], 'measure i2c0 on the board')

    def test_no_hypothesis_when_the_row_has_no_step(self):
        fixture_table(self.path, [a_row('R-NOSTEP', log_domain=['restore'],
                                        match_pattern={'kind': 'token', 'text': '0x1503',
                                                       'min_len': 2})])
        L.use(str(self.path))
        self.log.write_text(self.LOG, encoding='utf-8')
        card = self.live().tick()
        self.assertEqual([row for row in card['claims'] if row['kind'] == C.HYPOTHESIS], [])

    def test_when_it_falls_behind_it_says_so_and_counts_what_it_skipped(self):
        filler = ('22:00:00.000 <Notice>: filler line for the window\n'
                  * ((self.module.LIMIT + self.module.WINDOW) // 45))
        self.log.write_text(filler + self.LOG, encoding='utf-8')
        card = self.live().tick()
        self.assertGreater(card['dropped'], 0)
        self.assertTrue(card['windowed'])
        self.assertEqual(card['state'], 'behind')
        rules = [row['rule'] for row in card['claims'] if row['kind'] == C.LINK]
        self.assertIn('CP-1503', rules)

    def test_a_clock_reading_is_never_a_code(self):
        # 21:59:09 must not match error code 21: the catalogue strips timestamps for this
        # reason, and a pattern that fires on the time of day links every line to something.
        found = L.table().find('restore',
                               '21:59:09.001 <Error>: Checkpoint FAILURE id: 0x1503 result=-1',
                               board='iPhone14,2')
        rules = [hit['row']['rule_id'] for hit in found['matched']]
        self.assertNotIn('ERR-21', rules)
        self.assertIn('CP-1503', rules)

    def test_a_line_number_stays_the_files_line_number_after_a_jump(self):
        filler = '22:00:00.000 <Notice>: filler line for the window\n' * 20000
        self.log.write_text(filler + self.LOG, encoding='utf-8')
        card = self.live().tick()
        self.assertTrue(card['windowed'])
        readings = [row for row in card['claims'] if row['kind'] == C.READING]
        self.assertTrue(readings)
        self.assertTrue(all(int(row['where']) > 19000 for row in readings), readings)

    def test_a_new_log_under_the_same_name_is_not_read_as_this_runs(self):
        self.log.write_text(self.LOG, encoding='utf-8')
        reader = self.live()
        reader.tick()
        self.log.write_text('22:20:00.000 <Notice>: a new run\n', encoding='utf-8')
        card = reader.tick()
        self.assertTrue(card['restarted'])
        rules = [row['rule'] for row in card['claims'] if row['kind'] == C.LINK]
        self.assertEqual(rules, [])

    def test_the_panel_speaks_the_language_it_is_painted_in(self):
        # A Russian sentence on an Arabic screen means a string that never entered the
        # catalogue. Readings and links are checked here; a hypothesis carries the source's
        # own verification step, which is source text and a separate question.
        self.log.write_text(self.LOG, encoding='utf-8')
        card = self.live().tick()
        catalog = i18n.catalog()
        for code in ('ar', 'en'):
            for row in card['claims']:
                if row['kind'] == C.HYPOTHESIS:
                    continue
                values = dict(row.get('values') or {})
                # Every value that is itself a catalogue key - a target name, the source's
                # confidence word - is shown in the language on screen; a source word the
                # catalogue does not carry is shown exactly as the source wrote it.
                for name, value in list(values.items()):
                    if value in catalog.strings:
                        values[name] = catalog.t(value, code)
                painted = catalog.t(row['key'], code, **values)
                self.assertFalse(re.search(r'[\u0400-\u04FF]', painted), (code, painted))

    def test_it_reads_only_what_is_new(self):
        self.log.write_text('22:14:01.118 <Notice>: Checkpoint started id: 0x68B (seal_system_volume)\n',
                            encoding='utf-8')
        reader = self.live()
        first = reader.tick()
        with self.log.open('a', encoding='utf-8') as handle:
            handle.write('22:14:09.771 <Error>: Checkpoint FAILURE id: 0x1503 result=-1\n')
        second = reader.tick()
        self.assertGreater(second['lines'], first['lines'])
        self.assertEqual(second['lag'], 0)

    def test_nothing_here_can_touch_the_restore(self):
        source = (PACKAGE / 'restorelive.py').read_text(encoding='utf-8')
        tree = ast.parse(source)
        banned = {'subprocess', 'signal', 'os.kill', 'terminate', 'kill', 'Popen'}
        found = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found += [alias.name for alias in node.names if alias.name in banned]
            elif isinstance(node, ast.ImportFrom) and node.module in banned:
                found.append(node.module)
            elif isinstance(node, ast.Attribute) and node.attr in banned:
                found.append(node.attr)
        self.assertEqual(found, [])


if __name__ == '__main__':
    unittest.main()
