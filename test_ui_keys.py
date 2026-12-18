"""Every verdict-text key the page asks for exists, and every entry is asked for.

The 1.23.0 build showed the literal string `k_capacity_ratio` where a technician expects the
words "Battery health": `nandTextV(key)` looks the key up in a hidden table and falls back to
returning the key itself, so a key that is not in the table is not an error, it is text on the
screen. Three keys were in that state, and one entry, `k_m_charge`, was in the table and asked for
by nothing.

This module is the ratchet for both directions. It walks the two lookup helpers in `ui.html`,
resolves the keys built at run time against the names the code can actually produce, and fails
when the page asks for a key the table does not carry, or the table carries a key nothing asks
for. A key added to the table and never used, or used and never added, fails here instead of in a
screenshot.
"""
import json
import re
import unittest

import core as c
import gauge

TABLES = ('data-nand-text', 'data-verdict-text')

# Keys the page builds at run time. Each one is a prefix plus a name that comes from somewhere
# else, so the test has to know where: gauge.WANTED is the battery card's own list of readings,
# and the relay kinds and the group ids are the entries the tables themselves declare.
LITERAL = re.compile(r"nandTextV?\('(k_[A-Za-z0-9_]+)'\)")
PREFIXED = re.compile(r"nandTextV?\('(k_[A-Za-z0-9_]+_)'\s*\+")


def page():
    return (c.BASE / 'ui.html').read_text(encoding='utf-8')


def defined(html):
    return set(re.findall(r'data-k="(k_[A-Za-z0-9_]+)"', html))


def asked(html, table):
    keys = set(LITERAL.findall(html))
    for prefix in PREFIXED.findall(html):
        if prefix == 'k_m_':
            # The battery card turns each name gauge reports as missing into a phrase.
            keys |= {prefix + name for name in gauge.WANTED}
        else:
            # The relay kinds and the group ids are the table's own entries.
            keys |= {key for key in table if key.startswith(prefix)}
    return keys


class TestVerdictKeys(unittest.TestCase):
    def test_every_key_the_page_asks_for_is_in_the_table(self):
        html = page()
        table = defined(html)
        missing = sorted(asked(html, table) - table)
        self.assertEqual(missing, [], f'keys the page asks for and the table does not carry: {missing}')

    def test_every_key_in_the_table_is_asked_for(self):
        html = page()
        table = defined(html)
        dead = sorted(table - asked(html, table))
        self.assertEqual(dead, [], f'keys in the table that nothing asks for: {dead}')

    def test_the_battery_card_names_every_reading_the_gauge_can_report_missing(self):
        # The sentence is "The phone did not report: {list}", so a name without a phrase shows the
        # raw key in the middle of a sentence.
        html = page()
        table = defined(html)
        missing = [name for name in gauge.WANTED if 'k_m_' + name not in table]
        self.assertEqual(missing, [], f'battery readings with no phrase: {missing}')

    def test_the_lookup_falls_back_to_the_key_only_as_a_last_resort(self):
        # The fallback is why a missing key is text and not an error; this test is what makes the
        # fallback survivable. If the fallback ever starts throwing, this changes with it.
        html = page()
        self.assertIn('return n?T(n.textContent.trim()):k}', html)


if __name__ == '__main__':
    unittest.main()


# --------------------------------------------------------------------------------------------
# The page script carries no visible English sentence of its own.
#
# The state label under the phone drawing read "Waiting Phone" in every language: it was an
# object of five English strings in ui.html, pushed into the DOM, and nothing in the build
# looked at it. The Russian sweep reads runtime modules, not the page, so this is the page's
# half of the same rule.

FUNCTION_WORDS = ('of', 'for', 'the', 'in', 'to', 'is', 'not', 'and', 'with', 'from', 'this',
                  'that', 'your', 'you', 'are', 'was', 'on', 'at', 'by', 'it', 'its', 'if')

