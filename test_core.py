import os, unittest, tempfile, zipfile, plistlib, hashlib
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
import core as c
import i18n

class TestCore(unittest.TestCase):
    def setUp(self):
        self.text=(c.BASE/'tests'/'sample_log.txt').read_text();self.e=c.analyse(self.text);self.d=c.Device(0x123456,'iPhone12,1','n104ap','iPhone 11');self.f=c.Firmware('27.2.1','24B156','Customer Upgrade Install (IPSW)',5892)
    def test_formula(self):self.assertEqual(c.calculate(self.e,self.d,self.f),6733)
    def test_3u_only(self):self.assertEqual(c.analyse('Product Build: 24B156\nfailed to install splat\nERROR: Unable to restore iDevice(-100).').kind,'suspected')
    def test_plain_error(self):self.assertNotEqual(c.analyse('error -100').kind,'confirmed')
    def test_wrong_device(self):
        with self.assertRaises(ValueError):c.calculate(self.e,replace(self.d,ecid=5),self.f)
    def test_wrong_build(self):
        with self.assertRaises(ValueError):c.calculate(self.e,self.d,replace(self.f,build='24B157'))
    def test_wrong_size(self):
        with self.assertRaises(ValueError):c.calculate(self.e,self.d,replace(self.f,real=5000))
    def test_missing_ecid(self):
        with self.assertRaises(ValueError):c.calculate(replace(self.e,ecids=()),self.d,self.f)
    def test_erase_block(self):
        with self.assertRaises(ValueError):c.calculate(c.analyse(self.text+'\nrequested restore behavior: Erase'),self.d,self.f)
    def test_success_block(self):self.assertEqual(c.analyse(self.text+'\nStatus: Restore Finished\n').kind,'success')
    def test_stale_session(self):self.assertNotEqual(c.analyse('restore library built X\n'+self.text+'\nrestore library built Y\nother error').kind,'confirmed')
    def test_dfu(self):
        with self.assertRaises(ValueError):c.parse_device('MODE: DFU\nECID: 0x123456\nPRODUCT: iPhone12,1\nMODEL: n104ap')
    def test_recovery(self):self.assertEqual(c.parse_device('MODE: Recovery\nECID: 0x123456\nPRODUCT: iPhone12,1\nMODEL: n104ap\nNAME: iPhone 11'),self.d)
    def test_the_fuse_byte_and_the_bootloader_tag_are_kept(self):
        out='\n'.join(['CPID: 0x8030','CPRV: 0x11','CPFM: 0x03','SCEP: 0x01','BDID: 0x0C','ECID: 0x123456',
                       'IBFL: 0x3C','SRTG: iBoot-7459.202.5','MODE: Recovery','PRODUCT: iPhone12,1','MODEL: n104ap','NAME: iPhone 11'])
        d=c.parse_device(out)
        self.assertEqual((d.cpfm,d.srtg,d.fuse),(3,'iBoot-7459.202.5','production'))
        self.assertEqual(c.parse_device(out.replace('CPFM: 0x03','CPFM: 0x01')).fuse,'development')
        self.assertEqual(c.parse_device(out.replace('CPFM: 0x03\n','')).cpfm,None)
        self.assertEqual(c.parse_device(out.replace('SRTG: iBoot-7459.202.5','SRTG: N/A')).srtg,'')
    def test_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test.ipsw';m={'SupportedProductTypes':['iPhone12,1'],'ProductVersion':'27.2.1','ProductBuildVersion':'24B156','BuildIdentities':[{'Info':{'DeviceClass':'n104ap','RestoreBehavior':'Update','Variant':self.f.variant,'Cryptex1,SystemOSSize':5892}}]}
            with zipfile.ZipFile(p,'w') as z:z.writestr('BuildManifest.plist',plistlib.dumps(m))
            self.assertEqual(c.firmware(p,self.d),self.f)
            with self.assertRaises(ValueError):c.firmware(p,replace(self.d,product='iPhone99,1'))
            c.verify_local_ipsw(p,{'filesize':p.stat().st_size,'sha256sum':hashlib.sha256(p.read_bytes()).hexdigest()})
            with self.assertRaises(ValueError):c.verify_local_ipsw(p,{'filesize':p.stat().st_size,'sha256sum':'0'*64})
    def test_safe_flags(self):
        p=c.Plan(self.d,self.f,6733,Path('test.ipsw'),Path('test.log'),Path('engine'),'hash',(1,2),'hash');a=c.restore_args(p,Path('restore.log'))
        self.assertIn(self.f.variant,a);self.assertIn(hex(self.d.ecid),a)
        for flag in ['-e','--erase','-y','--no-input','--ignore-errors','--latest','--custom']:self.assertNotIn(flag,a)
    def test_unsigned(self):
        class R:
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self,*args):return b'{"firmwares":[{"buildid":"24B156","signed":false}]}'
        with patch('urllib.request.urlopen',return_value=R()):
            with self.assertRaises(ValueError):c.sign_info('iPhone12,1','24B156')
    def test_excess(self):
        with self.assertRaises(ValueError):c.calculate(replace(self.e,free=20000),self.d,self.f)
