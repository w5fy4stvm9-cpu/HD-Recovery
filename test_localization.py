"""Every language in translations.json must be complete, and every string the code shows must be in it."""
import ast, json, re, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import core as c
import i18n
from app import Studio, LANGUAGES, DEFAULT_LANGUAGE, AGREEMENT_VERSION

CATALOG = json.loads((c.BASE / 'translations.json').read_text(encoding='utf-8'))

# Files the build machine opens, never the packaged app: their text is read by whoever
# composes a release, so it is not the technician's interface.
BUILD_MACHINE_ONLY = {
    'acceptance.py', 'release_notes.py', 'collect_licenses.py', 'build_reference.py',
    'smoke_windows.py', 'verify_release.py', 'hash_release.py',
}

# Every module that runs inside the packaged app. The sentence checks below walk all of
# them: the lists used to name six files, which is how servicewatch.py kept a Russian
# literal that reached an Arabic window, and how syslogrelay.py kept thirteen English
# sentences that no language could change.
RUNTIME_MODULES = tuple(sorted(
    path.name for path in c.BASE.glob('*.py')
    if not path.name.startswith('test_') and not path.name.startswith('_')
    and path.name not in BUILD_MACHINE_ONLY))

# A string that is not a sentence for the technician, with the reason it may stay a literal.
NOT_SHOWN = {
    ('logcheck.py', 'сбой'):
        'one of the words that marks a failed step in a log: matched against the log, never printed',
    ('arduino_a5.py', 'Please wait flashing checkm8..'):
        "the sketch's own line: compared against what the port printed, never shown to anyone",
    ('backupfiles.py', 'ORDER BY domain, relativePath LIMIT ?'):
        'a SQL fragment appended to a query, never shown to anyone',
}

# Module-level constants that are documentation for whoever maintains the file, not text the
# page shows. bootlog.GUESSES is what the parser infers and cannot prove; a test reads it.
NOT_SHOWN_ASSIGNMENTS = {
    'GUESSES': 'bootlog: what the module infers and cannot prove, read by a test and by a maintainer',
}

# Calls whose string arguments are patterns, not sentences.
PATTERN_CALLS = {'compile', 'search', 'match', 'findall', 'finditer', 'sub', 'split', 'fullmatch'}


