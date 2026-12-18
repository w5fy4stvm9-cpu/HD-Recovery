"""Release notes are composed from the changelog, so a stale copy cannot ship."""

import unittest
from pathlib import Path

import release_notes as rn

BASE = Path(__file__).resolve().parent


class Compose(unittest.TestCase):
    CHANGELOG = """## 1.2.3 - December 14, 2026

A sentence about the release that is not a bullet.

- The first bullet, which is long enough to wrap
  onto a second line and must stay one bullet.
- The second bullet.

## 1.2.2 - December 13, 2026

- An older bullet.
- Another older bullet.
"""

    ARABIC = "هذه النسخة {version} تعمل.\n\n- بند عربي.\n"

    def test_the_notes_name_the_version_and_every_bullet_of_that_version(self):
        notes = rn.compose('1.2.3', self.CHANGELOG, self.ARABIC)
        self.assertIn('HD Recovery 1.2.3', notes)
        self.assertIn('The first bullet, which is long enough to wrap onto a second line and must stay one bullet.', notes)
        self.assertIn('The second bullet.', notes)
        self.assertNotIn('An older bullet.', notes)

    def test_the_arabic_part_carries_the_version_too(self):
        notes = rn.compose('1.2.3', self.CHANGELOG, self.ARABIC)
        self.assertIn('هذه النسخة 1.2.3', notes)
        self.assertIn('Hamedo dev · حميدو ديف', notes)

    def test_a_version_with_no_changelog_entry_is_refused(self):
        with self.assertRaises(rn.NotesError):
            rn.compose('9.9.9', self.CHANGELOG, self.ARABIC)

    def test_an_entry_with_fewer_than_two_bullets_is_refused(self):
        thin = "## 1.2.3 - December 14, 2026\n\n- only one bullet.\n"
        with self.assertRaises(rn.NotesError):
            rn.compose('1.2.3', thin, self.ARABIC)

    def test_an_arabic_file_without_the_placeholder_is_refused(self):
        with self.assertRaises(rn.NotesError):
            rn.compose('1.2.3', self.CHANGELOG, 'نص عربي بلا رقم إصدار.\n')

    def test_the_shipped_arabic_file_carries_the_placeholder(self):
        text = (BASE / 'release-notes.ar.md').read_text(encoding='utf-8')
        self.assertIn('{version}', text)
        self.assertGreaterEqual(len(text.strip().splitlines()), 3)


class Shipped(unittest.TestCase):
    """The real pair, so a broken changelog or Arabic file fails here first."""

    def test_the_current_version_composes(self):
        import core
        notes = rn.compose(core.VERSION,
                           (BASE / 'CHANGELOG.md').read_text(encoding='utf-8'),
                           (BASE / 'release-notes.ar.md').read_text(encoding='utf-8'))
        self.assertIn('HD Recovery ' + core.VERSION, notes)
        self.assertGreaterEqual(notes.count('\n- '), 2)