class TestModes(unittest.TestCase):
    """Every refusal names the mode the phone is in and the mode the action needed."""

    def setUp(self):
        import i18n
        self._language = i18n.get_language()
        i18n.set_language(i18n.catalog().source)
        self.body = 'ECID: 0x123456\nPRODUCT: iPhone12,1\nMODEL: n104ap\nNAME: iPhone 11'

    def tearDown(self):
        import i18n
        i18n.set_language(self._language)

    def test_the_names_are_the_ones_the_field_uses(self):
        # idevicerestore's own table: Unknown, WTF, DFU, Recovery, Restore, Normal, Port DFU.
        self.assertEqual([c.mode_name(w) for w in ('Recovery', 'DFU', 'Port DFU', 'WTF', 'Restore', 'Unknown', '')],
                         ['recovery', 'dfu', 'portdfu', 'wtf', 'restore', 'unknown', 'unknown'])
        self.assertEqual(c.mode_name('DFU via Debug USB (KIS)'), 'portdfu')

    def test_a_bootloader_mode_is_named_and_recovery_is_named_as_what_is_needed(self):
        for word, mode in (('DFU', 'dfu'), ('WTF', 'wtf'), ('Port DFU', 'portdfu'), ('Restore', 'restore')):
            with self.assertRaises(c.ModeError) as error:
                c.parse_device(f'MODE: {word}\n{self.body}')
            self.assertEqual(error.exception.mode, mode)
            self.assertIn(c.MODE_NAMES[mode], str(error.exception))
            self.assertIn('Recovery', str(error.exception))

    def test_dfu_gets_its_own_sentence(self):
        with self.assertRaises(c.ModeError) as error:
            c.parse_device(f'MODE: DFU\n{self.body}')
        self.assertIn('чёрный экран', str(error.exception))

    def test_a_mode_nobody_knows_is_named_unknown(self):
        for out in (f'MODE: Banana\n{self.body}', self.body):
            with self.assertRaises(c.ModeError) as error:
                c.parse_device(out)
            self.assertEqual(error.exception.mode, 'unknown')
            self.assertIn('Unknown', str(error.exception))

    def test_a_booted_phone_is_named_normal(self):
        with tempfile.TemporaryDirectory() as d, patch.object(c, 'command', return_value=(1, '')), patch.object(c, 'booted', return_value=True):
            with self.assertRaises(c.ModeError) as error:
                c.get_device(d)
        self.assertEqual(error.exception.mode, 'booted')
        self.assertIn('Normal', str(error.exception))

    def test_no_phone_at_all_is_named_absent(self):
        with tempfile.TemporaryDirectory() as d, patch.object(c, 'command', return_value=(1, '')), patch.object(c, 'booted', return_value=False):
            with self.assertRaises(c.ModeError) as error:
                c.get_device(d)
        self.assertEqual(error.exception.mode, 'absent')
        self.assertIn('не найден', str(error.exception))

    def test_the_card_reads_the_mode_from_the_phone(self):
        for mode in ('booted', 'recovery', 'dfu', 'absent'):
            with patch.object(c, 'attached_state', return_value=(mode, '')):
                payload = c.mode_payload('/tmp')
            self.assertEqual(payload['mode'], mode)
            self.assertTrue(payload['text'])
        self.assertIn('Normal', c.mode_payload_text('booted'))
        self.assertIn('DFU', c.mode_payload_text('dfu'))
    def test_a_cached_reading_is_painted_in_the_language_on_screen(self):
        # The reading is taken once and cached for as long as the phone stays in that mode, so
        # the sentence it carried was frozen in the language of the moment: a Chinese window
        # that switched to Arabic went on showing Chinese. The key and its values are what the
        # card paints, and they come back in the language on screen with the value intact.
        import i18n
        was = i18n.catalog().source
        try:
            i18n.set_language('zh')
            with tempfile.TemporaryDirectory() as d:
                self._engine(d)
                out='MODE: DFU\nCPID: 0x8015\nECID: 0x123456\nPWND: checkm8'
                with patch.object(c,'command',return_value=(0,out)):
                    payload=c.mode_payload(d)
            chinese=payload['text']
            self.assertIn('checkm8',chinese)
            i18n.set_language('ar')
            painted=i18n.t(payload['text_key'],**payload['text_fields'])
            self.assertNotEqual(painted,chinese)
            self.assertTrue(any('\u0600'<=ch<='\u06ff' for ch in painted),painted)
            self.assertIn('checkm8',painted)
            need=i18n.t(payload['need_key'],**payload['need_fields'])
            self.assertEqual(need,i18n.t('Для скачивания отчётов нужен режим Normal: выйдите из DFU и включите телефон.'))
        finally:
            i18n.set_language(was)

    def _engine(self,directory):
        (Path(directory)/'deps/bin').mkdir(parents=True)
        (Path(directory)/'deps/bin/irecovery.exe').write_bytes(b'')

    def test_a_pwned_descriptor_qualifies_dfu(self):
        with tempfile.TemporaryDirectory() as d:
            self._engine(d)
            out='MODE: DFU\nCPID: 0x8015\nECID: 0x123456\nSRTG:[iBoot-7459.202.5]\nPWND: checkm8'
            with patch.object(c,'command',return_value=(0,out)):
                payload=c.mode_payload(d)
        self.assertEqual((payload['mode'],payload['pwnd']),('dfu','checkm8'))
        self.assertIn('checkm8',payload['text'])
        # The reason and the instruction are separate lines, and the mode is not repeated in
        # the warning: the pill names it, and a Latin token glued into Arabic prose is a seam.
        self.assertIn('Normal',payload['need'])
        self.assertNotIn('DFU',payload['text'])
        self.assertNotIn(':',payload['text'].split('(')[0])
    def test_a_descriptor_the_phone_wrote_itself_is_plain_dfu(self):
        with tempfile.TemporaryDirectory() as d:
            self._engine(d)
            with patch.object(c,'command',return_value=(0,'MODE: DFU\nCPID: 0x8015\nECID: 0x123456')):
                payload=c.mode_payload(d)
        self.assertEqual((payload['mode'],payload['pwnd']),('dfu',''))
        self.assertNotIn('pwned',payload['text'])
    def test_a_pwned_reading_never_becomes_a_device_or_a_signing_input(self):
        # parse_device still refuses DFU, so a pwned descriptor cannot produce a Device at all.
        with self.assertRaises(c.ModeError):
            c.parse_device('MODE: DFU\nECID: 0x123456\nPRODUCT: iPhone12,1\nMODEL: n104ap\nPWND: checkm8')
        with tempfile.TemporaryDirectory() as d:
            self._engine(d)
            with patch.object(c,'command',return_value=(0,'MODE: DFU\nECID: 0x123456\nPRODUCT: iPhone12,1\nMODEL: n104ap\nPWND: checkm8')):
                payload=c.mode_payload(d)
        # Only the reading and the words: nothing a model lookup, a build choice or a signing
        # request can use. The keys and values travel with the sentences so the card can paint
        # them again in another language, and they are catalogue text, not phone facts.
        self.assertEqual(set(payload),{'mode','pwnd','text','need','text_key','text_fields',
                                       'need_key','need_fields'})
        for name in ('text_key','need_key'):
            self.assertIn(payload[name],i18n.catalog().strings)
        # The only value in the sentence is the exploit tag itself, which the pill already says.
        self.assertEqual(payload['text_fields'],{'pwnd':'checkm8'})
    def test_the_pwnd_tag_is_read_in_both_forms(self):
        self.assertEqual(c.pwnd_tag('MODE: DFU\nPWND: checkm8'),'checkm8')
        self.assertEqual(c.pwnd_tag('CPID:8015 PWND:[checkm8] SRTG:[iBoot-1]'),'checkm8')
        self.assertEqual(c.pwnd_tag('MODE: DFU'),'')
        self.assertEqual(c.pwnd_tag('PWND: <script>'),'script')
    def test_the_pull_asks_for_normal_mode_by_name(self):
        for found, named in (('recovery', 'Recovery'), ('dfu', 'DFU'), ('wtf', 'WTF'), ('absent', 'не найден')):
            with self.assertRaises(c.ModeError) as error:
                raise c.mode_error(found, 'normal')
            self.assertIn(named, str(error.exception))
            self.assertIn('Normal', str(error.exception)) if found != 'absent' else None