def _docstrings(tree):
    """Ids of the string constants that are docstrings."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            body = getattr(node, 'body', [])
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                found.add(id(body[0].value))
    return found


def _patterns(tree):
    """Ids of the string constants handed to a regular-expression call."""
    found = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        target = node.func
        called = target.attr if isinstance(target, ast.Attribute) else getattr(target, 'id', '')
        if called not in PATTERN_CALLS:
            continue
        for argument in list(node.args) + [word.value for word in node.keywords]:
            for inner in ast.walk(argument):
                if isinstance(inner, ast.Constant) and isinstance(inner.value, str):
                    found.add(id(inner))
    return found


def _not_shown(tree):
    """Ids of the constants inside a module-level constant that is documentation."""
    found = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        names = [target.id for target in node.targets if isinstance(target, ast.Name)]
        if not any(name in NOT_SHOWN_ASSIGNMENTS for name in names):
            continue
        for inner in ast.walk(node.value):
            if isinstance(inner, ast.Constant) and isinstance(inner.value, str):
                found.add(id(inner))
    return found

# Every language the catalogue declares must be complete; adding a language adds it here too.
# The source language is carried by the key itself, so it is not a value column.
SOURCE = CATALOG.get('source', 'ru')
REQUIRED = tuple(entry['code'] for entry in CATALOG['languages'] if entry['code'] != SOURCE)

class TestCatalog(unittest.TestCase):
    def test_languages_come_from_the_file(self):
        declared = [entry['code'] for entry in CATALOG['languages']]
        self.assertEqual(list(LANGUAGES), declared)
        self.assertIn(DEFAULT_LANGUAGE, LANGUAGES)
        for entry in CATALOG['languages']:
            for field in ('code', 'name', 'short', 'dir', 'lang'):
                self.assertTrue(entry.get(field), f'{entry["code"]} is missing {field}')
            self.assertIn(entry['dir'], ('ltr', 'rtl'))

    def test_no_language_is_missing_a_string(self):
        gaps = i18n.catalog().missing()
        self.assertEqual(gaps, [], f'{len(gaps)} missing translations, first: {gaps[:3]}')

    def test_no_arabic_tatweel_against_a_latin_word(self):
        """«الـ» glued to a Latin word loses its alef-lam on screen and reads as one mashed word.

        The shape appeared in eight strings before it was caught on a render, so it is a test now
        rather than a habit: an Arabic value may not put «الـ» directly against a Latin letter.
        """
        pattern = re.compile(r'الـ[A-Za-z0-9]')
        bad = [(key[:40], values['ar'][:60]) for key, values in CATALOG['strings'].items()
               if isinstance(values, dict) and 'ar' in values and pattern.search(str(values['ar']))]
        self.assertEqual(bad, [], f'Arabic «الـ» against a Latin word: {bad[:3]}')

    def test_no_empty_or_placeholder_free_values(self):
        for key, values in CATALOG['strings'].items():
            self.assertTrue(str(key).strip(), 'empty source string')
            for code, text in values.items():
                self.assertTrue(str(text).strip(), f'empty translation for {code}: {key[:60]}')

    def test_every_string_shown_by_code_is_in_the_catalog(self):
        missing = []
        for name in RUNTIME_MODULES:
            tree = ast.parse((c.BASE / name).read_bytes())
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                target = node.func
                called = target.id if isinstance(target, ast.Name) else getattr(target, 'attr', '')
                if called not in ('t', '_tr'):
                    continue
                for argument in node.args:
                    if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
                        if argument.value not in CATALOG['strings']:
                            missing.append((name, argument.lineno, argument.value[:60]))
        self.assertEqual(missing, [], f'strings missing from translations.json: {missing[:5]}')

    def test_every_interface_string_is_in_the_catalog(self):
        html = (c.BASE / 'ui.html').read_text(encoding='utf-8')
        texts = {text.strip() for text in re.findall(r'>([^<>]+)<', html) if re.search('[А-Яа-яЁё]', text)}
        missing = sorted(text for text in texts if text not in CATALOG['strings'])
        self.assertEqual(missing, [], f'interface text missing from translations.json: {missing[:5]}')

    def test_every_message_handed_to_the_interface_is_in_the_catalog(self):
        """A sentence the program hands back for a page to print must be a catalogue key.

        The page prints whatever the bridge returns, so a literal here reaches the
        technician in the language the code was written in, whatever he chose. Three
        such literals sat in app.py: the refusal before a restore, the busy guard, and
        the Standard Update refusal. The Russian ones were invisible in a Russian
        build and the English ones read as English on an Arabic page.
        """
        missing = []
        for name in RUNTIME_MODULES:
            tree = ast.parse((c.BASE / name).read_bytes())
            for node in ast.walk(tree):
                if not isinstance(node, ast.Dict):
                    continue
                for key, value in zip(node.keys, node.values):
                    if not (isinstance(key, ast.Constant) and key.value in ('error', 'note')):
                        continue
                    if not (isinstance(value, ast.Constant) and isinstance(value.value, str)):
                        continue
                    if len(value.value.split()) < 2:
                        continue
                    if value.value not in CATALOG['strings']:
                        missing.append((name, node.lineno, value.value[:70]))
        self.assertEqual(missing, [], f'messages outside the catalogue: {missing[:5]}')

    def test_every_error_code_string_is_in_the_catalog(self):
        """The data file the Errors view reads carries catalogue keys, not sentences."""
        data = json.loads((c.BASE / 'error_codes.json').read_text(encoding='utf-8'))
        keys = set()
        for entry in data['codes']:
            for field in ('stage', 'confidence', 'action', 'do_not_assume', 'note',
                          'boundary', 'blocking_reason'):
                if entry.get(field):
                    keys.add(entry[field])
            for domain in entry['domains']:
                for field in ('name', 'context', 'do_not', 'confidence'):
                    if domain.get(field):
                        keys.add(domain[field])
        missing = sorted(key for key in keys if key not in CATALOG['strings'])
        self.assertEqual(missing, [], f'error_codes.json strings missing from translations.json: {missing[:5]}')
        gaps = sorted((key, code) for key in keys for code in REQUIRED
                      if not str(CATALOG['strings'][key].get(code, '')).strip())
        self.assertEqual(gaps, [], f'untranslated error code strings: {gaps[:5]}')

    def test_every_checkpoint_string_is_in_the_catalog(self):
        """The checkpoint data carries catalogue keys for prose and verbatim identifiers."""
        data = json.loads((c.BASE / 'checkpoints.json').read_text(encoding='utf-8'))
        keys = set()
        for entry in data['checkpoints'].values():
            if entry.get('kind') != 'identifier' and entry.get('gloss'):
                keys.add(entry['gloss'])
            for field in ('category', 'confidence'):
                if entry.get(field):
                    keys.add(entry[field])
        for row in data['collisions']:
            keys.update(value for value in (row.get('kernel'), row.get('baseband')) if value)
        for row in data['bridge']:
            keys.update(value for field in ('progress', 'domain', 'how', 'confidence')
                        if (value := row.get(field)))
        missing = sorted(key for key in keys if key not in CATALOG['strings'])
        self.assertEqual(missing, [], f'checkpoints.json strings missing from translations.json: {missing[:5]}')
        gaps = sorted((key, code) for key in keys for code in REQUIRED
                      if not str(CATALOG['strings'][key].get(code, '')).strip())
        self.assertEqual(gaps, [], f'untranslated checkpoint strings: {gaps[:5]}')
        for entry in data['checkpoints'].values():
            if entry.get('kind') == 'identifier':
                self.assertEqual(entry['function'], entry['identifier'])
                self.assertNotIn(entry['function'], CATALOG['strings'],
                                 'an identifier is never a catalogue key')

    def test_every_data_string_in_the_new_readers_is_in_the_catalog(self):
        """The backup reader and the console carry keys, not sentences."""
        missing = []
        for name in ('backupdata.py', 'backupdata_types.py', 'commands.py', 'bootlog.py', 'nand.py'):
            tree = ast.parse((c.BASE / name).read_bytes())
            for node in ast.walk(tree):
                if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
                    continue
                if re.search('[А-Яа-яЁё]', node.value) and node.value not in CATALOG['strings']:
                    missing.append((name, node.value[:60]))
        self.assertEqual(missing, [], f'strings missing from translations.json: {missing[:5]}')

    def test_every_data_type_label_is_in_the_catalog(self):
        """A type is offered with a catalogue key, never with a sentence of its own."""
        import backupdata_types
        gaps = []
        for item in backupdata_types.labelled():
            values = CATALOG['strings'].get(item['label'])
            if not values:
                gaps.append((item['key'], item['label']))
                continue
            gaps.extend((item['key'], code) for code in REQUIRED
                        if not str(values.get(code, '')).strip())
        self.assertEqual(gaps, [], f'type labels missing from translations.json: {gaps[:5]}')
        self.assertEqual([item['key'] for item in backupdata_types.labelled()], backupdata_types.keys())

    def test_the_boot_terminal_reads_its_labels_through_the_catalog(self):
        """The reader hands the page keys, and the page reads them like any other sentence.

        These five places passed the source language straight to the screen, so the boot
        page showed Russian in every language while the catalogue held the translations.
        """
        html = (c.BASE / 'ui.html').read_text(encoding='utf-8')
        for pattern in ("T(p.mode||'Неизвестно')", "T(p.stage)", "T(row.label)",
                        "T((kinds&&kinds[r.kind])||'')",
                        "T((p.kinds&&p.kinds[row.dataset.kind])||'')"):
            self.assertIn(pattern, html, 'the boot page must read %s through the catalogue' % pattern)

    def test_the_interface_carries_no_version_number_of_its_own(self):
        """One source for the version: core.VERSION. The page has a slot, never a copy of the number."""
        import core as c
        html = (c.BASE / 'ui.html').read_text(encoding='utf-8')
        self.assertNotRegex(html, r'\d+\.\d+\.\d+', 'ui.html carries a version number of its own')
        self.assertIn('data-val="version"', html)

    def test_the_window_reports_the_packaged_version(self):
        import core as c
        from app import Studio
        self.assertEqual(Studio().state()['version'], c.VERSION)

    def test_the_russian_interface_is_not_english(self):
        """A chrome label written in Latin needs its own Russian value; the key alone is English."""
        chrome = ('WORKSPACE', 'Smart Diagnostics', 'Panic Analyzer', 'Device Toolbox',
                  'Firmware Center', 'LOCAL / UPDATE')
        for key in chrome:
            values = CATALOG['strings'][key]
            self.assertTrue(str(values.get('ru', '')).strip(), f'{key} has no Russian value')
            self.assertNotEqual(values['ru'], key, f'{key} would read English in the Russian interface')

    def test_no_latin_chrome_is_left_untranslated_for_russian(self):
        import core as c
        html = (c.BASE / 'ui.html').read_text(encoding='utf-8')
        texts = {text.strip() for text in re.findall(r'>([^<>]+)<', html)}
        brand = {'HD Recovery', 'IPSW', 'USB', 'Cryptex, МиБ'}
        gaps = sorted(text for text in texts
                      if text in CATALOG['strings'] and re.fullmatch(r'[A-Za-z0-9 /&·:.\-]+', text)
                      and text not in brand
                      and not str(CATALOG['strings'][text].get('ru', '')).strip())
        self.assertEqual(gaps, [], f'Latin chrome without a Russian value: {gaps[:5]}')

    def test_russian_direction_and_fallback(self):
        self.assertEqual(i18n.direction('ar'), 'rtl')
        self.assertEqual(i18n.direction('en'), 'ltr')
        self.assertEqual(i18n.catalog().t('Обзор', 'ar'), 'نظرة عامة')
        self.assertEqual(i18n.catalog().t('Обзор', 'xx'), 'Обзор')

    def test_adding_a_language_is_a_data_change(self):
        raw = json.loads((c.BASE / 'translations.json').read_text(encoding='utf-8'))
        raw['languages'].append({'code': 'fr', 'name': 'Français', 'short': 'FR', 'lang': 'fr', 'dir': 'ltr'})
        for values in raw['strings'].values():
            values['fr'] = values['en']
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'translations.json'
            path.write_text(json.dumps(raw, ensure_ascii=False), encoding='utf-8')
            catalog = i18n.Catalog(path)
        self.assertIn('fr', catalog.codes)
        self.assertEqual(catalog.missing(), [])
        self.assertEqual(catalog.t('Обзор', 'fr'), 'Overview')
        raw['languages'].append({'code': 'de', 'name': 'Deutsch', 'short': 'DE', 'lang': 'de', 'dir': 'ltr'})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'translations.json'
            path.write_text(json.dumps(raw, ensure_ascii=False), encoding='utf-8')
            self.assertTrue(i18n.Catalog(path).missing())


class TestRuntime(unittest.TestCase):
    def test_agreements(self):
        s = Studio()
        for lang, token in [('ru', 'необратимой потере'), ('en', 'irreversible data loss'), ('zh', '不可逆'), ('ar', 'لا رجعة فيه')]:
            self.assertIn(token, s.agreement(lang)['text'])

    def test_agreement_falls_back_for_a_new_language(self):
        s = Studio()
        self.assertEqual(s.agreement('en')['version'], AGREEMENT_VERSION)

    def test_persistence(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(c, 'DATA', Path(tmp)):
            s = Studio(); self.assertTrue(s.set_language('ar')['ok'])
            self.assertEqual(Studio().state()['language'], 'ar')
            self.assertFalse(s.set_language('../bad')['ok'])
            self.assertEqual(s.state()['language'], 'ar')

    def test_messages_follow_the_language(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(c, 'DATA', Path(tmp)):
            s = Studio()
            s.set_language('en')
            self.assertIn('Log file not found', str(self._error(c.read_log, '/missing/file.log')))
            s.set_language('ru')
            self.assertIn('Файл журнала не найден', str(self._error(c.read_log, '/missing/file.log')))

    @staticmethod
    def _error(function, *args):
        try:
            function(*args)
        except ValueError as error:
            return error
        raise AssertionError('expected a ValueError')


# A panic term is read by a technician, so a translation that loses an identifier
# sends them to the wrong part. Identifiers stay byte for byte in every language.
IDENTIFIER = re.compile(r'0x[0-9A-Fa-f]+|\b[A-Z]{1,5}[_0-9][A-Z0-9_./-]*\b|\b\d+\.\d+\b')
PANIC_TERMS = json.loads((c.BASE / 'panic_sensors_i18n.json').read_text(encoding='utf-8'))


class TestPanicTerms(unittest.TestCase):
    def test_every_row_carries_every_language(self):
        gaps = []
        for key, row in PANIC_TERMS['rows'].items():
            if row.get('identifier'):
                continue
            for code in REQUIRED:
                if not str(row.get(code, '')).strip():
                    gaps.append((key[:50], code))
        self.assertEqual(gaps, [], f'panic terms missing a language: {gaps[:5]}')

    def test_no_translation_loses_an_identifier(self):
        lost = []
        for key, row in PANIC_TERMS['rows'].items():
            if row.get('identifier'):
                continue
            needed = set(IDENTIFIER.findall(key))
            for code in REQUIRED:
                missing = needed - set(IDENTIFIER.findall(row.get(code, '')))
                if missing:
                    lost.append((key[:50], code, sorted(missing)))
        self.assertEqual(lost, [], f'identifiers lost in translation: {lost[:5]}')

    def test_an_identifier_row_is_never_translated(self):
        """An identifier is shown as written; the workbook's placeholders never reach the screen."""
        for key, row in PANIC_TERMS['rows'].items():
            if not row.get('identifier'):
                continue
            self.assertEqual(row['en'], key)
            for code in ('es', 'pt', 'vi'):
                self.assertNotIn(code, row, f'{key[:40]} is an identifier and must not carry {code}')

