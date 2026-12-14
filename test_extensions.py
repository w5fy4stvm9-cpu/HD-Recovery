import json, tempfile, unittest, time
from unittest.mock import patch, Mock
from pathlib import Path
import core as c
import extensions as x
from app import Studio, AGREEMENT_VERSION

class TestExtensions(unittest.TestCase):
    def test_cryptex_regression(self):
        text=(c.BASE/'tests/sample_log.txt').read_text();d=x.restore_diagnostics(text)
        self.assertEqual(d['state'],'confirmed');self.assertEqual(d['cryptex_mib'],6733)
    def test_device_info_keeps_the_fuse_byte_and_the_bootloader_tag(self):
        out='MODE: Recovery\nPRODUCT: iPhone12,1\nMODEL: n104ap\nNAME: iPhone 11\nCPFM: 0x01\nSRTG: iBoot-7459.202.5'
        with patch.object(x,'run',return_value=out):
            info=x.device_info('root')
        self.assertEqual((info['cpfm'],info['fuse'],info['srtg']),('0x01','development','iBoot-7459.202.5'))
    def test_the_pull_writes_into_the_apps_own_folder_when_none_is_named(self):
        with tempfile.TemporaryDirectory() as t,patch.object(c,'DATA',Path(t)),patch.object(x,'normal_id',return_value='a'*40),patch.object(x,'run',return_value='') as r:
            info=x.copy_panics('root')
        self.assertIn('-k',r.call_args.args[2])
        self.assertTrue(info['folder'].startswith(str(Path(t))))
        self.assertEqual(info['panic_files'],0)
    def test_the_pull_names_a_phone_that_is_in_a_bootloader_mode(self):
        for mode,named in (('dfu','DFU'),('recovery','Recovery'),('wtf','WTF'),('portdfu','Port DFU')):
            with patch.object(x,'normal_id',side_effect=ValueError('Подключите ровно один разблокированный iPhone.')),patch.object(c,'attached_mode',return_value=mode):
                with self.assertRaises(c.ModeError) as error:
                    x.copy_panics('root')
            self.assertEqual(error.exception.mode,mode)
            self.assertIn(named,str(error.exception))
            self.assertIn('Normal',str(error.exception))
    def test_a_phone_that_is_not_there_is_named_as_missing(self):
        with patch.object(x,'normal_id',side_effect=ValueError('Подключите ровно один разблокированный iPhone.')),patch.object(c,'attached_mode',return_value='absent'):
            with self.assertRaises(c.ModeError) as error:
                x.copy_panics('root')
        self.assertEqual(error.exception.mode,'absent')
    def test_a_booted_phone_keeps_the_unlock_and_trust_message(self):
        with patch.object(x,'normal_id',side_effect=ValueError('Разблокируйте телефон и доверьте компьютеру.')),patch.object(c,'attached_mode',return_value='booted'):
            with self.assertRaises(ValueError) as error:
                x.copy_panics('root')
        self.assertNotIsInstance(error.exception,c.ModeError)
        self.assertIn('Разблокируйте',str(error.exception))
    def test_a_file_with_no_header_reads_exactly_as_before(self):
        text=json.dumps({'product':'iPhone13,2','panicString':'userspace watchdog timeout: thermalmonitord'})
        self.assertEqual(x.panic_from_bytes(text.encode('utf-8')),x.panic_analysis(text))
    def test_a_header_with_an_unknown_version_falls_back_to_the_text(self):
        from test_panicheader import build
        import struct, panicheader
        blob=bytearray(build())
        struct.pack_into('<I',blob,panicheader.F_VERSION,9)
        result=x.panic_from_bytes(bytes(blob))
        self.assertNotIn('header',result)
        self.assertIn('9',result.get('header_error',''))
        # Same answer the app gave before this feature existed: the blob read as text.
        expected=x.panic_analysis(c.decode_bytes(bytes(blob)))
        self.assertEqual({k:v for k,v in result.items() if k!='header_error'},expected)
    def test_a_header_gives_the_log_by_its_own_offset(self):
        from test_panicheader import build, LOG
        result=x.panic_from_bytes(build())
        self.assertEqual(result['header']['version'],6)
        self.assertEqual(result['header']['bootsession_uuid'],'1B2C3D4E-0000-1111-2222-333344445555')
        self.assertIn('thermalmonitord',result['headline'])
    def test_4013_hint_only(self):
        d=x.restore_diagnostics('ERROR: 4013');self.assertEqual(d['hints'][0]['code'],'4013');self.assertIsNone(d['cryptex_mib'])
    def test_old_error_not_current(self):
        d=x.restore_diagnostics('restore library built A\nError: 4013\nrestore library built B\nError: 3194');self.assertEqual([x['code'] for x in d['hints']],['3194'])
    def test_panic_json(self):
        t=json.dumps({'os_version':'iOS 18'})+'\n'+json.dumps({'product':'iPhone12,1','panicString':'userspace watchdog timeout: thermalmonitord; Missing sensor(s): mic1'})
        d=x.panic_analysis(t);self.assertTrue(d['recognized']);self.assertIn('mic1',d['sensor_codes']);self.assertIn('thermalmonitord',[y['marker'] for y in d['hints']])
    def test_no_panic_false_positive(self):self.assertFalse(x.panic_analysis('baseband SEP watchdog in random report')['recognized'])
    def test_panic_sensor_array_is_mapped_for_the_model_series(self):
        log=json.dumps({'product':'iPhone18,1','panicString':'SMC PANIC - ASSERTION FAILED: SMC BSC failure sensor array : 0x0 0x600000'})
        sensors=x.panic_analysis(log)['sensors']
        self.assertEqual(sensors['series'],'17 Series')
        self.assertEqual(sensors['sensor'][0]['series'][0]['component'],'Tail flex cable')
        self.assertEqual(sensors['sensor'][0]['series'][0]['confidence'],'High')

    def test_an_iboot_numeric_panic_is_not_read_as_a_sensor_code(self):
        log=json.dumps({'product':'iPhone18,1','panicString':'iBoot Panic :190'})
        sensors=x.panic_analysis(log)['sensors']
        self.assertEqual(sensors['sensor'],[])
        self.assertEqual(len(sensors['iboot']),1)

    def test_a_code_the_workbook_gives_twice_keeps_both_readings_visible(self):
        log=json.dumps({'product':'iPhone18,1','panicString':'SMC PANIC sensor array : 0x0 0x800000'})
        sensors=x.panic_analysis(log)['sensors']
        # A known series answers from its own row; the two model-dependent readings stay attached.
        self.assertEqual(sensors['sensor'][0]['state'],'ready')
        self.assertEqual(sensors['sensor'][0]['series'][0]['series'],'17 Series')
        self.assertEqual(len(sensors['sensor'][0]['reference']),2)
        # With no series in the log the same code is contested and no component is offered.
        blind=x.panic_analysis(json.dumps({'panicString':'SMC PANIC sensor array : 0x0 0x800000'}))['sensors']
        self.assertEqual(blind['sensor'][0]['state'],'contested')

    def test_thermalmonitord_is_reported_as_two_sources_disagreeing(self):
        log=json.dumps({'product':'iPhone18,1','panicString':'userspace watchdog timeout: no successful checkins from thermalmonitord'})
        sensors=x.panic_analysis(log)['sensors']
        self.assertEqual(len(sensors['contested']),1)
        self.assertEqual({item['source'] for item in sensors['contested'][0]['readings']},{'panic','rffe'})
    def test_one_device_required(self):
        with patch.object(x,'run',return_value='a'*40+'\n'+'b'*40):
            with self.assertRaises(ValueError):x.normal_id('root')
    def test_recovery_mode_target(self):
        d=c.Device(123,'iPhone12,1','n104ap');
        with patch.object(c,'get_device',return_value=d),patch.object(x,'run',return_value='OK') as r:
            x.change_mode('root','exit_recovery');r.assert_called_once_with('root','irecovery',['-i',hex(123),'-n'])
    def test_engine_payload_verifies_before_it_unpacks(self):
        import io, hashlib, zipfile as _zip, tempfile as _tf
        buf = io.BytesIO()
        with _zip.ZipFile(buf, 'w') as z:
            z.writestr('deps/bin/idevicerestore.exe', b'MZ')
            z.writestr('deps/bin/irecovery.exe', b'MZ')
        good = buf.getvalue()
        digest = hashlib.sha256(good).hexdigest()
        sums = digest + '  HDRecovery-engine.zip\n'
        class Reply(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False
        def opener(url, data=None, timeout=None):
            return Reply(good)
        with _tf.TemporaryDirectory() as t:
            dest = Path(t) / 'engine'
            self.assertEqual(x.engine_payload('owner/repo', dest, opener=opener, sums_text=sums), 2)
            self.assertTrue((dest / 'deps/bin/idevicerestore.exe').is_file())
            # A digest that does not match must leave nothing behind at all.
            bad = '0' * 64 + '  HDRecovery-engine.zip\n'
            dest2 = Path(t) / 'engine2'
            with self.assertRaises(ValueError): x.engine_payload('owner/repo', dest2, opener=opener, sums_text=bad)
            self.assertFalse(dest2.exists())
            # An archive that escapes its folder is refused.
            esc = io.BytesIO()
            with _zip.ZipFile(esc, 'w') as z: z.writestr('../../evil.exe', b'MZ')
            raw = esc.getvalue()
            sums3 = hashlib.sha256(raw).hexdigest() + '  HDRecovery-engine.zip\n'
            with self.assertRaises(ValueError):
                x.engine_payload('owner/repo', Path(t) / 'engine3', opener=lambda *a, **k: Reply(raw), sums_text=sums3)
            # A sibling folder that only shares the staging name as a prefix is refused too.
            sib = io.BytesIO()
            with _zip.ZipFile(sib, 'w') as z:
                z.writestr('deps/bin/idevicerestore.exe', b'MZ')
                z.writestr('../engine4.unpacking2/evil.exe', b'MZ')
            raw4 = sib.getvalue()
            sums4 = hashlib.sha256(raw4).hexdigest() + '  HDRecovery-engine.zip\n'
            with self.assertRaises(ValueError):
                x.engine_payload('owner/repo', Path(t) / 'engine4', opener=lambda *a, **k: Reply(raw4), sums_text=sums4)
            self.assertFalse((Path(t) / 'engine4.unpacking2').exists())

    def test_a_downloaded_engine_is_found_before_the_msys_tree(self):
        import tempfile as _tf
        with _tf.TemporaryDirectory() as t:
            with patch.object(c, 'DATA', Path(t)):
                (Path(t) / 'engine' / 'deps' / 'bin').mkdir(parents=True)
                (Path(t) / 'engine' / 'deps' / 'bin' / 'idevicerestore.exe').write_bytes(b'MZ')
                self.assertEqual(c.default_engine(), Path(t) / 'engine')

    def test_copy_keeps_logs(self):
        with tempfile.TemporaryDirectory() as t,patch.object(x,'normal_id',return_value='a'*40),patch.object(x,'run',return_value='') as r:
            x.copy_panics('root',Path(t)/'logs');args=r.call_args.args[2]
        # -k keeps the phone's own copies; without it the tool moves them off the device.
        self.assertIn('-k',args)
        # The panic set only: the same reports this card reads, far less off the phone.
        self.assertEqual(args[args.index('-f')+1],'panic')
        # -e only touches the legacy plist reports, and --remove-all would delete them.
        self.assertNotIn('-e',args);self.assertNotIn('--remove-all',args)
    def test_backup_encryption_required(self):
        with tempfile.TemporaryDirectory() as t,patch.object(x,'normal_id',return_value='a'*40),patch.object(x,'run',return_value='false'),patch.object(x.subprocess,'Popen') as p:
            with self.assertRaises(ValueError):x.encrypted_backup('root',Path(t)/'copy')
            p.assert_not_called();self.assertFalse((Path(t)/'copy').exists())
    def test_history_no_data_claim(self):
        with tempfile.TemporaryDirectory() as t,patch.object(c,'DATA',Path(t)):
            p=Path(t)/'sessions/one';p.mkdir(parents=True);(p/'restore.log').write_text('Status: Restore Finished\n');h=x.session_history();self.assertEqual(h['finished'],1);self.assertIn('data not verified',h['sessions'][0]['result'])
    def test_updates_not_configured(self):
        with patch('urllib.request.urlopen') as u:
            with self.assertRaises(ValueError):x.release_check('')
            u.assert_not_called()
    def test_unknown_utility(self):self.assertFalse(Studio().utility('shell')['ok'])
    def test_busy_utility(self):s=Studio();s._busy=True;self.assertFalse(s.utility('history')['ok'])
    def test_standard_requires_plan(self):self.assertFalse(Studio().standard_restore(True,AGREEMENT_VERSION)['ok'])
    def test_standard_wrong_consent(self):s=Studio();s._standard_plan=Mock();self.assertFalse(s.standard_restore('yes',AGREEMENT_VERSION)['ok'])
    def test_utility_invalidates_plans(self):
        s=Studio();s._plan=Mock();s._standard_plan=Mock()
        with patch.object(s,'_job',return_value={'ok':True}):self.assertTrue(s.utility('history')['ok'])
        self.assertFalse(s.state()['ready']);self.assertFalse(s.state()['standard_ready'])
    def test_standard_cryptex_blocked(self):
        d=c.Device(0x123456,'iPhone12,1','n104ap');f=c.Firmware('27.2.1','24B156','Customer Upgrade Install (IPSW)',5892)
        with patch.object(c,'check_engine'),patch.object(c,'get_device',return_value=d),patch.object(c,'firmware',return_value=f),patch.object(c,'sign_info') as sign:
            with self.assertRaises(ValueError):x.standard_plan('root','fw',c.BASE/'tests/sample_log.txt')
            sign.assert_not_called()
    def test_standard_preflight_valid(self):
        d=c.Device(0x123456,'iPhone12,1','n104ap');f=c.Firmware('27.2.1','24B156','Customer Upgrade Install (IPSW)',5892)
        with tempfile.TemporaryDirectory() as t:
            log=Path(t)/'log.txt';log.write_text('restore library built X\nECID: 0x123456\nSoftware payload version: 24B156\nrequested restore behavior: Update\nState is now set to error: interrupted\n');fw=Path(t)/'fw.ipsw';fw.write_bytes(b'fw');exe=Path(t)/'exe';exe.write_bytes(b'exe')
            signed=c.tss.Signing(True,0,'SUCCESS','27.2.1','24B156',d.product,d.board,4096,'2026-12-12T00:00:00+00:00')
            with patch.object(c,'check_engine'),patch.object(c,'get_device',return_value=d),patch.object(c,'firmware',return_value=f),patch.object(c,'sign_info',return_value={}),patch.object(c,'verify_local_ipsw'),patch.object(c,'read_manifest',return_value={}),patch.object(c.tss,'require',return_value=signed),patch.object(c,'engine_bin',return_value=exe),patch.object(c,'command',return_value=(0,'Found device in Recovery mode\niPhone12,1')):
                p=x.standard_plan(t,fw,log);self.assertEqual(p.value,0);self.assertEqual(p.signing,signed);self.assertNotIn('--erase',c.restore_args(p,log))
    def test_resume_download(self):
        import hashlib,io
        data=b'abcdefghij';digest=hashlib.sha256(data).hexdigest();url='https://updates.cdn-apple.com/test.ipsw'
        d=c.Device(1,'iPhone12,1','n104ap');f=c.Firmware('27.2.1','24B156','Customer Upgrade Install (IPSW)',5892)
        class R(io.BytesIO):
            def geturl(self):return url
            def getcode(self):return 206
            headers={'Content-Range':'bytes 4-9/10'}
        with tempfile.TemporaryDirectory() as t,patch.object(c,'DATA',Path(t)),patch.object(c,'sign_info',return_value={'url':url,'filesize':10,'sha256sum':digest}),patch.object(c,'firmware',return_value=f),patch('urllib.request.build_opener') as op:
            root=Path(t)/'firmware';root.mkdir();partial=root/('test.ipsw.'+digest+'.partial');partial.write_bytes(data[:4]);op.return_value.open.return_value=R(data[4:]);out=x.resumable_download(d,'24B156');self.assertEqual(out.read_bytes(),data);self.assertFalse(partial.exists());self.assertEqual(op.return_value.open.call_args.args[0].get_header('Range'),'bytes=4-')
    def test_installer_reject_nonwindows(self):
        if x.os.name!='nt':
            with self.assertRaises(ValueError):x.inspect_installer('fake.exe')


class TestThePanicCopy(unittest.TestCase):
    """The copy ends in an analysis, and the newest report is the one that gets read."""

    def test_reports_come_back_newest_first(self):
        import os, tempfile, time
        from pathlib import Path
        import extensions as x
        folder = Path(tempfile.mkdtemp())
        older = folder / 'panic-full-2026-01-01.ips'
        newer = folder / 'panic-full-2026-02-02.ips'
        other = folder / 'not-a-panic.txt'
        for path in (older, newer, other):
            path.write_text('{}', encoding='utf-8')
        os.utime(older, (1, 1))
        os.utime(newer, (2, 2))
        found = x.panic_reports(folder)
        self.assertEqual([p.name for p in found], ['panic-full-2026-02-02.ips', 'panic-full-2026-01-01.ips'])

RECOVERY_SAMPLE = """CPID: 0x8015
CPRV: 0x11
BDID: 0x0C
ECID: 0x000A1B2C3D4E5F60
CPFM: 0x03
SCEP: 0x01
IBFL: 0x00
SRTG: [iBoot-6723.0.0.0.0]
SRNM: N/A
IMEI: N/A
MODE: Recovery Mode
PRODUCT: iPhone10,1
MODEL: d20ap
NAME: iPhone 8
"""


class TestRecoveryRead(unittest.TestCase):
    """The recovery card shows what irecovery -q prints, and invents no row."""

    def test_the_fields_are_the_lines_the_tool_prints(self):
        fields = x.recovery_fields(RECOVERY_SAMPLE)
        self.assertEqual(fields['CPID'], '0x8015')
        self.assertEqual(fields['ECID'], '0x000A1B2C3D4E5F60')
        self.assertEqual(fields['MODE'], 'Recovery Mode')
        self.assertEqual(fields['PRODUCT'], 'iPhone10,1')
        self.assertEqual(fields['MODEL'], 'd20ap')
        self.assertEqual(fields['NAME'], 'iPhone 8')

    def test_the_chip_name_is_derived_from_cpid_and_the_board_class_is_what_the_phone_says(self):
        with patch.object(x.c, 'command', return_value=(0, RECOVERY_SAMPLE)), patch.object(x, 'tool', return_value=Path('irecovery')):
            details = x.recovery_details('/engine')
        self.assertEqual(details['state'], 'ok')
        self.assertEqual(details['chip']['name'], 'A11')
        self.assertIn('theapplewiki.com/wiki/CHIP', details['chip']['source'])
        self.assertEqual(details['product'], 'iPhone10,1')
        self.assertEqual(details['name'], 'iPhone 8')      # the phone's own NAME, not the table
        self.assertEqual(details['name_source'], 'phone')
        self.assertEqual(details['board_class'], 'd20ap')

    def test_a_phone_that_answers_nothing_says_so_instead_of_showing_blanks(self):
        with patch.object(x.c, 'command', return_value=(1, '')), patch.object(x, 'tool', return_value=Path('irecovery')):
            details = x.recovery_details('/engine')
        self.assertEqual(details['state'], 'failed')
        self.assertIn('irecovery', details['message'])
        self.assertEqual(details['fields'], {})

class TestNormalCardChip(unittest.TestCase):
    def test_the_chip_row_is_a_name_and_not_the_whole_answer(self):
        """chip_name() returns a dictionary; the card printed it as [object Object] in 1.16.0."""
        normal = "DeviceName: iPhone 12\nProductType: iPhone13,2\nProductVersion: 27.2\nBuildVersion: 24C101\nSerialNumber: F17ABCDEFGHI\n"
        engine = Path(tempfile.mkdtemp()); (engine / 'deps' / 'bin').mkdir(parents=True)
        for name in ('ideviceinfo', 'idevice_id'):
            (engine / 'deps' / 'bin' / (name + '.exe')).write_text('')
        studio = Studio(); studio._paths['engine'] = str(engine)
        with patch.object(x, 'run', lambda root, name, args=(), timeout=30: '00008101-000a1b2c3d4e5f6'), \
             patch.object(c, 'command', lambda argv, env=None, timeout=None: (0, normal.strip())):
            studio._read_details(str(engine), 'booted')
        details = studio.state()['device_details']
        self.assertEqual(details['chip'], 'A14')
        self.assertIsInstance(details['chip'], str)