# Literals that are data, not prose: a field prefix the report prints before a value, or a
# product name the technician reads as a name. Each one is here with the reason it is not a
# sentence, and a test below fails if one of them stops appearing in the page.
DATA_LITERALS = {
    'Apple BuildManifest:': 'the field prefix the report prints before the manifest value',
    'Apple board': 'a field label the report prints, followed by the board identifier',
    'Boot RAM disk': 'the page name he confirmed stays as it is',
    'Arduino checkm8 A5': 'the page name, which is the sketch\'s own name',
    'Cryptex / Storage': 'a card title that names two things the technician knows by name',
    'Device Toolbox': 'the page name',
    'Firmware Center': 'the page name',
    'NAND Device Information': 'the page name',
    'Panic Analyzer': 'the page name',
    'Smart Diagnostics': 'the page name',
    'LOCAL / UPDATE': 'the pill in the top bar: two words the technician reads as a mode',
    'Face ID': 'the part\'s name',
    'KernelCache UUID': 'a field label with no verb: the identifier follows it',
    'Kernel slide': 'a field label with no verb',
    'Kernel text base': 'a field label with no verb',
    'Model number': 'a field label with no verb',
    'Hardware model': 'a field label with no verb',
    'Modem firmware': 'a field label with no verb',
    'Build tag': 'a field label with no verb',
    'Build style': 'a field label with no verb',
    'Board rev': 'a field label with no verb',
    'Chip rev': 'a field label with no verb',
    'Time zone': 'a field label with no verb',
    'Password protected': 'a state label of two words, no verb',
    'Update only': 'a state label of two words, no verb',
    'Bluetooth address': 'a field label with no verb',
    'Wi-Fi address': 'a field label with no verb',
    'N/A': 'the placeholder a value shows when it was not read, the same in every language',
}

LITERAL_ANY = re.compile(r"'([^'\n]{3,120})'|\"([^\"\n]{3,120})\"")


def script():
    """The page's own code, with its comments removed: a sentence in a comment is not on screen."""
    html = page()
    code = ' '.join(re.findall(r'<script[^>]*>(.*?)</script>', html, re.S))
    code = re.sub(r'/\*.*?\*/', ' ', code, flags=re.S)
    return re.sub(r'(?m)//[^\n]*$', ' ', code)


def looks_like_a_sentence(text):
    words = re.findall(r"[A-Za-z][A-Za-z'\-]*", text)
    if len(words) < 2:
        return False
    if not text[0].isupper():
        return False
    if any(ch in text for ch in '{}<>=_$'):
        return False
    # Two words are enough: "Waiting Phone" is two words, and it was on the first screen a
    # technician sees. Anything the page shows as words is a catalogue key, or it is named as
    # data above with the reason.
    return True


CATALOG = json.loads((c.BASE / 'translations.json').read_text(encoding='utf-8'))


class TestNoEnglishProseInThePage(unittest.TestCase):
    def test_the_page_script_carries_no_english_sentence(self):
        bad = []
        for first, second in LITERAL_ANY.findall(script()):
            text = (first or second).strip()
            if text in DATA_LITERALS:
                continue
            if text in CATALOG['strings']:
                continue
            if looks_like_a_sentence(text):
                bad.append(text)
        self.assertEqual(sorted(set(bad)), [],
                         'English sentences written into the page script instead of the catalogue')

    def test_the_state_labels_are_catalogue_keys(self):
        # The one label a technician reads under the phone drawing.
        html = page()
        self.assertIn("const PHONE_LABELS={none:'Ожидание телефона'", html)
        self.assertIn('lab.textContent=T(PHONE_LABELS[key])', html)
        self.assertIn('box.title=T(PHONE_LABELS[key])', html)

    def test_every_literal_named_as_data_is_still_there(self):
        html = page()
        gone = sorted(key for key in DATA_LITERALS if key not in html)
        self.assertEqual(gone, [], f'named as data and no longer in the page: {gone}')
