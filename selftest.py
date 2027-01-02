"""Packaged-resource self-check, no USB, no writes to devices, no network."""
import json, os, plistlib, tempfile, traceback
from pathlib import Path
import core as c
import extensions as x
import resources

SYNTHETIC = '''Software payload version: 24B156
ECID: 0x123456
requested restore behavior: Update
Size of Cryptex1,SystemOS is 5892 MB
SpaceNeededForRestore: 6251 MB ContainerFreeSpace: 6942 MB
Transfer: Failed preallocation of 6178209792 bytes for /mnt9/cryptex1/current/os.dmg: error
Transfer: Failed preallocation due to space.
CHECKPOINT FAILURE: install_splat (failed to install splat)
'''

def _webview_version():
    """The renderer library's own version, for the report.

    pywebview 6 keeps it in webview._version rather than on the package, so an empty string
    here would be the report claiming it does not know what it was built with.
    """
    try:
        import webview
        version=getattr(webview,'__version__','') or ''
        if not version:
            from webview._version import __version__ as version
        return str(version or '')
    except Exception:
        try:
            from importlib.metadata import version as dist_version
            return str(dist_version('pywebview'))
        except Exception:
            return ''


def run_selftest(output: Path):
    report={'version':c.VERSION,'frozen':bool(getattr(__import__('sys'),'frozen',False)),'platform':os.name,'checks':{},'ok':False}
    try:
        from app import Studio, LANGUAGES, AGREEMENT_VERSION, webview2_version, ui_html
        s=Studio()
        # Every file the app opens at runtime is named once, in resources.py, and this walks
        # that list inside the packaged exe. A hand-written list here is exactly how
        # data/nand_lookup.json came to be missing from 1.21.0 while the self-test stayed
        # green, and before it data/panic_reference.json, its corrections and
        # iboot_panic_reference.json.
        gaps=resources.missing()
        # A missing file must read as a sentence in the report, not as a traceback from
        # stat(): this is the check that exists to say a table did not ship.
        c.require(not gaps,'Missing resource: '+', '.join('%s (%s)'%(name,path) for name,path in gaps))
        report['checks']['resources']=len(resources.files())
        # The payload manifest ships inside the exe, so a build that loses it fails here
        # instead of leaving every card that checks the engine with no list to check it by.
        c.require(any(name=='idevicesyslog' for name,_required in c.engine_tools()),
                  'The engine payload manifest does not name the log reader')
        report['checks']['engine_payload']=len(c.engine_tools())
        import errorcodes, logcheck
        c.require(bool(errorcodes.lookup('4013','en')['codes']),'Error code data does not answer')
        report['checks']['error_codes']=True
        walk=logcheck.walk('Checkpoint FAILURE id: 0x6A6 result=100: failed to install splat\n','en')
        c.require(walk['stopped']['code']=='0x06A6','Checkpoint data does not answer')
        report['checks']['checkpoints']=True
        import bootlog
        console=bootlog.read('[02:28:42.0145-GMT]{3>6} CHECKPOINT BEGIN: MAIN:[0x0400] umask\n'
                             'd64e4ac4ef51039:2227\n')
        c.require(console['lines'][0]['code']=='0x0400' and len(console['lines'])==1,'The boot console parser does not answer')
        report['checks']['boot_console']=len(console['lines'])
        import backupdata, commands
        try:
            backupdata.collect(Path(tempfile.gettempdir())/'hd-recovery-not-a-backup')
            c.require(False,'The backup reader accepted a folder that is not a backup')
        except ValueError:
            pass
        c.require(len(commands.names())==10 and 'accounts' in commands.names(),'The console command table is incomplete')
        report['checks']['backup_reader_and_commands']=True
        rows=x.app_rows(plistlib.dumps([{'CFBundleIdentifier':'com.example.a','StaticDiskUsage':2048,'ApplicationType':'User'},
                                        {'CFBundleIdentifier':'com.apple.b','StaticDiskUsage':1024,'ApplicationType':'System'}]))
        c.require([row['bundle'] for row in rows]==['com.example.a','com.apple.b'] and rows[1]['system'] and rows[0]['total']==2048,'The app list parser does not answer')
        report['checks']['app_list']=len(rows)
        import backupdata_types
        c.require([item['key'] for item in backupdata_types.labelled()]==backupdata_types.keys() and len(backupdata_types.keys())==9,'The backup type table is incomplete')
        c.require(all(item['label'] for item in s.backup_types()),'The window does not offer every backup type')
        report['checks']['backup_types']=len(backupdata_types.keys())
        import panicsensors
        c.require(panicsensors.lookup(0x600000,'17 Series')['state']=='ready','The panic sensor table does not answer')
        c.require(panicsensors.lookup(0x800000)['state']=='contested','A contradicted panic code must not be answered')
        report['checks']['panic_sensors']=len(panicsensors.data()['rows'])
        import panic_terms
        c.require(panic_terms.translate('Charge port flex','es')=='Flex del puerto de carga','The panic terms do not answer in Spanish')
        c.require(panic_terms.translate('Face ID / TrueDepth','vi') is None,'An identifier must not be translated')
        report['checks']['panic_terms']=len(panic_terms.rows())
        d=c.Device(0x123456,'iPhone12,1','n104ap','iPhone 11')
        f=c.Firmware('27.2.1','24B156','Customer Upgrade Install (IPSW)',5892)
        e=c.analyse(SYNTHETIC)
        c.require(c.calculate(e,d,f)==6733,'Cryptex regression')
        c.require(c.analyse(SYNTHETIC+'\nStatus: Restore Finished\n').kind=='success','Success log must block retry')
        c.require(x.restore_diagnostics(SYNTHETIC)['cryptex_mib']==6733,'Diagnostics regression')
        import tss
        m={'ProductVersion':'27.2.1','ProductBuildVersion':'24B156','BuildIdentities':[{'Info':{'DeviceClass':'n104ap','RestoreBehavior':'Update','Variant':'Customer Upgrade Install (IPSW)'},'ApBoardID':4,'ApChipID':0x8030,'ApSecurityDomain':1,'UniqueBuildID':b'id','Manifest':{'Cryptex1,SystemOS':{'Digest':b'x','Info':{'RestoreRequestRules':[]}},'LLB':{'Digest':b'y','Info':{'RestoreRequestRules':[{'Conditions':{'ApRequiresImage4':True},'Actions':{'ESEC':True}}]}}}}]}
        r=tss.request(tss.identity(m,'n104ap'),0x123456,b'n'*32,b's'*20)
        c.require(r['@ApImg4Ticket'] is True and r['ApECID']==0x123456 and 'Cryptex1,SystemOS' not in r and r['LLB'].get('ESEC') is True,'TSS signing request shape')
        report['checks']['tss_request']=True
        c.require(tss.fuse_kind(0x03)=='production' and tss.fuse_kind(0x01)=='development' and tss.fuse_kind(None)=='unknown','CPFM fuse state')
        try:
            tss.check(m,c.Device(0x123456,'iPhone12,1','n104ap','iPhone 11',0x01));refused=False
        except ValueError as error:
            refused='CPFM' in str(error)
        c.require(refused,'A development fused chip is refused before any request')
        report['checks']['cpfm_fuse']=True
        c.require(c.mode_name('DFU')=='dfu' and c.mode_name('Port DFU')=='portdfu' and c.mode_name('Recovery')=='recovery','Mode names follow the tools')
        c.require('DFU' in c.mode_refusal('dfu','normal') and 'Recovery' in c.mode_refusal('dfu','recovery'),'A refusal names both modes')
        report['checks']['named_modes']=True
        c.require(c.pwnd_tag('PWND: checkm8')=='checkm8' and c.pwnd_tag('MODE: DFU')=='' and 'checkm8' in c.mode_payload_text('dfu','checkm8'),'PWND is a qualifier on DFU, not a mode')
        report['checks']['pwnd_qualifier']=True
        import panicheader, struct as _struct
        _blob=bytearray(177); _struct.pack_into('<IIIQ',_blob,0,panicheader.MAGIC,0,6,0); _struct.pack_into('<II',_blob,20,177,0)
        _header=panicheader.read(bytes(_blob))
        c.require(_header and _header['version']==6 and _header['header_len']==177,'Panic header (FUNK) parse')
        report['checks']['panic_header']=True
        p=c.Plan(d,f,6733,Path('test.ipsw'),Path('test.log'),Path('engine'),'hash',(1,2),'hash')
        a=c.restore_args(p,Path('restore.log'))
        c.require(f.variant in a and not any(q in a for q in ('-e','--erase','-y','--no-input','--ignore-errors')),'Unsafe restore arguments')
        report['checks']['cryptex_mib']=6733
        c.require(not s.state()['ready'] and not s.state()['standard_ready'] and not s.restore(True,AGREEMENT_VERSION)['ok'],'Unsafe initial state')
        report['checks']['restore_gate']=True
        c.require(x.panic_analysis('{"panicString":"userspace watchdog timeout: thermalmonitord"}')['recognized'],'Panic parser')
        report['checks']['panic_parser']=True
        c.require(all(s.agreement(l)['text'] for l in LANGUAGES),'Agreement resource missing')
        report['checks']['languages']=list(LANGUAGES)
        # The window is a page assembled from the ui.html inside the exe. Nothing used to check
        # that it could be assembled at all, so a build that lost or broke ui.html reported a
        # sound install and opened a window with nothing in it.
        page=ui_html()
        c.require('window.__i18n=' in page and 'data-view="purple"' in page,'The window page does not assemble from the shipped ui.html')
        report['checks']['window_page']=len(page)
        # The page is written to disk and opened by URL, so it no longer has the string ceiling
        # that turned a 1.7 MB page into an empty window. This keeps a runaway catalogue from
        # turning the start into a wait.
        #
        # The page is ui.html with the whole catalogue in every language inside it, so it grows
        # with each page the app gains: the Apple diagnostics page and its rail put it past the
        # old 1.9 MB line while the page itself is 600 KB. The number is a runaway guard, not a
        # budget, so it is raised to twice the page and checked as a ceiling rather than a target.
        # Measured on 2026-12-30 with 1.28.0's catalogue: 1,963,792 characters, 2,401,201 bytes -
        # the byte figure is what a non-Latin catalogue costs, and it had reached the old ceiling.
        # Twice the page is the runaway guard; the page itself is 782 KB on disk.
        c.require(len(page.encode('utf-8'))<5_000_000,'The window page is larger than this build expects to write')
        c.require(json.loads((c.BASE/'release_config.json').read_text(encoding='utf-8')).get('github_repository')==c.OFFICIAL_REPO,'Official update configuration missing')
        report['checks']['update_repository']=True
        if os.name=='nt':
            import webview, clr_loader
            report['checks']['windows_runtime_imports']=True
            # A green report beside a blank window is the report lying. The window is drawn
            # by WebView2, so the runtime is part of what "this build is sound" means.
            runtime=webview2_version()
            report['checks']['renderer']={'webview2':runtime or 'missing','pywebview':_webview_version()}
            c.require(bool(runtime),'WebView2 Runtime is missing: the window has nothing to draw with')
        else:report['checks']['windows_runtime_imports']='not tested (non-Windows)'
        report['ok']=True
    except Exception:
        report['error']=traceback.format_exc()
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return 0 if report['ok'] else 1
