import json, os, sys, tempfile, time, unittest, zipfile, plistlib, hashlib
from pathlib import Path
from unittest.mock import patch, Mock
from dataclasses import replace
import core as c
import i18n
import extensions as x
from app import Studio, AGREEMENT_VERSION
from selftest import run_selftest, SYNTHETIC

class ReleaseChecks(unittest.TestCase):
    def test_missing_window_blocks_restore(self):
        s=Studio();s._plan=Mock();self.assertFalse(s.restore(True,AGREEMENT_VERSION)['ok'])
    def test_packaged_resource_check(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'report.json';self.assertEqual(run_selftest(p),0);d=json.loads(p.read_text());self.assertEqual(d['checks']['cryptex_mib'],6733);self.assertTrue(d['ok'])
    def test_log_discovery(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);(root/'iPhoneUpdater.log').write_text(SYNTHETIC);(root/'Firmware').mkdir();(root/'Firmware'/'unrelated.log').write_text('x')
            with patch.object(c,'candidate_roots',return_value=[root]):self.assertEqual(c.discover_logs(),[(root/'iPhoneUpdater.log').resolve()])
    def test_end_to_end_preflight_with_mock_device(self):
        d=c.Device(0x123456,'iPhone12,1','n104ap','iPhone 11')
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);log=root/'update.log';log.write_text(SYNTHETIC);fw=root/'fw.ipsw';exe=root/'engine.exe';exe.write_bytes(b'engine')
            m={'SupportedProductTypes':[d.product],'ProductVersion':'27.2.1','ProductBuildVersion':'24B156','BuildIdentities':[{'Info':{'DeviceClass':d.board,'RestoreBehavior':'Update','Variant':'Customer Upgrade Install (IPSW)','Cryptex1,SystemOSSize':5892}}]}
            with zipfile.ZipFile(fw,'w') as z:z.writestr('BuildManifest.plist',plistlib.dumps(m))
            row={'filesize':fw.stat().st_size,'sha256sum':hashlib.sha256(fw.read_bytes()).hexdigest()}
            signed=c.tss.Signing(True,0,'SUCCESS','27.2.1','24B156',d.product,d.board,4096,'2026-12-12T00:00:00+00:00')
            with patch.object(c,'check_engine'),patch.object(c,'get_device',return_value=d),patch.object(c,'sign_info',return_value=row),patch.object(c,'engine_bin',return_value=exe),patch.object(c,'command',return_value=(0,'Found device in Recovery mode\niPhone12,1')) as cmd,patch.object(c,'DATA',root),patch.object(c.tss,'require',return_value=signed) as gate:
                plan=c.make_plan(root,fw,log);self.assertEqual(plan.value,6733);self.assertIn('--no-action',cmd.call_args.args[0]);self.assertEqual(plan.signing,signed);gate.assert_called_once();c.revalidate(plan);self.assertEqual(gate.call_count,2)
                log.write_text(SYNTHETIC+'\nchanged');self.assertRaises(ValueError,c.revalidate,plan)
    def test_restore_result_does_not_claim_user_data(self):
        s=Studio()
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'restore.log';p.write_text('Done sending Cryptex1,SystemOS\nStatus: Restore Finished\n');proc=Mock();proc.poll.return_value=0;proc.returncode=0
            s._run_restore(Mock(),lambda plan:(proc,p));self.assertIn(i18n.t('Restore Finished · проверьте загрузку и данные'),s.state()['result']);self.assertEqual(s.state()['progress'],100)
            proc.returncode=1;s._run_restore(Mock(),lambda plan:(proc,p));self.assertIn('1',s.state()['result']);self.assertIsNone(s.state()['progress'])
    def test_normal_info_fields(self):
        def output(root,name,args=(),timeout=30):
            if name=='idevice_id':return 'a'*40
            return {'ProductType':'iPhone12,1','ProductVersion':'27.2.1','BatteryCurrentCapacity':'81','TotalDataAvailable':'1000','TotalDiskCapacity':'2000'}.get(args[-1],'Unavailable')
        with patch.object(x,'run',side_effect=output):
            result=x.normal_info('engine');self.assertEqual(result['ProductType'],'iPhone12,1');self.assertEqual(result['BatteryCurrentCapacity'],81)
    def test_every_table_the_code_opens_is_in_the_packaged_exe(self):
        # The four tables below were left out of the PyInstaller --add-data list while every
        # name and iBoot code answered "not in any table" and the self-test stayed green,
        # because the self-test checked a hand-written list instead of what the code opens.
        import devicenames, devicetable, iboot, errorcodes, logcheck, panicsensors, panic_terms, i18n
        tables={'device_names.json':devicenames.TABLE,'device_ids.json':devicetable.DATA,
                'chip_names.json':devicetable.NAMES,'iboot_codes.json':iboot.DATA,
                'error_codes.json':errorcodes.DATA,'checkpoints.json':logcheck.DATA,
                'panic_sensors.json':panicsensors.DATA,'panic_sensors_i18n.json':panic_terms.TERMS,
                'translations.json':i18n.CATALOG}
        script=(c.BASE/'BUILD_EXE.cmd').read_text(encoding='utf-8')
        for name,path in tables.items():
            self.assertIn('--add-data "%s;."'%Path(path).name,script,name)

    def test_mode_commands_target_single_device(self):
        def listing(root,name,args=(),timeout=30):
            return 'a'*40 if name=='idevice_id' else 'OK'
        calls=[]
        def fake_command(args,env=None,timeout=60):
            calls.append([str(a) for a in args]);return 0,'OK'
        with patch.object(x,'run',side_effect=listing),patch.object(x.c,'command',side_effect=fake_command), \
             patch.object(x,'tool',side_effect=lambda root,name: Path(name+'.exe')):
            x.change_mode('engine','enter_recovery')
        # The single device id the listing found is the one handed to ideviceenterrecovery.
        self.assertEqual(Path(calls[-1][0]).name,'ideviceenterrecovery.exe')
        self.assertEqual(calls[-1][1],'a'*40)
        with patch.object(x,'normal_id',return_value='a'*40),patch.object(x,'run',return_value='OK') as r:
            x.change_mode('engine','restart');self.assertEqual(r.call_args.args[1:3],('idevicediagnostics',['-u','a'*40,'restart']))
    def test_backup_manifest_verification(self):
        with tempfile.TemporaryDirectory() as t,patch.object(x,'normal_id',return_value='a'*40),patch.object(x,'run',return_value='true'),patch.object(x,'tool',return_value=Path('idevicebackup2.exe')):
            dest=Path(t)/'backup'
            def fake(*args,**kwargs):
                p=dest/'phone';p.mkdir();(p/'Manifest.plist').write_bytes(plistlib.dumps({'IsEncrypted':True}));proc=Mock();proc.wait.return_value=0;return proc
            with patch.object(x.subprocess,'Popen',side_effect=fake) as start:
                self.assertTrue(x.encrypted_backup('engine',dest)['encrypted']);self.assertIn('--full',start.call_args.args[0])
    def test_catalog_and_updates_mock(self):
        class R:
            def __init__(self,v):self.v=v
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self,*args):return json.dumps(self.v).encode()
        with patch('urllib.request.urlopen',return_value=R({'firmwares':[{'version':'27.2.1','buildid':'24B156','signed':True}]})):
            self.assertTrue(x.catalog('iPhone12,1')[0]['signed'])
        with patch('urllib.request.urlopen',return_value=R([{'tag_name':'v9.0.0','draft':False,'prerelease':True,'published_at':'2026-01-01','assets':[{'name':n,'state':'uploaded','size':1} for n in ('HDRecovery_Setup.exe','SHA256SUMS.txt')]}])):
            self.assertTrue(x.release_check('w5fy4stvm9-cpu/HD-Recovery')['newer'])
    def test_firmware_inventory(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'fw.ipsw'
            with zipfile.ZipFile(p,'w') as z:z.writestr('BuildManifest.plist',plistlib.dumps({'ProductVersion':'27.2.1','ProductBuildVersion':'24B156','SupportedProductTypes':['iPhone12,1']}))
            with patch.object(c,'discover_ipsw',return_value=[p]):self.assertEqual(x.firmware_inventory()[0]['build'],'24B156')
    def test_backend_ui_versions(self):
        # The packaging files carry the number; the window reads it from the running application.
        for name in ('BUILD_EXE.cmd','BUILD_SETUP.cmd','HDRecovery.iss','version_info.txt'):
            self.assertIn(c.VERSION,(c.BASE/name).read_text(encoding='utf-8'),name)
        page=(c.BASE/'ui.html').read_text(encoding='utf-8')
        self.assertIn('data-val="version"',page)
        self.assertNotRegex(page,r'\d+\.\d+\.\d+','ui.html must not carry a version number of its own')
    def test_cryptex_launch_environment_and_command_mock(self):
        from types import SimpleNamespace
        d=c.Device(0x123456,'iPhone12,1','n104ap','iPhone 11');f=c.Firmware('27.2.1','24B156','Customer Upgrade Install (IPSW)',5892)
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=c.Plan(d,f,6733,root/'fw.ipsw',root/'log',root/'engine','hash',(1,2),'hash')
            with patch.object(c,'DATA',root),patch.object(c,'os',SimpleNamespace(name='nt')),patch.object(c,'revalidate') as rv,patch.object(c,'env_for',return_value={'PATH':'test'}),patch.object(c.subprocess,'Popen',return_value=Mock()) as proc:
                c.launch_restore(p);rv.assert_called_once_with(p);args=proc.call_args.args[0];env=proc.call_args.kwargs['env']
                self.assertEqual(env[c.MARKER.decode()],'6733');self.assertIn(hex(d.ecid),args);self.assertIn(f.variant,args);self.assertNotIn('--erase',args);self.assertNotIn('--no-input',args)
    def test_standard_launch_no_override_mock(self):
        from types import SimpleNamespace
        d=c.Device(0x123456,'iPhone12,1','n104ap','iPhone 11');f=c.Firmware('27.2.1','24B156','Customer Upgrade Install (IPSW)',5892)
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);log=root/'log';log.write_text('unknown error');p=c.Plan(d,f,0,root/'fw.ipsw',log,root/'engine','hash',(1,2),'hash')
            with patch.object(c,'DATA',root),patch.object(x,'os',SimpleNamespace(name='nt')),patch.object(c,'revalidate'),patch.object(c,'env_for',return_value={'PATH':'test'}),patch.object(x.subprocess,'Popen',return_value=Mock()) as proc:
                x.launch_standard(p);self.assertNotIn(c.MARKER.decode(),proc.call_args.kwargs['env']);self.assertNotIn('--erase',proc.call_args.args[0])

