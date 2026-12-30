"""The release notes name what the mirror moved, and say nothing when it moved nothing.

He reads release notes when he downloads; he does not read workflow logs. So a build that accepted
a newer package says so on the release itself, in one line, and a build where nothing moved gets no
line at all rather than a sentence about nothing.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE / 'tools'))
import lock_moved_line as L  # noqa: E402

WORKFLOW = BASE / '.github' / 'workflows' / 'build.yml'
ENGINE = BASE / '.github' / 'workflows' / 'engine.yml'


class TheLine(unittest.TestCase):
    def test_one_package_moves_and_is_named_with_both_versions(self):
        line = L.line_for('mingw-w64-ucrt-x86_64-nghttp2 1.71.0-1 1.72.0-1\n')
        self.assertIn('mingw-w64-ucrt-x86_64-nghttp2 1.71.0-1 to 1.72.0-1', line)
        self.assertTrue(line.startswith('- '))

    def test_three_packages_are_one_line(self):
        text = ('a 1.0-1 1.1-1\nb 2.0-1 2.1-1\nc 3.0-1 3.1-1\n')
        line = L.line_for(text)
        self.assertEqual(line.count('\n'), 0)
        for name in ('a 1.0-1 to 1.1-1', 'b 2.0-1 to 2.1-1', 'c 3.0-1 to 3.1-1'):
            self.assertIn(name, line)

    def test_nothing_moved_is_no_line_at_all(self):
        self.assertEqual(L.line_for(''), '')
        self.assertEqual(L.line_for('\n\n'), '')
        self.assertEqual(L.line_for('not three fields\n'), '')

    def test_a_repeated_package_is_named_once(self):
        line = L.line_for('a 1.0-1 1.1-1\na 1.0-1 1.1-1\n')
        self.assertEqual(line.count('a 1.0-1 to 1.1-1'), 1)

    def test_a_long_list_is_cut_and_counted(self):
        text = '\n'.join('p%d 1.0-1 1.1-1' % n for n in range(20)) + '\n'
        line = L.line_for(text)
        self.assertIn('and 8 more', line)
        self.assertLess(len(line), 900)


class Appending(unittest.TestCase):
    def test_the_line_is_added_under_the_composed_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            notes = Path(tmp) / 'notes.md'
            notes.write_text('# Notes\n\n- a bullet\n', encoding='utf-8')
            moved = Path(tmp) / 'lock-moved.txt'
            moved.write_text('pkg 1.0-1 1.1-1\n', encoding='utf-8')
            L.append(moved, notes)
            text = notes.read_text(encoding='utf-8')
            self.assertTrue(text.startswith('# Notes'))
            self.assertIn('- a bullet', text)
            self.assertIn('pkg 1.0-1 to 1.1-1', text)

    def test_nothing_moved_leaves_the_notes_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            notes = Path(tmp) / 'notes.md'
            notes.write_text('# Notes\n', encoding='utf-8')
            moved = Path(tmp) / 'lock-moved.txt'
            moved.write_text('', encoding='utf-8')
            self.assertEqual(L.append(moved, notes), '')
            self.assertEqual(notes.read_text(encoding='utf-8'), '# Notes\n')

    def test_the_line_lands_at_the_end_of_the_english_bullets(self):
        """The composed notes are title, bullets, the Arabic block, the signature: an English
        bullet belongs with the English bullets, not after the signature."""
        with tempfile.TemporaryDirectory() as tmp:
            notes = Path(tmp) / 'notes.md'
            notes.write_text('# Title\n\n- one\n- two\n\nالمقدمة\n\n- عربي\n\nSignature\n',
                             encoding='utf-8')
            moved = Path(tmp) / 'lock-moved.txt'
            moved.write_text('pkg 1.0-1 1.1-1\n', encoding='utf-8')
            L.append(moved, notes)
            lines = notes.read_text(encoding='utf-8').splitlines()
            self.assertEqual(lines[3], '- two')
            self.assertIn('pkg 1.0-1 to 1.1-1', lines[4])
            self.assertIn('المقدمة', lines[6])
            self.assertEqual(lines[-1], 'Signature')

    def test_a_missing_report_is_not_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            notes = Path(tmp) / 'notes.md'
            notes.write_text('# Notes\n', encoding='utf-8')
            self.assertEqual(L.append(Path(tmp) / 'absent.txt', notes), '')
            self.assertEqual(notes.read_text(encoding='utf-8'), '# Notes\n')

    def test_the_command_line_writes_the_file_and_says_what_it_did(self):
        with tempfile.TemporaryDirectory() as tmp:
            notes = Path(tmp) / 'notes.md'
            notes.write_text('# Notes\n', encoding='utf-8')
            moved = Path(tmp) / 'lock-moved.txt'
            moved.write_text('pkg 1.0-1 1.1-1\n', encoding='utf-8')
            done = subprocess.run([sys.executable, str(BASE / 'tools' / 'lock_moved_line.py'),
                                   str(moved), str(notes)], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn('pkg 1.0-1 to 1.1-1', done.stdout)
            self.assertIn('pkg 1.0-1 to 1.1-1', notes.read_text(encoding='utf-8'))


class Wiring(unittest.TestCase):
    def test_the_engine_build_keeps_the_note_out_of_the_payload(self):
        text = ENGINE.read_text(encoding='utf-8')
        self.assertIn('--report', text)
        self.assertIn('artifact_name }}-lock', text)
        self.assertIn('release/lock-moved.txt', text)

    def test_the_release_names_what_moved_before_it_publishes(self):
        text = WORKFLOW.read_text(encoding='utf-8')
        self.assertIn('tools/lock_moved_line.py', text)
        self.assertIn('hd-recovery-engine-lock', text)
        # The command, not the words: the workflow mentions "gh release create" in a comment near
        # the top, and comparing against the first occurrence of the phrase measured the comment
        # instead of the step - which is why this test failed on a workflow that is in the right
        # order. A line that starts the command is the command.
        import re
        command = re.search(r'(?m)^\s*gh release create\b', text)
        self.assertIsNotNone(command, 'the workflow no longer runs gh release create')
        self.assertLess(text.index('tools/lock_moved_line.py'), command.start())

    def test_no_separate_review_job_was_added(self):
        """The line belongs in the notes he already reads, not in another job he has to watch."""
        text = WORKFLOW.read_text(encoding='utf-8')
        self.assertNotIn('lock review', text.lower())


if __name__ == '__main__':
    unittest.main()