class TestNoRawLiterals(unittest.TestCase):
    """A string the technician reads comes from the catalogue, never from a literal.

    The completeness tests prove every key is translated; they cannot see a
    sentence typed straight into the source, which is how a Russian button label
    survived in an English dialog.
    """

    @staticmethod
    def _letters(text):
        return [ch for ch in text if ord(ch) > 127 and ch.isalpha()]

    def test_ui_source_has_no_untranslated_literal(self):
        import core as c
        html = (c.BASE / 'ui.html').read_text(encoding='utf-8')
        script = ' '.join(re.findall(r'<script[^>]*>(.*?)</script>', html, re.S))
        bad = []
        for value in re.findall(r"'([^'\n]{1,400})'|\"([^\"\n]{1,400})\"", script):
            text = value[0] or value[1]
            if not self._letters(text) or text in CATALOG['strings']:
                continue
            bad.append(text[:60])
        self.assertEqual(bad, [], f'non-ASCII literals in the interface source: {bad[:5]}')

    def test_no_source_language_literal_escapes_the_catalogue(self):
        """A Russian literal in the code is a string no language can change.

        This is the class the service watch shipped: a sentence written straight into
        servicewatch.py, shown in an Arabic window in Russian. A pattern, a docstring and
        a documentation constant are not sentences; everything else has to be a key.
        """
        bad = []
        for name in RUNTIME_MODULES:
            tree = ast.parse((c.BASE / name).read_bytes())
            skip = _docstrings(tree) | _patterns(tree) | _not_shown(tree)
            for node in ast.walk(tree):
                if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
                    continue
                if id(node) in skip or node.value in CATALOG['strings']:
                    continue
                if (name, node.value) in NOT_SHOWN:
                    continue
                if re.search('[А-Яа-яЁё]', node.value):
                    bad.append((name, node.lineno, node.value[:70]))
        self.assertEqual(bad, [], f'Russian literals outside the catalogue: {bad[:5]}')

    def test_no_english_sentence_reaches_the_page_untranslated(self):
        """A sentence in the code is English on every page but the English one.

        syslogrelay.py carried thirteen of these: the six failure sentences, the start
        and stop lines, the "sending its log" line. They are catalogue keys now, read
        through the catalogue where they are produced. This is the ratchet for the next
        one: a sentence typed into a module fails here rather than in a screenshot.
        """
        sentence = re.compile(r'^[A-ZА-ЯЁ][^\n]{2,200}[.!?:]$')
        bad = []
        for name in RUNTIME_MODULES:
            tree = ast.parse((c.BASE / name).read_bytes())
            skip = _docstrings(tree) | _patterns(tree) | _not_shown(tree)
            for node in ast.walk(tree):
                if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
                    continue
                if id(node) in skip:
                    continue
                text = node.value.strip()
                if text in CATALOG['strings'] or (name, text) in NOT_SHOWN:
                    continue
                if not sentence.match(text):
                    continue
                if len(re.findall(r'[A-Za-z]{2,}', text)) < 4:
                    continue
                if re.search(r'SELECT |PRAGMA |\\\\|%s|%d|\{', text):
                    continue
                bad.append((name, node.lineno, text[:70]))
        self.assertEqual(bad, [], f'sentences outside the catalogue: {bad[:5]}')

    def test_markup_text_is_a_catalogue_key(self):
        import core as c
        html = (c.BASE / 'ui.html').read_text(encoding='utf-8')
        markup = re.sub(r'<script[^>]*>.*?</script>|<style[^>]*>.*?</style>', ' ', html, flags=re.S)
        bad = []
        for chunk in re.findall(r'>([^<>]+)<', markup):
            text = chunk.strip()
            if not text or not self._letters(text) or text in CATALOG['strings']:
                continue
            bad.append(text[:60])
        self.assertEqual(bad, [], f'non-ASCII markup not in the catalogue: {bad[:5]}')


