"""Prepare engine: which folder the app spawns from, and what it must never do.

Two defects from the technician's machine are pinned here. The configured engine path held
nothing while a downloaded payload sat beside it, so the first press had to adopt the
payload. And the second press walked into the source build because an optional tool this
build does not ship was being counted as a reason to compile, which is what put a raw
[WinError 2] in his log.
"""
import json, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
import core as c
import app as A

VERSION_LINE = 'idevicerestore 1.0.0-276-g60192e9-dirty (libirecovery 1.4.0-10-gd767ca5)'


def make_engine(root, extra=('irecovery', 'idevice_id')):
    """A folder shaped like the payload: the two files check_engine insists on."""
    bin_ = Path(root) / 'deps/bin'
    bin_.mkdir(parents=True, exist_ok=True)
    (bin_ / 'idevicerestore.exe').write_bytes(c.MARKER + b'MZ')
    for name in extra:
        (bin_ / f'{name}.exe').write_bytes(b'MZ')
    return Path(root)


class SetupBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / 'data'
        self.data.mkdir()
        self.msys = Path(self.tmp.name) / 'msys'
        (self.msys / 'home').mkdir(parents=True)
        self.patchers = [patch.object(c, 'DATA', self.data), patch.object(c, 'MSYS', self.msys)]
        for patcher in self.patchers:
            patcher.start()
        self.spawns = []

        def fake_command(args, env=None, timeout=60):
            argv = [str(x) for x in args]
            self.spawns.append(argv[0])
            if not Path(argv[0]).is_file():
                raise FileNotFoundError(2, 'The system cannot find the file specified', argv[0])
            return 0, VERSION_LINE

        self.command = patch.object(c, 'command', fake_command)
        self.command.start()
        self.studio = A.Studio()

    def tearDown(self):
        self.command.stop()
        for patcher in self.patchers:
            patcher.stop()
        self.tmp.cleanup()

    def wait_for_job(self, timeout=10):
        deadline = time.time() + timeout
        while self.studio._busy and time.time() < deadline:
            time.sleep(0.02)

    def warn_lines(self):
        return [str(line) for line in self.studio._lines]


class TestTheFolderItSpawnsFrom(SetupBase):
    def test_a_dead_configured_path_gives_way_to_the_payload(self):
        payload = make_engine(c.payload_engine())
        stale = self.msys / 'home' / 'Hamedo Dev' / 'hd-recovery-engine'
        stale.mkdir(parents=True)
        self.studio._paths['engine'] = str(stale)
        self.studio._setup()
        self.assertEqual(Path(self.studio._paths['engine']), payload)
        self.assertTrue(self.studio._engine_ready)
        self.assertTrue(self.spawns, 'nothing was spawned, so the engine was never checked')
        self.assertTrue(all(Path(s).is_relative_to(payload) for s in self.spawns), self.spawns)

    def test_the_payload_wins_even_before_any_download(self):
        make_engine(c.payload_engine())
        self.assertEqual(c.default_engine(), c.payload_engine())


class TestTheSecondPress(SetupBase):
    def test_a_second_press_on_a_ready_engine_never_builds(self):
        make_engine(c.payload_engine())
        self.studio._paths['engine'] = str(c.payload_engine())
        self.studio._setup()
        self.spawns.clear()
        self.studio._setup()
        names = [Path(s).name for s in self.spawns]
        self.assertEqual(names, ['idevicerestore.exe'], names)
        self.assertNotIn('winget', names)
        self.assertNotIn('bash.exe', names)
        self.assertTrue(self.studio._engine_ready)

    def test_an_optional_tool_is_reported_without_blaming_the_engine(self):
        make_engine(c.payload_engine())
        self.studio._paths['engine'] = str(c.payload_engine())
        self.studio._setup()
        lines = [line for line in self.warn_lines() if 'ideviceinstaller' in line]
        self.assertTrue(lines, self.warn_lines())
        self.assertFalse(any('Подготовьте движок' in line for line in lines), lines)


class TestTheAppsPage(SetupBase):
    def test_it_refuses_with_its_own_sentence_and_does_not_ask_for_a_rebuild(self):
        make_engine(c.payload_engine())
        self.studio._paths['engine'] = str(c.payload_engine())
        self.studio._engine_ready = True
        self.studio.utility('apps')
        self.wait_for_job()
        lines = self.warn_lines()
        self.assertTrue(any('ideviceinstaller' in line for line in lines), lines)
        self.assertFalse(any('Подготовьте движок' in line for line in lines), lines)

    def test_the_state_tells_the_page_the_tool_is_absent(self):
        make_engine(c.payload_engine())
        self.studio._paths['engine'] = str(c.payload_engine())
        self.assertIn('ideviceinstaller', self.studio.state()['optional_missing'])


class TestNoRawSpawnErrors(unittest.TestCase):
    def test_a_missing_program_is_named_instead_of_a_winerror(self):
        with self.assertRaises(ValueError) as caught:
            c.command(['/nowhere/not-a-tool.exe'])
        text = str(caught.exception)
        self.assertIn('not-a-tool.exe', text)
        self.assertNotIn('WinError', text)
