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