if __name__ == '__main__':
    unittest.main(verbosity=2)


class TestNoRawRussianInTheModules(unittest.TestCase):
    """The same rule on the Python side: a Russian literal a technician can see is a key.

    Only the modules that build text for the window are scanned; the pattern modules are not,
    because their Cyrillic is a regular expression rather than a sentence.
    """

    MODULES = ('core.py', 'extensions.py', 'app.py', 'ramdisk.py', 'devicestate.py', 'gauge.py',
               'matrix_readings.py', 'diagnostics_matrix.py', 'report.py', 'session.py')

    def test_every_russian_literal_is_a_catalogue_key(self):
        strings = CATALOG['strings']
        missing = []
        for name in self.MODULES:
            path = c.BASE / name
            if not path.exists():
                continue
            for node in ast.walk(ast.parse(path.read_bytes())):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                        and re.search(r'[\u0400-\u04FF]', node.value) and node.value not in strings:
                    missing.append('%s: %s' % (name, node.value[:60]))
        self.assertEqual(missing, [], f'{len(missing)} Russian literals are not catalogue keys: {missing[:5]}')


class TestNoRawRussianInTheScript(unittest.TestCase):
    """Every Russian literal in the page's own script has to be a catalogue key.

    A literal that is not one is shown in Russian whatever language the technician picked: the
    lookup falls back to the key itself. This is the check that catches the ones no screenshot
    happens to reach, such as an aria-label or a branch behind an error.
    """

    def test_every_cyrillic_literal_is_a_catalogue_key(self):
        html = (c.BASE / 'ui.html').read_text(encoding='utf-8')
        strings = CATALOG['strings']
        found = set()
        for match in re.finditer(r"'([^'\\\n]{1,400})'|\"([^\"\\\n]{1,400})\"|`([^`\\]{1,400})`", html):
            text = match.group(1) or match.group(2) or match.group(3) or ''
            if re.search(r'[\u0400-\u04FF]', text):
                found.add(text)
        self.assertTrue(found, 'no Russian literals found at all: the scan is broken')
        missing = sorted(text for text in found if text not in strings)
        self.assertEqual(missing, [], f'{len(missing)} Russian literals are not catalogue keys: {missing[:5]}')


