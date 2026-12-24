"""The engine's bill of materials must depend on the repository, not on the build machine.

Two builds of one commit differed once, and the only differing entry was the package list in
deps/ENGINE-VERSIONS.txt: the workflow printed `pacman -Q | grep …` over the whole machine, and
that pattern caught the MSYS2 curl and libcurl packages, which are not in the payload at all.
Their versions had moved between the two builds because the workflow refreshed the package
database first. These tests keep the shape that produced it from coming back.
"""
import re
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent
WORKFLOW = BASE / '.github' / 'workflows' / 'engine.yml'
BUILD = BASE / 'build_engine.sh'
LOCK = BASE / 'engine' / 'packages.lock'


class TestWhatKeepsThePayloadStable(unittest.TestCase):
    def test_the_package_list_is_traced_from_the_payload_not_from_the_whole_machine(self):
        """The refresh stays, because the image has no ntldd; the lock is what holds the payload
        still. What must not come back is a pattern over every installed package."""
        text = WORKFLOW.read_text(encoding='utf-8')
        self.assertNotIn('pacman -Q | grep', text)
        self.assertIn('pacman -Qo', text)

    def test_the_lock_is_reconciled_with_the_payload_and_printed_into_it(self):
        """A newer package the mirror serves is accepted and recorded; the script owns which
        differences are defects, and this checks the workflow actually calls it."""
        text = WORKFLOW.read_text(encoding='utf-8')
        self.assertIn('tools/reconcile_lock.sh', text)
        self.assertIn('--write', text)
        self.assertIn('cat "$LOCK_PLAIN"', text)
        self.assertIn('engine/packages.lock', text)
        self.assertIn("tr -d '\\r'", text)

    def test_a_moved_lock_is_recorded_on_main_without_starting_a_second_build(self):
        text = WORKFLOW.read_text(encoding='utf-8')
        self.assertIn('[skip ci]', text)
        self.assertIn('git -C "$repo_dir" push', text)


class TestBillOfMaterials(unittest.TestCase):
    def test_the_package_list_is_not_a_pattern_over_the_build_machine(self):
        text = WORKFLOW.read_text(encoding='utf-8')
        self.assertNotIn('pacman -Q | grep', text)

    def test_the_bill_of_materials_prints_the_lock_file(self):
        text = WORKFLOW.read_text(encoding='utf-8')
        self.assertIn('engine/packages.lock', text)
        self.assertIn("tr -d '\\r'", text)
        self.assertIn('cat "$LOCK_PLAIN"', text)

    def test_the_payload_packages_are_compared_with_the_lock(self):
        text = WORKFLOW.read_text(encoding='utf-8')
        self.assertIn('tools/reconcile_lock.sh', text)
        self.assertIn('pacman -Qo', text)


class TestTheLock(unittest.TestCase):
    def test_the_lock_exists_and_is_a_sorted_unique_name_version_list(self):
        lines = [line for line in LOCK.read_text(encoding='utf-8').splitlines() if line.strip()]
        self.assertTrue(lines, 'the lock is empty')
        for line in lines:
            self.assertRegex(line, r'^[A-Za-z0-9._+-]+ \d[^ ]*$')
        self.assertEqual(lines, sorted(lines), 'the lock must be sorted: it is compared with diff')
        self.assertEqual(len(lines), len(set(lines)), 'the lock has a duplicate line')

    def test_every_locked_package_is_one_the_payload_uses(self):
        names = {line.split()[0] for line in LOCK.read_text(encoding='utf-8').splitlines() if line.strip()}
        self.assertTrue(all(name.startswith('mingw-w64-ucrt-x86_64-') for name in names))
        self.assertIn('mingw-w64-ucrt-x86_64-curl', names)

    def test_no_msys2_package_that_does_not_ship_is_pinned(self):
        """`curl` and `libcurl` are the MSYS2 builds; the payload carries the ucrt64 ones."""
        names = {line.split()[0] for line in LOCK.read_text(encoding='utf-8').splitlines() if line.strip()}
        self.assertNotIn('curl', names)
        self.assertNotIn('libcurl', names)


if __name__ == '__main__':
    unittest.main()