class UpdateChecks(unittest.TestCase):
    REPO='w5fy4stvm9-cpu/HD-Recovery'
    def release(self,tag,preview=True,**changes):
        d={'tag_name':tag,'draft':False,'prerelease':preview,'published_at':'2026-12-07T00:00:00Z','assets':[{'name':n,'state':'uploaded','size':1} for n in ('HDRecovery_Setup.exe','SHA256SUMS.txt')]}
        d.update(changes);return d
    def response(self,obj):
        m=Mock();m.__enter__=Mock(return_value=m);m.__exit__=Mock(return_value=False);m.read.return_value=json.dumps(obj).encode();return m
    def check(self,rows):
        with patch('urllib.request.urlopen',return_value=self.response(rows)) as req:
            out=x.release_check(self.REPO)
            self.assertEqual(req.call_args.args[0].full_url,'https://api.github.com/repos/w5fy4stvm9-cpu/HD-Recovery/releases?per_page=100&page=1')
            return out
    def test_preview_found(self):
        # Anchored to the running version, so a version bump cannot make this stale.
        major,minor,patch=(int(part) for part in c.VERSION.split('.'))
        stable=f'v{major}.{minor}.{patch+1}';preview=f'v{major}.{minor}.{patch+2}'
        r=self.check([self.release(stable,False),self.release(preview)]);self.assertTrue(r['newer']);self.assertTrue(r['prerelease']);self.assertEqual(r['latest'],preview)
    def test_numeric_sort_and_stable(self):
        r=self.check([self.release('v1.9.9'),self.release('v1.10.0',False)]);self.assertEqual(r['latest'],'v1.10.0');self.assertFalse(r['prerelease'])
    def test_draft_missing_assets_bad_tag(self):
        r=self.check([self.release('v9.0.0',draft=True),self.release('v8.0.0',assets=[]),self.release('v7.0.0',published_at=None),self.release('v6.0.0-rc1'),self.release('v1.2.2')]);self.assertEqual(r['latest'],'v1.2.2');self.assertFalse(r['newer'])
    def test_no_release(self):
        r=self.check([]);self.assertEqual(r['status'],'no_eligible_release');self.assertIsNone(r['latest'])
    def test_invalid_repo_no_network(self):
        with patch('urllib.request.urlopen') as req:
            with self.assertRaises(ValueError):x.release_check('other/repo')
            req.assert_not_called()
    def test_malformed_and_network_failure(self):
        with patch('urllib.request.urlopen',return_value=self.response({'message':'error'})):
            with self.assertRaises(ValueError):x.release_check(self.REPO)
        with patch('urllib.request.urlopen',side_effect=OSError('offline')):
            with self.assertRaises(OSError):x.release_check(self.REPO)
    def test_pagination(self):
        with patch('urllib.request.urlopen',side_effect=[self.response([self.release('v1.0.0')]*100),self.response([self.release('v2.0.0')])]) as req:
            self.assertEqual(x.release_check(self.REPO)['latest'],'v2.0.0');self.assertEqual(req.call_count,2);self.assertTrue(req.call_args.args[0].full_url.endswith('page=2'))
    def test_browser_safe_destination(self):
        s=Studio()
        with patch('app.webbrowser.open',return_value=True) as w:
            s._tools['updates']={'latest':'v1.2.3','page':'https://evil.test'};self.assertTrue(s.open_release_page()['ok']);w.assert_called_with('https://github.com/w5fy4stvm9-cpu/HD-Recovery/releases/tag/v1.2.3')
            s._tools['updates']={'latest':'../../evil'};self.assertTrue(s.open_release_page()['ok']);w.assert_called_with('https://github.com/w5fy4stvm9-cpu/HD-Recovery/releases')
            s._busy=True;self.assertFalse(s.open_release_page()['ok']);self.assertEqual(w.call_count,2)
    def test_official_packaged_config(self):
        self.assertEqual(json.loads((c.BASE/'release_config.json').read_text(encoding='utf-8'))['github_repository'],self.REPO)
    def test_background_update_does_not_change_recovery_state(self):
        s=Studio();p=Mock();s._plan=p;s._busy=True
        with patch.object(x,'update_check',return_value={'status':'update_available','newer':True,'verified':True,'signed_by':'primary','latest':'v1.2.3'}):
            self.assertTrue(s.check_updates()['ok'])
            for _ in range(100):
                if not s._update_checking:break
                time.sleep(.01)
            self.assertIs(s._plan,p);self.assertTrue(s._busy);self.assertTrue(s.state()['tools']['updates']['newer'])
        with patch.object(x,'update_check',side_effect=OSError('offline')):
            self.assertTrue(s.check_updates()['ok'])
            for _ in range(100):
                if not s._update_checking:break
                time.sleep(.01)
            self.assertEqual(s.state()['tools']['updates']['status'],'check_failed');self.assertIs(s._plan,p)