class TestOneOutputBoxPerPage(unittest.TestCase):
    """A page shows each tool's output once. A second copy of the same box is markup that never fills."""

    def test_no_page_carries_the_same_output_box_twice(self):
        html = (c.BASE / 'ui.html').read_text(encoding='utf-8')
        sections = re.findall(r'<section class="page" data-view="([a-z_]+)"[^>]*>(.*?)</section>', html, re.S)
        self.assertTrue(sections, 'no page sections found')
        for name, body in sections:
            boxes = re.findall(r'data-tool-output="([a-z_]+)"', body)
            doubled = sorted({key for key in boxes if boxes.count(key) > 1})
            self.assertEqual(doubled, [], f'page {name} carries these output boxes twice: {doubled}')


class LanguageShortCodes(unittest.TestCase):
    """The switcher prints `short` beside each name, so it must be a code, not the name."""
    def test_short_is_a_code_for_every_language(self):
        import re
        table = json.loads((Path(__file__).resolve().parent / 'translations.json').read_text(encoding='utf-8'))['languages']
        for entry in table:
            self.assertRegex(entry['short'], r'^[A-Z]{2,3}$', entry['code'])
            self.assertEqual(entry['short'], entry['code'].upper(), entry['code'])


def tearDownModule():
    """A test that switches the language leaves the next module the source language."""
    i18n.set_language('ru')