class TestLegacyMigration(unittest.TestCase):
    """An install made before the rename keeps its data, and the old name is never read again."""

    def test_the_old_data_folder_is_moved_into_the_new_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp); old = local / c.LEGACY_NAMES['data']
            (old / 'sessions' / '20261213-041500').mkdir(parents=True)
            (old / 'sessions' / '20261213-041500' / 'restore.log').write_text('restore finished', encoding='utf-8')
            new = local / 'HDRecovery'
            with patch.dict(os.environ, {'LOCALAPPDATA': str(local)}), patch.object(c, 'DATA', new):
                moved = c.migrate_legacy()
            self.assertIn(str(new), moved)
            self.assertTrue((new / 'sessions' / '20261213-041500' / 'restore.log').is_file())
            self.assertFalse(old.exists(), 'the old folder is moved, not copied')

    def test_a_new_folder_that_already_has_data_is_never_touched(self):
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp); old = local / c.LEGACY_NAMES['data']; new = local / 'HDRecovery'
            old.mkdir(); (old / 'old.txt').write_text('old', encoding='utf-8')
            new.mkdir(); (new / 'new.txt').write_text('new', encoding='utf-8')
            with patch.dict(os.environ, {'LOCALAPPDATA': str(local)}), patch.object(c, 'DATA', new):
                moved = c.migrate_legacy()
            self.assertEqual(moved, [])
            self.assertTrue((old / 'old.txt').is_file(), 'nothing is deleted')
            self.assertTrue((new / 'new.txt').is_file())

    def test_nothing_to_migrate_is_not_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp)
            with patch.dict(os.environ, {'LOCALAPPDATA': str(local)}), patch.object(c, 'DATA', local / 'HDRecovery'):
                self.assertEqual(c.migrate_legacy(), [])

    def test_the_engine_folder_moves_and_is_then_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            msys = Path(tmp) / 'msys64'; owner = msys / 'home' / 'technician'
            old = owner / c.LEGACY_NAMES['engine']
            (old / 'deps' / 'bin').mkdir(parents=True)
            (old / 'deps' / 'bin' / 'idevicerestore.exe').write_text('', encoding='utf-8')
            with patch.object(c, 'MSYS', msys), patch.dict(os.environ, {'LOCALAPPDATA': str(Path(tmp) / 'nope')}), \
                 patch.object(c, 'DATA', Path(tmp) / 'HDRecovery'):
                moved = c.migrate_legacy()
                found = c.default_engine()
            self.assertIn(str(owner / 'hd-recovery-engine'), moved)
            self.assertEqual(found, owner / 'hd-recovery-engine')
            self.assertFalse(old.exists())