class UpdatePreferences(unittest.TestCase):
    """The update check is the user's to turn off, and it never speaks over a running job."""
    def test_sums_entry_reads_published_lines(self):
        text='a'*64+'  HDRecovery_Setup.exe\n'+'b'*64+' *HDRecovery.exe\r\n'
        self.assertEqual(x.sums_entry(text,'HDRecovery_Setup.exe'),'a'*64)
        self.assertEqual(x.sums_entry(text,'HDRecovery.exe'),'b'*64)
        self.assertIsNone(x.sums_entry(text,'other.exe'))
        self.assertIsNone(x.sums_entry('nothex  HDRecovery.exe','HDRecovery.exe'))
        self.assertIsNone(x.sums_entry(None,'HDRecovery.exe'))
        self.assertIsNone(x.sums_entry(text,None))
    def test_release_sums_rejects_a_tag_that_is_not_a_version(self):
        with patch('urllib.request.urlopen') as req:
            for tag in ('../../evil','v1.2','latest',None):
                with self.assertRaises(ValueError):x.release_sums(tag)
            req.assert_not_called()
    def test_check_can_be_turned_off_and_stays_off(self):
        with tempfile.TemporaryDirectory() as t:
            with patch.object(c,'DATA',Path(t)):
                s=Studio();self.assertTrue(s.state()['update_check'])
                with patch.object(x,'release_check') as check:
                    self.assertTrue(s.set_update_check(False)['ok'])
                    self.assertFalse(s.state()['update_check'])
                    self.assertEqual(s.check_updates(),{'ok':False,'skipped':True,'reason':'disabled'})
                    check.assert_not_called()
                s.set_language('ru')
                saved=json.loads((Path(t)/'preferences.json').read_text(encoding='utf-8'))
                self.assertFalse(saved['update_check']);self.assertEqual(saved['language'],'ru')
                self.assertFalse(Studio().state()['update_check'])
                s.set_language('en')
    def test_badge_stays_hidden_while_busy_or_connected(self):
        s=Studio();self.assertTrue(s.state()['updates_visible'])
        s._busy=True;self.assertFalse(s.state()['updates_visible'])
        s._busy=False;s._device=c.Device(1,'iPhone12,1','n104ap','iPhone 11');self.assertFalse(s.state()['updates_visible'])
        s._device=None;self.assertTrue(s.state()['updates_visible'])


