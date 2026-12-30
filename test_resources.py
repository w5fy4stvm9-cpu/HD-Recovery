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
import tempfile
import unittest
from pathlib import Path

import core as c
import resources

# Files the build machine opens, never the packaged app: the release scripts read them
# on the machine that composes and checks a release, and none of them is bundled.
BUILD_MACHINE_ONLY = {
    'acceptance.py': 'checks the release folder on the build machine',
    'release_notes.py': 'composes the release notes on the build machine',
    'collect_licenses.py': 'collects the licence texts on the build machine',
    'build_reference.py': 'composes the reference tables on the build machine',
    'smoke_windows.py': 'the Windows-only smoke path, run by CI',
    'verify_release.py': 'checks a release on the build machine',
    'hash_release.py': 'writes the checksums on the build machine',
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


def runtime_modules():
    """Every module the packaged app runs: the top level, and each package beside it.

    A package was invisible here until `logintel` arrived. Its reader opens two files of its
    own, `data/logintel_links.json` and `data/logintel_links.quarantine.json`, and only the
    first one was registered, so the scan below passed while the second one was never carried
    into the build.
    """
    modules = list(Path(c.BASE).glob('*.py'))
    for package in sorted(Path(c.BASE).iterdir()):
        if package.is_dir() and (package / '__init__.py').is_file() and not package.name.startswith('.'):
            modules.extend(package.glob('*.py'))
    return sorted(modules)


def opened_in_source():
    """(module, path) for every file a runtime module opens beside itself."""
    found = []
    for module in runtime_modules():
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
        import panicsensors, panic_terms, i18n, nand, nandmatrix, panicref, ibootref
        import logintel.links as logintel_links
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
            'data/nand_matrix.json': nandmatrix.DATA,
            'data/panic_reference.json': panicref.DATA,
            'data/panic_reference_corrections.json': panicref.CORRECTIONS,
            'data/logintel_links.json': logintel_links.DATA,
            'data/logintel_links.quarantine.json': logintel_links.QUARANTINE,
        }
        known = {Path(path).resolve() for _, path in resources.files()}
        missing = sorted(name for name, path in declared.items()
                         if Path(path).resolve() not in known)
        self.assertEqual(missing, [], f'tables a module opens that are not registered: {missing}')


class TheEnginePayload(unittest.TestCase):
    """The tools the app spawns are named once, in engine/payload.txt.

    The payload is not the exe bundle, so the registry above cannot see it. This is the
    same rule applied to it: the list has one home, the engine build reads that home, and
    a tool the code spawns that the list does not name fails here. idevicesyslog.exe was
    added to the payload in 1.14.0 while machines that already had the 1.13.0 payload kept
    it for good, so the app also asks a folder on disk whether the tools are there
    (core.engine_missing); this test is the build-time half of that.
    """

    # Executables the app starts that are not in the payload, each with the reason.
    NOT_THE_PAYLOAD = {
        'HDRecovery_Setup': 'the installer the app starts, shipped beside the app',
        'bash': 'MSYS2 on the build machine, used only for a source build',
        'cmd': 'Windows itself, for the setup step',
        'powershell': 'Windows itself, for the driver step',
        'MicrosoftEdgeWebView2RuntimeInstallerX64': 'named in the sentence the app shows when the WebView2 runtime is missing; the setup runs it, never the app',
    }

    def test_every_tool_is_named_once_and_plainly(self):
        names = [name for name, _ in c.engine_tools()]
        self.assertTrue(names, 'the payload manifest names no tool')
        self.assertEqual(len(names), len(set(names)), f'two entries claim one name: {names}')
        for name in names:
            self.assertRegex(name, r'^[a-z0-9_]+$', name)
        self.assertIn('idevicesyslog', names, 'the log reader is not in the payload')

    def test_every_tool_the_code_spawns_is_in_the_manifest(self):
        named = {name for name, _ in c.engine_tools()}
        spawned = {}
        for path in sorted(Path(c.BASE).glob('*.py')):
            if path.name.startswith('test_') or path.name.startswith('_'):
                continue
            if path.name in BUILD_MACHINE_ONLY:
                continue
            text = path.read_text(encoding='utf-8')
            for found in re.findall(r"['\"]([^'\"\n]*?\.exe)['\"]", text):
                leaf = found.replace('\\', '/').split('/')[-1]
                if leaf == '.exe' or '{' in leaf or '}' in leaf:
                    continue
                spawned.setdefault(leaf[:-4], set()).add(path.name)
        unknown = sorted(name for name in spawned
                         if name not in named and name not in self.NOT_THE_PAYLOAD)
        self.assertEqual(unknown, [], f'executables the code starts that no list names: '
                                      f'{[(name, sorted(spawned[name])) for name in unknown]}')

    def test_the_engine_build_reads_the_manifest_instead_of_its_own_list(self):
        workflow = (c.BASE / '.github' / 'workflows' / 'engine.yml').read_text(encoding='utf-8')
        self.assertIn('engine/payload.txt', workflow,
                      'the engine build does not read the payload manifest')
        self.assertNotRegex(workflow, r'tools="[^"]*(idevicerestore|idevicesyslog)',
                            'the engine build carries a tool list of its own')

    def test_the_manifest_ships_inside_the_exe(self):
        names = {resources.name(folder, path) for folder, path in resources.files()}
        self.assertIn('engine/payload.txt', names,
                      'the payload manifest is not registered, so the app cannot read it')

    def test_a_folder_without_the_tools_says_which_are_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'deps' / 'bin').mkdir(parents=True)
            (Path(tmp) / 'deps' / 'bin' / 'idevicerestore.exe').write_bytes(b'x')
            gaps = c.engine_missing(tmp)
        self.assertIn('idevicesyslog', gaps)
        self.assertNotIn('idevicerestore', gaps)
        self.assertNotIn('ideviceinstaller', gaps, 'an optional tool is not a broken payload')

    def test_a_zero_byte_tool_is_not_a_tool(self):
        """An interrupted unpack leaves the right name and nothing in it.

        `is_file()` called that present, so the card said the engine was complete and the first
        spawn failed on a zero-byte exe. Presence is a file with bytes in it.
        """
        required = [name for name, needed in c.engine_tools() if needed]
        self.assertTrue(required)
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp) / 'deps' / 'bin'
            bin_dir.mkdir(parents=True)
            for name in required:
                (bin_dir / f'{name}.exe').write_bytes(b'x')
            (bin_dir / f'{required[0]}.exe').write_bytes(b'')
            gaps = c.engine_missing(tmp)
        self.assertEqual(gaps, (required[0],), 'a zero-byte tool must be named as missing')


if __name__ == '__main__':
    unittest.main()
