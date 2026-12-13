import os, unittest, tempfile, zipfile, plistlib, hashlib
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
import core as c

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


if __name__=='__main__':unittest.main(verbosity=2)