class ReleaseChecksums(unittest.TestCase):
    """The published checksum file lists every artifact the release ships."""
    def test_checksum_file_lists_every_published_artifact(self):
        import hash_release
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);(root/'dist').mkdir();(root/'release').mkdir()
            (root/'dist'/'HDRecovery.exe').write_bytes(b'app');(root/'release'/'HDRecovery_Setup.exe').write_bytes(b'setup')
            with patch.object(hash_release,'__file__',str(root/'hash_release.py')),patch.object(sys,'argv',['hash_release.py']):hash_release.main()
            lines=(root/'release'/'SHA256SUMS.txt').read_text(encoding='ascii').strip().splitlines()
        self.assertEqual(len(lines),2)
        self.assertEqual(lines[0],hashlib.sha256(b'app').hexdigest()+'  HDRecovery.exe')
        self.assertEqual(lines[1],hashlib.sha256(b'setup').hexdigest()+'  HDRecovery_Setup.exe')
    def test_checksum_file_refuses_an_incomplete_build(self):
        import hash_release
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);(root/'dist').mkdir();(root/'release').mkdir();(root/'dist'/'HDRecovery.exe').write_bytes(b'app')
            with patch.object(hash_release,'__file__',str(root/'hash_release.py')),patch.object(sys,'argv',['hash_release.py']):
                with self.assertRaises(SystemExit):hash_release.main()
            self.assertFalse((root/'release'/'SHA256SUMS.txt').exists())


