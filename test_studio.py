import unittest, time, tempfile
from unittest.mock import patch, Mock
from pathlib import Path
from app import Studio, AGREEMENT_VERSION
import core as c

class TestStudio(unittest.TestCase):
    def setUp(self):self.s=Studio()
    def test_demo_removed(self):
        self.assertFalse(self.s.action('demo')['ok']); self.assertIsNone(self.s.state()['device']); self.assertFalse(self.s.state()['ready']); self.assertNotIn('demo',self.s.state())
    def test_no_plan(self):self.assertFalse(self.s.restore(True,AGREEMENT_VERSION)['ok'])
    def test_busy(self):
        self.s._busy=True;self.assertFalse(self.s.action('detect')['ok']);self.assertFalse(self.s._closing())
    def test_unknown_action(self):self.assertFalse(self.s.action('arbitrary shell')['ok'])
    def test_the_watcher_names_the_engine_instead_of_the_cable(self):
        """An unprepared engine must never read as an empty USB bus: that sends the
        technician to the cable for a program that has not looked."""
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            self.s._paths['engine'] = t
            with patch.object(c, 'command') as cmd:
                self.assertEqual(self.s._watch_tick()['mode'], 'noengine')
                cmd.assert_not_called()
            self.assertEqual(self.s.state()['watch']['mode'], 'noengine')

    def test_the_watcher_reads_a_booted_phone(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            b = Path(t) / 'deps' / 'bin'; b.mkdir(parents=True)
            (b / 'irecovery.exe').write_bytes(b'')
            def fake(args, env=None, timeout=None):
                a = [str(x) for x in args]
                if a and a[0].endswith('irecovery.exe'): return 1, 'ERROR: Unable to find device'
                if a and a[0].endswith('idevice_id.exe'): return 0, 'aabbccdd' * 5
                return 1, ''
            self.s._paths['engine'] = t
            with patch.object(c, 'command', fake):
                self.assertEqual(self.s._watch_tick()['mode'], 'booted')
            self.assertEqual(self.s.state()['watch']['mode'], 'booted')
            self.s._paths['engine'] = ''

    def test_mode_check_lands_under_mode(self):
        """The window reads tools.mode. The action is called mode_check, and storing the
        reading under the action's own name left the card reading nothing, the pull
        button dead and no error anywhere: the failure this test exists for."""
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            engine = Path(t) / 'deps' / 'bin'; engine.mkdir(parents=True)
            (engine / 'irecovery.exe').write_bytes(b'')
            def fake(args, env=None, timeout=None):
                a = [str(x) for x in args]
                if a and a[0].endswith('irecovery.exe'): return 1, 'ERROR: Unable to find device'
                if a and a[0].endswith('idevice_id.exe'): return 0, 'aabbccdd' * 5
                return 1, ''
            self.s._paths['engine'] = t
            with patch.object(c, 'command', fake):
                self.assertTrue(self.s.utility('mode_check')['ok'])
                for _ in range(100):
                    time.sleep(0.05)
                    if self.s._tools.get('mode'): break
            self.assertNotIn('mode_check', self.s._tools)
            self.assertEqual(self.s._tools['mode']['mode'], 'booted')

    def test_log_cursor(self):
        seq=self.s.state()['seq'];self.s._write('new');self.assertEqual(len(self.s.state(seq)['lines']),1)
    def test_detection_failure_blocks_restore(self):
        with patch.object(self.s,'_detect',side_effect=ValueError('no phone')):
            self.s.action('detect')
            for i in range(100):
                if not self.s.state()['busy']:break
                time.sleep(.01)
        self.assertIsNone(self.s.state()['device']);self.assertFalse(self.s.state()['ready'])
    def test_restore_requires_owner_confirmation(self):
        self.s._plan=Mock(); self.s._window=Mock();self.s._window.create_confirmation_dialog.return_value=False
        with patch.object(c,'launch_restore') as launch:
            self.assertFalse(self.s.restore(True,AGREEMENT_VERSION)['ok']);launch.assert_not_called()
    def test_consent_exact_bool(self):
        self.s._plan=Mock();self.assertFalse(self.s.restore('yes',AGREEMENT_VERSION)['ok'])
    def test_agreement_available(self):
        a=self.s.agreement();self.assertEqual(a['version'],AGREEMENT_VERSION);self.assertIn('необратимой потере',a['text'])
    def test_wrong_or_missing_version_blocks(self):
        self.s._plan=Mock()
        for args in [(True,), (True,'old'), (False,AGREEMENT_VERSION)]:
            self.assertFalse(self.s.restore(*args)['ok'])
    def test_acceptance_reaches_job(self):
        self.s._plan=Mock();self.s._window=Mock();self.s._window.create_confirmation_dialog.return_value=True
        with patch.object(self.s,'_job',return_value={'ok':True}) as job:
            self.assertTrue(self.s.restore(True,AGREEMENT_VERSION)['ok']);job.assert_called_once();self.assertIsNone(self.s._plan)
if __name__=='__main__':unittest.main()


class TestRestoreLog(unittest.TestCase):
    """The log the program writes is read by itself, and every state it can be in reads as itself.

    The failure this guards against is a reading nobody computed looking like a clean one: a
    restore that wrote no log, an empty log, a log cut mid-write and a log left from an earlier
    run each have to be their own answer.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = patch.object(c, 'DATA', Path(self.tmp.name))
        patcher.start()
        self.addCleanup(patcher.stop)

    def _run(self, write=None):
        studio = Studio()
        run = c.DATA / 'sessions' / '20261227-160000'
        run.mkdir(parents=True, exist_ok=True)
        log = run / 'restore.log'
        if write is not None:
            write(log)

        class Proc:
            returncode = 0

            def poll(self):
                return 0

        studio._run_restore(Mock(), launcher=lambda plan: (Proc(), log))
        return studio

    def _leftover(self):
        run = c.DATA / 'sessions' / '20261226-140300'
        run.mkdir(parents=True, exist_ok=True)
        log = run / 'restore.log'
        log.write_text('Checkpoint FAILURE id: 0x6A6 result=100: [0]D(failed)\n', encoding='utf-8')
        return log

    def test_a_finished_restore_is_read_without_pasting_anything(self):
        studio = self._run(lambda log: log.write_text(
            'Checkpoint FAILURE id: 0x6A6 result=100: [0]D(failed)\n', encoding='utf-8'))
        record = studio.state()['run_log']
        self.assertEqual(record['state'], 'done')
        self.assertEqual(record['walk']['stopped']['code'], '0x06A6')
        self.assertFalse(record['partial'])

    def test_a_restore_that_wrote_no_log_says_so(self):
        record = self._run().state()['run_log']
        self.assertEqual(record['state'], 'missing')
        self.assertIsNone(record['walk'])

    def test_an_empty_log_is_not_a_clean_result(self):
        record = self._run(lambda log: log.write_bytes(b'')).state()['run_log']
        self.assertEqual(record['state'], 'empty')
        self.assertIsNone(record['walk'])

    def test_a_log_cut_mid_write_says_it_was_cut(self):
        record = self._run(lambda log: log.write_text(
            'Checkpoint started id: 0x06B4 (await_system_image_invert_retry)',
            encoding='utf-8')).state()['run_log']
        self.assertEqual(record['state'], 'done')
        self.assertTrue(record['partial'])
        self.assertEqual(record['walk']['stopped']['code'], '0x06B4')

    def test_a_restore_that_never_started_does_not_borrow_the_old_log(self):
        self._leftover()
        studio = Studio()
        self.assertEqual(studio.state()['run_log']['state'], 'earlier')

        def refuse(plan):
            raise ValueError('no phone')

        with self.assertRaises(ValueError):
            studio._run_restore(Mock(), launcher=refuse)
        record = studio.state()['run_log']
        self.assertEqual(record['state'], 'missing')
        self.assertIsNone(record['walk'])

    def test_a_leftover_log_is_named_as_an_earlier_run_until_it_is_read(self):
        self._leftover()
        studio = Studio()
        record = studio.state()['run_log']
        self.assertEqual(record['state'], 'earlier')
        self.assertIsNone(record['walk'])
        read = studio.read_run_log()
        self.assertTrue(read['ok'])
        self.assertEqual(read['run_log']['state'], 'done')
        self.assertTrue(read['run_log']['earlier'])
        self.assertEqual(read['run_log']['walk']['stopped']['code'], '0x06A6')

    def test_the_page_can_pick_a_log_file_without_touching_the_plan(self):
        studio = Studio()
        plan = Mock()
        studio._plan = plan
        path = Path(self.tmp.name) / 'picked.log'
        path.write_text("ERROR: device didn't accept BasebandData\n", encoding='utf-8')
        with patch.object(studio, '_dialog', return_value=str(path)):
            answer = studio.browse('logfile')
        self.assertTrue(answer['ok'])
        self.assertEqual(answer['walk']['baseband'][0]['kind'], 'rejected')
        self.assertIs(studio._plan, plan)

    def test_the_page_reads_no_restore_log_before_one_exists(self):
        studio = Studio()
        self.assertEqual(studio.state()['run_log'], {'state': 'none'})
        self.assertFalse(studio.read_run_log()['ok'])


class TestTheBridgeMethodsThePageCalls(unittest.TestCase):
    """Every method the page calls has to be callable on the instance it is given.

    1.23.21 shipped `@staticmethod def models_list(self)`: the page's `api().models_list()`
    arrived with no argument and the log said "missing 1 required positional argument: 'self'".
    A decorator that hides the instance is invisible until a technician clicks the page, so it
    is checked here instead.
    """

    def setUp(self):
        self.s = Studio()

    def test_no_bridge_method_hides_the_instance(self):
        import inspect
        bad = []
        for name in dir(Studio):
            member = inspect.getattr_static(Studio, name)
            if not isinstance(member, staticmethod):
                continue
            params = list(inspect.signature(getattr(Studio, name)).parameters)
            if params[:1] in (['self'], ['cls']):
                bad.append(name)
        self.assertEqual(bad, [], 'a staticmethod that asks for the instance the page cannot pass')

    def test_the_models_list_is_callable_the_way_the_page_calls_it(self):
        answer = self.s.models_list()
        self.assertIsInstance(answer, dict)
