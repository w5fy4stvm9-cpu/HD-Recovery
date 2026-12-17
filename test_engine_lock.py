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


class TestNoDatabaseRefresh(unittest.TestCase):
    def test_neither_the_workflow_nor_the_build_script_refreshes_the_package_database(self):
        """`pacman -Sy` makes the package set a function of the mirror's sync state and the
        clock. The runner image's own database is the pinned input instead."""
        for path in (WORKFLOW, BUILD):
            # A comment may name the command it explains; a command may not run it.
            code = [line for line in path.read_text(encoding='utf-8').splitlines()
                    if not line.strip().startswith('#')]
            text = '\n'.join(code)
            self.assertNotIn('pacman -Sy', text, f'{path.name} refreshes the package database')
            self.assertNotIn('pacman -Syu', text, f'{path.name} upgrades the package database')

    def test_the_install_step_says_why_it_does_not_refresh(self):
        text = BUILD.read_text(encoding='utf-8')
        self.assertIn('Do not add -Sy', text)


class TestBillOfMaterials(unittest.TestCase):
    def test_the_package_list_is_not_a_pattern_over_the_build_machine(self):
        text = WORKFLOW.read_text(encoding='utf-8')
        self.assertNotIn('pacman -Q | grep', text)

    def test_the_bill_of_materials_prints_the_lock_file(self):
        text = WORKFLOW.read_text(encoding='utf-8')
        self.assertIn('engine/packages.lock', text)
        self.assertIn('cat "$LOCK"', text)

    def test_the_payload_packages_are_compared_with_the_lock(self):
        text = WORKFLOW.read_text(encoding='utf-8')
        self.assertIn('diff -u "$LOCK"', text)
        self.assertIn('pacman -Qo', text)


class TestTheLock(unittest.TestCase):
    def test_the_lock_exists_and_is_a_sorted_unique_name_version_list(self):
        lines = [line for line in LOCK.read_text(encoding='utf-8').splitlines() if line.strip()]
        self.assertTrue(lines, 'the lock is empty')
        for line in lines:
            self.assertRegex(line, r'^[A-Za-z0-9._+-]+ \d[^ ]*$')
        self.assertEqual(lines, sorted(lines), 'the lock must be sorted: it is compared with diff')
        self.assertEqual(len(lines), len(set(lines)), 'the lock has a duplicate line')

    def test_no_msys2_package_that_does_not_ship_is_pinned(self):
        """`curl` and `libcurl` are the MSYS2 builds; the payload carries the ucrt64 ones."""
        names = {line.split()[0] for line in LOCK.read_text(encoding='utf-8').splitlines() if line.strip()}
        self.assertNotIn('curl', names)
        self.assertNotIn('libcurl', names)


if __name__ == '__main__':
    unittest.main()
