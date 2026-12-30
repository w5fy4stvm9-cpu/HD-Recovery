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
import extensions as x
import app as A

VERSION_LINE = 'idevicerestore 1.0.0-276-g60192e9-dirty (libirecovery 1.4.0-10-gd767ca5)'


def make_engine(root, extra=None):
    """A folder shaped like the payload: every required tool the manifest names.

    The list comes from `engine/payload.txt` rather than from a hand-written pair, because a
    hand-written list is exactly how a fixture stops describing the payload it claims to
    describe: adding idevicepair to the manifest left this folder one tool short, and the app
    then did the right thing - it treated the engine as incomplete - while the test called that
    a second spawn.
    """
    bin_ = Path(root) / 'deps/bin'
    bin_.mkdir(parents=True, exist_ok=True)
    (bin_ / 'idevicerestore.exe').write_bytes(c.MARKER + b'MZ')
    names = extra if extra is not None else tuple(
        name for name, required in c.engine_tools()
        if required and name != 'idevicerestore')
    for name in names:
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
        # No test in this file may reach the network. The payload refresh is part of `_setup`,
        # so leaving it live made these tests describe whatever archive the release happened to
        # serve that day: once the published payload was older than the manifest in this tree,
        # the second press refreshed again and a test about a second press failed for a reason
        # that had nothing to do with the second press.
        self.patchers.append(patch.object(x, 'verified_latest_sums',
                                          side_effect=OSError('no network in this test')))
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
        # What a second press must never do is compile: the version check may run, and a
        # payload that is short an optional tool is fetched again by design (afcclient is
        # one now, so a released engine built before the Files page counts as stale until
        # the engine is rebuilt). The assertions below are the ones that matter.
        self.assertNotIn('winget', names)
        self.assertNotIn('bash.exe', names)
        self.assertEqual(set(names) - {'idevicerestore.exe'}, set(), names)
        self.assertTrue(self.studio._engine_ready)

    def test_an_optional_tool_is_reported_without_blaming_the_engine(self):
        # The optional list is named here rather than read from whatever payload the network
        # happens to serve: a test that downloads the real archive changes meaning the day the
        # archive does, and this one is about the sentence, not about the archive.
        make_engine(c.payload_engine())
        self.studio._paths['engine'] = str(c.payload_engine())
        with patch.object(c, 'missing_tools', return_value=('ideviceinstaller',)):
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


class TestDownloadProgress(unittest.TestCase):
    """The bar may only show what the server actually said."""

    class Response:
        def __init__(self, payload, length=True):
            self.payload = payload
            self.offset = 0
            self.headers = {'Content-Length': str(len(payload))} if length else {}

        def read(self, size=-1):
            chunk = self.payload[self.offset:self.offset + (size if size > 0 else len(self.payload))]
            self.offset += len(chunk)
            return chunk

        def __enter__(self): return self

        def __exit__(self, *exc): return False

    def run_with(self, length):
        import extensions as x
        payload = b'PK\x05\x06' + b'\x00' * 18
        seen = []
        import hashlib
        digest = hashlib.sha256(payload).hexdigest()
        sums = f'{digest}  {x.ENGINE_ASSET}\n'
        responses = [self.Response(sums.encode()), self.Response(payload, length)]
        def opener(req, timeout=None):
            return responses.pop(0)
        import tempfile
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        dest = Path(tmp.name) / 'engine'
        (dest / 'deps/bin').mkdir(parents=True)
        (dest / 'deps/bin/idevicerestore.exe').write_bytes(b'MZ')
        with patch.object(x.zipfile, 'ZipFile', side_effect=ValueError('not a zip')):
            with self.assertRaises(ValueError):
                x.engine_payload('owner/repo', dest, opener=opener, progress=seen.append)
        return seen

    def test_the_phases_are_reported_with_bytes_and_a_total(self):
        seen = self.run_with(True)
        phases = [s['phase'] for s in seen]
        self.assertIn('download', phases)
        self.assertIn('verify', phases)
        downloads = [s for s in seen if s['phase'] == 'download']
        self.assertTrue(downloads[-1]['done'] > 0)
        self.assertGreater(downloads[-1]['total'], 0)
        self.assertEqual(downloads[-1]['done'], downloads[-1]['total'])

    def test_no_stated_length_means_no_percentage(self):
        seen = self.run_with(False)
        downloads = [s for s in seen if s['phase'] == 'download']
        self.assertTrue(downloads)
        self.assertTrue(all(s['total'] is None for s in downloads), downloads)


class TestTheBuildIsNeverEnteredByItself(SetupBase):
    def test_a_failed_download_offers_the_build_and_ends_as_a_failure(self):
        import extensions as x
        self.studio._paths['engine'] = str(self.msys / 'home' / 'nothing-here')
        # The download is tried three times before it is called a failure, so the waits are
        # taken out here: the test is about the ending, not about waiting nine seconds.
        # The app now checks the release signature before it downloads, so the signed
        # checksums are supplied here; the test is about the download failing.
        with patch.object(x, 'verified_latest_sums',
                          return_value=('deadbeef  HDRecovery-engine.zip\n', 'primary')), \
             patch.object(x, 'engine_payload', side_effect=OSError('no network')) as payload, \
             patch.object(A.time, 'sleep', lambda seconds: None):
            with self.assertRaises(ValueError) as caught:
                self.studio._setup()
        # A job that produced no engine must not end as "Operation complete", and the build
        # is still only offered: nothing compiles without the technician's yes.
        self.assertIn('no network', str(caught.exception))
        self.assertEqual(payload.call_count, 3)
        state = self.studio.state()
        self.assertTrue(state['build_offered'])
        names = [Path(s).name for s in self.spawns]
        self.assertNotIn('winget', names)
        self.assertNotIn('bash.exe', names)
        self.assertFalse(self.studio._engine_ready)

    def test_the_offer_clears_when_the_download_works(self):
        make_engine(c.payload_engine())
        self.studio._paths['engine'] = str(self.msys / 'home' / 'nothing-here')
        self.studio._setup()
        self.assertFalse(self.studio.state()['build_offered'])

    def test_the_build_job_cannot_run_without_a_confirmation(self):
        before = len(self.spawns)
        result = self.studio.action('build_engine')
        self.assertEqual(result, {'ok': False})
        self.assertEqual(len(self.spawns), before)


class TestTheAdviceMatchesTheFailure(unittest.TestCase):
    """A checksum mismatch must not send a technician to test a cable."""

    def test_each_phase_has_its_own_advice(self):
        import i18n
        cat = i18n.catalog()
        verify = ('Остановилось на этапе «Проверяем контрольную сумму»: {error}. Скачанный файл не совпал '
                  'с опубликованной суммой. Повторите загрузку, а если это повторяется, файл в выпуске '
                  'не тот, что обещан, и его нельзя использовать.')
        download = ('Остановилось на этапе «Скачиваем готовый движок»: {error}. Проверьте подключение '
                    'и нажмите «Подготовить / проверить» ещё раз.')
        self.assertIn(verify, cat.strings)
        self.assertIn(download, cat.strings)
        # The source text is the key, so the Russian wording is the key itself.
        self.assertNotIn('подключение', verify)
        self.assertIn('подключение', download)
        for key in (verify, download):
            for code in ('en', 'zh', 'ar', 'es', 'pt', 'vi'):
                self.assertTrue(cat.strings[key].get(code), (key[:40], code))
