"""What the program says before the window exists.

The already-running box and the missing-runtime box are shown before Studio() is built, and the
catalogue answers in its source language until something calls set_language(). Both boxes came
out Russian in an Arabic interface because of that. This holds the line: the saved language is
in place before the first box.
"""
import json
import tempfile
import unittest
from pathlib import Path

import app
import core as c
import i18n


class StartupLanguage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.previous = c.DATA
        c.DATA = Path(self.tmp.name)
        self.saved = i18n.get_language()

    def tearDown(self):
        c.DATA = self.previous
        i18n.set_language(self.saved)
        self.tmp.cleanup()

    def save(self, language):
        (c.DATA / 'preferences.json').write_text(json.dumps({'language': language}),
                                                 encoding='utf-8')

    def test_the_running_box_speaks_the_saved_language(self):
        for language, expected in (('ar', 'HD Recovery يعمل بالفعل.'),
                                   ('en', 'HD Recovery is already running.'),
                                   ('es', 'HD Recovery ya se está ejecutando.')):
            self.save(language)
            i18n.set_language(i18n.catalog().source)
            app.speak_early_language()
            self.assertEqual(i18n.t('HD Recovery уже запущен.'), expected)

    def test_the_missing_runtime_box_speaks_it_too(self):
        self.save('ar')
        i18n.set_language(i18n.catalog().source)
        app.speak_early_language()
        said = i18n.t(app.MISSING_RUNTIME, file=app.WEBVIEW2_INSTALLER)
        self.assertNotRegex(said, r'[\u0400-\u04FF]')
        self.assertEqual(said, i18n.catalog().strings[app.MISSING_RUNTIME]['ar'].format(
            file=app.WEBVIEW2_INSTALLER))

    def test_no_saved_choice_falls_back_to_the_declared_default(self):
        i18n.set_language(i18n.catalog().source)
        app.speak_early_language()
        self.assertEqual(i18n.get_language(), app.DEFAULT_LANGUAGE)

    def test_a_language_the_catalogue_does_not_carry_is_not_adopted(self):
        self.save('xx')
        app.speak_early_language()
        self.assertEqual(i18n.get_language(), app.DEFAULT_LANGUAGE)


if __name__ == '__main__':
    unittest.main()
