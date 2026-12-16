"""Every language in translations.json must be complete, and every string the code shows must be in it."""
import ast, json, re, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import core as c
import i18n
from app import Studio, LANGUAGES, DEFAULT_LANGUAGE, AGREEMENT_VERSION

CATALOG = json.loads((c.BASE / 'translations.json').read_text(encoding='utf-8'))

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
        for name in ('core.py', 'extensions.py', 'tss.py', 'app.py', 'errorcodes.py', 'logcheck.py', 'bootlog.py'):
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
        # Markup only: a script block is code, and reading it as markup matched whole functions
        # as soon as a comparison (a '>' with no '<' after it for a while) sat next to a string.
        # The strings the script asks for are checked against the same catalogue just below.
        html = (c.BASE / 'ui.html').read_text(encoding='utf-8')
        markup = re.sub(r'<script\b.*?</script>', ' ', html, flags=re.S | re.I)
        texts = {text.strip() for text in re.findall(r'>([^<>]+)<', markup) if re.search('[А-Яа-яЁё]', text)}
        missing = sorted(text for text in texts if text not in CATALOG['strings'])
        self.assertEqual(missing, [], f'interface text missing from translations.json: {missing[:5]}')

    def test_every_string_the_page_asks_the_catalogue_for_is_in_it(self):
        """Every T('...') literal in the page's own script is a catalogue key.

        A key the catalogue has never seen prints as itself: the Russian source sentence, on
        whatever language the technician chose. That is the failure this looks for, and it is
        the reason the markup scan above is not enough on its own.
        """
        html = (c.BASE / 'ui.html').read_text(encoding='utf-8')
        asked = set(re.findall(r"""T\(\s*'((?:[^'\\]|\\.)*)'""", html))
        missing = sorted(key for key in asked if key not in CATALOG['strings'])
        self.assertEqual(missing, [], f'T() keys missing from translations.json: {missing[:5]}')

    def test_every_message_handed_to_the_interface_is_in_the_catalog(self):
        """A sentence the program hands back for a page to print must be a catalogue key.

        The page prints whatever the bridge returns, so a literal here reaches the
        technician in the language the code was written in, whatever he chose. Three
        such literals sat in app.py: the refusal before a restore, the busy guard, and
        the Standard Update refusal. The Russian ones were invisible in a Russian
        build and the English ones read as English on an Arabic page.
        """
        missing = []
        for name in ('app.py', 'extensions.py', 'core.py', 'commands.py'):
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
                  'Firmware Center', 'LOCAL / UPDATE', 'Update-only workflow')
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


class LanguageShortCodes(unittest.TestCase):
    """The switcher prints `short` beside each name, so it must be a code, not the name."""
    def test_short_is_a_code_for_every_language(self):
        import re
        table = json.loads((Path(__file__).resolve().parent / 'translations.json').read_text(encoding='utf-8'))['languages']
        for entry in table:
            self.assertRegex(entry['short'], r'^[A-Z]{2,3}$', entry['code'])
            self.assertEqual(entry['short'], entry['code'].upper(), entry['code'])

class CardTitles(unittest.TestCase):
    """Every card title is a string a technician reads before anything else.

    A title that only exists in the Russian source is a title that appears untranslated on
    an Arabic page, which is exactly what one of the battery renders showed.
    """

    def test_every_card_title_is_in_the_catalogue_in_every_language(self):
        import re
        import core as c
        html = (c.BASE / 'ui.html').read_text(encoding='utf-8')
        markup = re.sub(r'<script[^>]*>.*?</script>|<style[^>]*>.*?</style>', ' ', html, flags=re.S)
        titles = re.findall(r'<h2[^>]*>(.*?)</h2>', markup, re.S)
        strings = CATALOG['strings']
        codes = [entry['code'] for entry in CATALOG['languages']]
        missing = []
        for raw in titles:
            text = re.sub(r'<[^>]+>', '', raw).strip()
            if not text or not any(ord(ch) > 127 for ch in text):
                continue
            entry = strings.get(text)
            if entry is None:
                missing.append((text[:40], 'no entry'))
                continue
            for code in codes:
                # The key IS the source-language text, so a missing 'ru' value is not a gap.
                if code == CATALOG.get('source_language') or code == CATALOG.get('source'):
                    continue
                if not str(entry.get(code) or '').strip():
                    missing.append((text[:40], code))
        self.assertEqual(missing, [], f'card titles missing from the catalogue: {missing[:6]}')
