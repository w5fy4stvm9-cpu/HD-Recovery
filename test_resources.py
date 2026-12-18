"""The packaged exe carries every file the code opens at runtime, or the build fails.

1.21.0 shipped without `data/nand_lookup.json`: the NAND release added the table and
the code that reads it, and touched neither the PyInstaller `--add-data` list in
`BUILD_EXE.cmd` nor the self-test. On a technician's machine every capacity read
stopped at `[Errno 2] No such file or directory: ...\\_MEI...\\data\\nand_lookup.json`,
while every test passed. Two releases earlier, four tables went missing the same way.

The registry in `resources.py` is now the only list of those files. These tests fail
when a file the code opens is not in the registry, when a file in the registry is not
on disk, and when `BUILD_EXE.cmd` and the registry disagree in either direction. The
build runs this module before PyInstaller starts, so a table that is added to the code
and not to the build stops the build instead of the NAND page.
"""
import re
import unittest
from pathlib import Path

import core as c
import resources

# Files the build machine opens, never the packaged app: the release scripts read them
# on the machine that composes and checks a release, and neither is bundled.
BUILD_MACHINE_ONLY = {
    'acceptance.py': 'checks the release folder on the build machine',
    'release_notes.py': 'composes the release notes on the build machine',
}

DATA_SUFFIXES = ('.json', '.txt', '.html', '.sh', '.md')

# The three ways a module names a file beside itself: BASE / 'x', parent / 'x' / 'y',
# and with_name('x') / 'y'. A path built any other way is not covered here, which is
# why every table also has a constant the module itself declares (checked below).
READS = (
    re.compile(r"(?:BASE|parent)\s*/\s*'([^']+)'\s*/\s*'([^']+)'"),
    re.compile(r"with_name\(\s*'([^']+)'\s*\)\s*/\s*'([^']+)'"),
    re.compile(r"(?:BASE|parent)\s*/\s*'([^']+)'"),
    re.compile(r"with_name\(\s*'([^']+)'\s*\)"),
)


def registered():
    """(path under the repository, folder in the bundle) for every registered file."""
    return {(Path(path).resolve().relative_to(c.BASE).as_posix(), folder)
            for path, folder in resources.add_data()}


def collected():
    """(path under the repository, folder in the bundle) as BUILD_EXE.cmd states them."""
    script = (c.BASE / 'BUILD_EXE.cmd').read_text(encoding='utf-8')
    pairs = re.findall(r'--add-data\s+"([^"]+);([^"]+)"', script)
    return {(source.replace('\\', '/').strip(), folder.replace('\\', '/').strip())
            for source, folder in pairs}


def opened_in_source():
    """(module, path) for every file a runtime module opens beside itself."""
    found = []
    for module in sorted(Path(c.BASE).glob('*.py')):
        if module.name.startswith('test_') or module.name.startswith('_'):
            continue
        if module.name in BUILD_MACHINE_ONLY:
            continue
        text = module.read_text(encoding='utf-8')
        for pattern in READS:
            for match in pattern.finditer(text):
                parts = [part for part in match.groups() if part]
                rel = '/'.join(parts)
                if rel.endswith(DATA_SUFFIXES):
                    found.append((module.name, rel))
    return found


class TheRegistry(unittest.TestCase):
    def test_every_registered_file_is_on_disk_and_not_empty(self):
        gaps = resources.missing()
        self.assertEqual(gaps, [], f'registered files that are missing or empty: {gaps}')

    def test_no_two_entries_claim_the_same_name_in_the_bundle(self):
        names = [resources.name(folder, path) for folder, path in resources.files()]
        duplicates = sorted({name for name in names if names.count(name) > 1})
        self.assertEqual(duplicates, [], f'two files would land on one name: {duplicates}')


class TheBuild(unittest.TestCase):
    def test_the_build_carries_every_registered_file(self):
        # This is the check 1.21.0 needed: data/nand_lookup.json was registered nowhere,
        # and the build said nothing about it.
        missing = sorted(registered() - collected())
        self.assertEqual(missing, [], f'BUILD_EXE.cmd does not carry these: {missing}')

    def test_the_build_carries_nothing_the_registry_does_not_name(self):
        extra = sorted(collected() - registered())
        self.assertEqual(extra, [], f'BUILD_EXE.cmd carries files no module reads: {extra}')

    def test_the_self_test_walks_the_registry(self):
        # A hand-written list in the self-test is how a missing table stayed green before.
        text = (c.BASE / 'selftest.py').read_text(encoding='utf-8')
        self.assertIn('resources.missing()', text)


class TheCode(unittest.TestCase):
    def test_every_file_a_runtime_module_opens_is_registered(self):
        known = {rel for rel, _ in registered()}
        unregistered = sorted({(module, rel) for module, rel in opened_in_source()
                               if rel not in known})
        self.assertEqual(unregistered, [], f'files the code opens that would not ship: {unregistered}')

    def test_every_table_module_declares_is_registered(self):
        # The constants the modules resolve themselves, so a table added to a module and
        # read through its own constant cannot be missed by the scan above.
        import devicenames, devicetable, iboot, errorcodes, logcheck
        import panicsensors, panic_terms, i18n, nand, panicref, ibootref
        declared = {
            'device_names.json': devicenames.TABLE,
            'device_ids.json': devicetable.DATA,
            'chip_names.json': devicetable.NAMES,
            'iboot_codes.json': iboot.DATA,
            'error_codes.json': errorcodes.DATA,
            'checkpoints.json': logcheck.DATA,
            'panic_sensors.json': panicsensors.DATA,
            'panic_sensors_i18n.json': panic_terms.TERMS,
            'translations.json': i18n.CATALOG,
            'iboot_panic_reference.json': ibootref.data_path(),
            'data/nand_lookup.json': nand.DATA,
            'data/panic_reference.json': panicref.DATA,
            'data/panic_reference_corrections.json': panicref.CORRECTIONS,
        }
        known = {Path(path).resolve() for _, path in resources.files()}
        missing = sorted(name for name, path in declared.items()
                         if Path(path).resolve() not in known)
        self.assertEqual(missing, [], f'tables a module opens that are not registered: {missing}')


if __name__ == '__main__':
    unittest.main()
