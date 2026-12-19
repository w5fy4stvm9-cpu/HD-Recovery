"""One reading, one number.

The booted phone's card printed the total storage as 51.6 GB while the storage card on the same
page printed 55.4 GB for the same phone, and the details panel printed the byte count itself
(55383068672) in a row whose label the catalogue had already translated. The card's number came
from a second byte base kept in its own little function; the panel had no formatter at all. A
technician reading the three has to decide which number is the phone's, and the one he would
carry to a customer is whichever he read first.

This is the ratchet for that class: the two panels that show a storage reading ask the page's own
formatter for it, and the charge row carries the same percent the ring carries.
"""
import re
import unittest

import core as c


def page():
    return (c.BASE / 'ui.html').read_text(encoding='utf-8')


def script(html):
    """The page's own code with its comments removed: a format named in a comment is not on screen."""
    code = ' '.join(re.findall(r'<script[^>]*>(.*?)</script>', html, re.S))
    return re.sub(r'/\*.*?\*/', ' ', code, flags=re.S)


class TestOneReadingOneNumber(unittest.TestCase):
    def test_the_details_panel_formats_storage_and_charge(self):
        code = script(page())
        self.assertIn("const shown=(key==='storage_total'||key==='storage_free')&&said?fmtGB(said)", code,
                      'the details panel must print the storage rows the way the storage card prints them')
        self.assertIn("key==='battery'&&said&&Number.isFinite(Number(said))?said+'%'", code,
                      'the charge row must carry the percent the battery ring carries')

    def test_the_device_card_formats_storage_with_the_page_formatter(self):
        code = script(page())
        self.assertIn("['Накопитель',fmtGB(f.storage_total)||'']", code,
                      'the device card must print the same GB the storage card prints')
        self.assertNotIn("v/1073741824).toFixed(1)+' GB'", code,
                         'a second byte base labelled GB is what made one phone read as 51.6 and 55.4 GB')


if __name__ == '__main__':
    unittest.main()


class TestTheBootTerminalSaysWhyItIsEmpty(unittest.TestCase):
    """An empty box under a title reads as a broken panel, not as an unopened file."""

    def test_the_dock_names_the_missing_record(self):
        html = page()
        dock = html[html.find('data-boot-dock'):html.find('data-boot-dock') + 900]
        self.assertIn('data-boot-empty', dock)
        self.assertIn('Запись не выбрана', dock)

    def test_a_loaded_record_takes_the_sentence_away(self):
        self.assertIn("const bootEmpty=document.querySelector('[data-boot-empty]');if(bootEmpty)bootEmpty.hidden=true;", page())


class TestEachPageNamesItself(unittest.TestCase):
    """A page's subtitle belongs to that page.

    The diagnostics page carried the error guide's subtitle, so the header said "restore error
    analysis" over a page of model, capability, battery and charging cards while the menu said
    Smart Diagnostics.
    """

    def titles(self):
        html = page()
        start = html.find('Object.assign(titles,{')
        return html[start:html.find('});', start)]

    def test_no_two_pages_share_a_subtitle(self):
        block = self.titles()
        pairs = re.findall(r'"(\w+)":\s*\["([^"]*)",\s*"([^"]*)"\]', block)
        self.assertTrue(pairs)
        seen = {}
        for name, title, subtitle in pairs:
            self.assertNotIn(subtitle, seen, f'{name} reuses the subtitle of {seen.get(subtitle)}')
            seen[subtitle] = name

    def test_the_diagnostics_page_names_its_own_content(self):
        block = self.titles()
        self.assertIn('"diagnostics": ["Smart Diagnostics", "Возможности телефона, батарея и зарядка"]', block)


class TestTheModelListLoadsWithThePage(unittest.TestCase):
    """The pick-list is a local file: the page asks for it when it opens, not on a second press."""

    def test_opening_the_page_loads_the_list(self):
        self.assertIn("if(p==='diagnostics'&&api())setTimeout(()=>loadModels(),50);", page())


class TestTheLogKeepsItsDirection(unittest.TestCase):
    """A log line is Arabic with Latin identifiers inside it, and a plain text node reorders them."""

    def test_a_log_line_isolates_its_latin_runs(self):
        html = page()
        start = html.find('function log(line){')
        body = html[start:start + 1400]
        self.assertIn('ltrText(fillKey(line.key,line.fields))', body)
        self.assertIn('ltrText(line.text)', body)
        self.assertNotIn('d.textContent=line.text', body)

    def test_a_language_switch_keeps_them_isolated(self):
        self.assertIn("el.replaceChildren(ltrText(el.dataset.fields?fillKey(", page())


class TestAVersionKeepsItsSeparator(unittest.TestCase):
    """The card showed the iOS version as 272.

    No code path here removes the separator: the value is printed as the phone sent it, and
    every row that shows it asks one function. This test pins both halves of that, so a future
    change cannot quietly drop the dot - and so that a version arriving without one is shown as
    it arrived rather than guessed into shape.
    """

    def test_the_version_is_printed_as_it_arrives(self):
        html = page()
        start = html.find('function versionText(')
        self.assertTrue(start > 0, 'the page needs one place that decides how a version is shown')
        body = html[start:html.find('\n', start)]
        self.assertIn("String(v==null?'':v).trim()", body)
        for forbidden in ('replace', 'split', 'join', 'Number(', 'parseFloat'):
            self.assertNotIn(forbidden, body, f'versionText must not reformat the value ({forbidden})')

    def test_the_device_card_and_the_details_panel_both_ask_it(self):
        html = page()
        self.assertIn("['iOS',versionText(f.version)]", html)
        self.assertIn("key==='version'?versionText(said)", html)