class TestEnginePayloadConfig(unittest.TestCase):
    """The size in the Settings paragraph and the confirmation comes from this file.

    A missing number would reach a technician as "({size} MB)", so the build refuses
    to pass without one, and without the hash the release is expected to carry.
    """

    def test_the_payload_size_is_recorded(self):
        # Only the size lives here: the Settings sentence needs it before any download.
        # The hash is not duplicated into the repo, because a second copy of a hash that
        # the release itself publishes can only rot. SHA256SUMS.txt is the source of truth.
        import json
        cfg = json.loads((c.BASE / 'release_config.json').read_text(encoding='utf-8'))
        self.assertIsInstance(cfg.get('engine_bytes'), int)
        self.assertGreater(cfg['engine_bytes'], 1_000_000)
        self.assertNotIn('engine_sha256', cfg)

class TestBuildScriptExpectations(unittest.TestCase):
    def test_the_build_script_does_not_pin_the_version_it_expects(self):
        """A literal version in BUILD_EXE.cmd failed the 1.20.0 build while the app was right:
        the bump updated the echo line and missed the assertion. It reads core.py now."""
        text = (Path(__file__).resolve().parent / 'BUILD_EXE.cmd').read_text(encoding='utf-8')
        self.assertNotRegex(text, r"d\['version'\]\s*==\s*'\d+\.\d+\.\d+'")
        self.assertIn('core.VERSION', text)