class TestAppleCdn(unittest.TestCase):
    """The one gate every firmware download and every redirect passes through."""
    def test_accepts_only_https_apple_cdn_hosts(self):
        for ok in ('https://updates.cdn-apple.com/x/a.ipsw','https://secure-appldnld.apple.com/a.ipsw'):
            self.assertEqual(c.apple_url(ok).scheme,'https')
        for bad in ('http://updates.cdn-apple.com/a.ipsw','https://evil-apple.com/a.ipsw','https://apple.com.evil.net/a.ipsw',
                    'https://user:pw@updates.cdn-apple.com/a.ipsw','ftp://updates.cdn-apple.com/a.ipsw','https:///a.ipsw'):
            with self.assertRaises(ValueError,msg=bad):c.apple_url(bad)
    def test_the_opener_refuses_a_redirect_that_leaves_the_cdn(self):
        handler=next(h for h in c.apple_opener().handlers if isinstance(h,c._AppleRedirect))
        req=c.urllib.request.Request('https://updates.cdn-apple.com/a.ipsw')
        with self.assertRaises(ValueError):handler.redirect_request(req,None,302,'Found',{},'https://evil.example/a.ipsw')


class TestNetworkRoutes(unittest.TestCase):
    """A proxy the browser is fine with can still make urllib fail on the name.

    getaddrinfo failed on a machine whose browser opens Google is a proxy or VPN the
    system names and urllib cannot use, so the call is worth one more try without it. The
    failure has to name the host and the exact URL: "urlopen error" on its own could not be
    traced back to the call that raised it.
    """

    class Reply:
        def __init__(self, body=b'{"firmwares":[]}'):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self, size=-1):
            return self.body

    class Direct:
        def __init__(self, reply, seen):
            self.reply, self.seen = reply, seen

        def open(self, req, timeout=None):
            self.seen.append(str(req.full_url))
            return self.reply

    def test_a_name_that_does_not_resolve_is_retried_without_the_proxy(self):
        seen = []
        with patch('urllib.request.urlopen', side_effect=c.urllib.error.URLError(OSError(11001, 'getaddrinfo failed'))), \
             patch('urllib.request.build_opener', lambda handler: self.Direct(self.Reply(), seen)):
            body, route = c.open_url('https://api.ipsw.me/v4/device/iPhone13,2?type=ipsw')
        self.assertEqual(route, 'direct')
        self.assertEqual(seen, ['https://api.ipsw.me/v4/device/iPhone13,2?type=ipsw'])
        self.assertEqual(c.json.loads(body), {'firmwares': []})

    def test_a_failure_names_the_host_and_the_exact_address(self):
        url = 'https://api.ipsw.me/v4/device/iPhone13,2?type=ipsw'
        with patch('urllib.request.urlopen', side_effect=c.urllib.error.URLError(OSError(11001, 'getaddrinfo failed'))), \
             patch('urllib.request.build_opener', lambda handler: self.Direct(_Raiser(), [])):
            with self.assertRaises(ValueError) as caught:
                c.open_url(url)
        message = str(caught.exception)
        self.assertIn('api.ipsw.me', message)
        self.assertIn(url, message)

    def test_an_http_answer_is_not_retried(self):
        """A 404 is the site answering. Trying again without the proxy would hide it."""
        calls = []
        def once(req, timeout=None):
            calls.append(1)
            raise c.urllib.error.HTTPError('https://api.ipsw.me/x', 404, 'Not Found', {}, None)
        with patch('urllib.request.urlopen', once), \
             patch('urllib.request.build_opener', lambda handler: self.Direct(self.Reply(), [])):
            with self.assertRaises(ValueError):
                c.open_url('https://api.ipsw.me/x')
        self.assertEqual(len(calls), 1)


class _Raiser:
    def open(self, req, timeout=None):
        raise c.urllib.error.URLError(OSError(11001, 'getaddrinfo failed'))

if __name__=='__main__':unittest.main(verbosity=2)
