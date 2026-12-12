"""Independent optional tools; never change the Cryptex plan or invoke erase."""
import re, json, os, time, subprocess, plistlib, zipfile, shutil, urllib.request
from pathlib import Path
from datetime import datetime, timezone
import core as c

# Diagnostic hints, not a component-level diagnosis.
RULES={
 '1110':('Storage / update','Check free space and the actual restore log. Do not retry blindly.'),
 '14':('USB / IPSW / storage','Check cable, USB, firmware integrity and storage evidence.'),
 '9':('USB / interrupted restore','Check cable, direct USB port, drivers and host disconnect events.'),
 '4013':('Communication / hardware possible','Check USB and last failed stage; hardware diagnosis may be necessary.'),
 '4014':('Communication / hardware possible','Check USB and last failed stage; hardware diagnosis may be necessary.'),
 '3194':('Signing / network','Check Apple signing, network and host configuration.'),
 '21':('Restore validation / hardware possible','Check firmware and restore log; no hardware conclusion from code alone.'),
 '-100':('Install failure','Cryptex shortage requires explicit preallocation evidence and matching metrics.')}

def restore_diagnostics(text):
    e=c.analyse(text)
    # Restrict heuristic matches to the last attempt, and avoid arbitrary numbers.
    starts=list(re.finditer(r'(?im)^.*?(?:restore library built [^\n]*|\bStart flash\s*$)',text))
    current=text[starts[-1].start():] if starts else text
    cuts=list(re.finditer(r'(?im)^.*?==== end of previous restore log ====\s*$',current))
    if cuts:current=current[cuts[-1].end():]
    hits=[]
    for code,(area,hint) in RULES.items():
        pattern=r'(?i)(?:\b(?:error(?:\s+code)?|AMRError|result|status)\s*[:=]?\s*|Unable to restore iDevice\s*\()'+re.escape(code)+r'(?![\d.])'
        if re.search(pattern,current):hits.append({'code':code,'area':area,'hint':hint})
    return {'state':e.kind,'build':e.build,'cryptex_mib':e.proposed if e.kind=='confirmed' else None,'hints':hits,'note':'Confirmed Cryptex evidence enables only the original recovery workflow. Other matches are diagnostic hints, not an automatic repair.'}

PANIC_RULES=[('thermalmonitord','Thermal monitoring / sensor communication'),('missing sensor','Missing sensor signal; model-specific mapping required'),('userspace watchdog','Userspace watchdog / stalled service'),('watchdog','Watchdog timeout'),('baseband','Baseband communication / firmware'),('SEP','Secure Enclave context; not proof of failure'),('ANS','Storage controller context; not proof of NAND failure'),('SMC PANIC','SMC / sensor or power communication')]
def panic_analysis(text):
    # Apple .ips often has a one-line metadata JSON followed by a second JSON object.
    panic=None; product=''; version=''; found=False
    decoder=json.JSONDecoder(); remainder=text.lstrip('\ufeff \n\r\t')
    for _ in range(3):
        try:obj,end=decoder.raw_decode(remainder);remainder=remainder[end:].lstrip()
        except (ValueError,TypeError):break
        if isinstance(obj,dict):
            product=str(obj.get('product',obj.get('productType',product)))[:80];version=str(obj.get('os_version',obj.get('build',version)))[:100]
            if isinstance(obj.get('panicString'),str):panic=obj['panicString'];found=True
    if not found:
        m=re.search(r'(?im)^\s*(?:panic\(cpu[^\n]*|panicString\s*[:=].*|panic string\s*[:=].*)',text)
        if m:panic=text[m.start():m.start()+16000];found=True
    if not found: return {'recognized':False,'note':'No panicString found. Select a panic-full .ips or text report.'}
    hints=[{'marker':marker,'hint':hint} for marker,hint in PANIC_RULES if re.search(r'(?i)(?<!\w)'+re.escape(marker)+r'(?!\w)',panic)]
    sensors=re.findall(r'(?i)missing sensor\(s\)\s*:\s*([A-Za-z0-9_, -]{1,100})',panic)
    return {'recognized':True,'product':product,'version':version,'hints':hints,'sensor_codes':sensors[:5],'note':'Heuristic only. Compare repeated panic logs and model-specific service documentation. No automatic hardware diagnosis.'}

def tool(root,name):
    p=Path(root)/'deps/bin'/f'{name}.exe'; c.require(p.is_file(),f'Missing tool: {name}. Prepare engine.');return p

def run(root,name,args=(),timeout=30):
    c.require(os.name=='nt','Windows and Apple USB drivers required.')
    rc,out=c.command([tool(root,name),*args],c.env_for(root),timeout)
    c.require(rc==0,f'{name}: exit {rc}. Check cable, unlock and Trust.');return out.strip()

def normal_id(root):
    out=run(root,'idevice_id',['-l']); ids=[x.strip() for x in out.splitlines() if re.fullmatch(r'[0-9a-fA-F-]{20,50}',x.strip())]
    c.require(len(ids)==1,'Connect exactly one unlocked and trusted iPhone in Normal mode.');return ids[0]

def normal_info(root):
    u=normal_id(root); result={'mode':'Normal'}
    for key in ('ProductType','ProductVersion','BuildVersion','HardwareModel'):
        try:result[key]=run(root,'ideviceinfo',['-u',u,'-k',key])[:100]
        except (OSError,ValueError,subprocess.SubprocessError):result[key]='Unavailable'
    for domain,key in [('com.apple.mobile.battery','BatteryCurrentCapacity'),('com.apple.disk_usage','TotalDataAvailable'),('com.apple.disk_usage','TotalDiskCapacity')]:
        try:
            value=run(root,'ideviceinfo',['-u',u,'-q',domain,'-k',key]);result[key]=int(value) if value.isdigit() else 'Unavailable'
        except (OSError,ValueError,subprocess.SubprocessError):result[key]='Unavailable'
    return result

def device_info(root):
    try:
        out=run(root,'irecovery',['-q']); fields=dict(re.findall(r'(?m)^([A-Z]+):\s*([^\r\n]+)',out)); mode=fields.get('MODE','')
        if mode:return {'mode':mode,'product':fields.get('PRODUCT','Unavailable'),'board':fields.get('MODEL','Unavailable'),'name':fields.get('NAME','Unavailable')}
    except (ValueError,OSError,subprocess.SubprocessError):pass
    return normal_info(root)

def usb_check():
    c.require(os.name=='nt','Windows only.')
    # Only public model IDs/status; do not export serial/ECID from instance paths.
    cmd="Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -match 'VID_05AC' -and $_.InstanceId -notmatch 'PID_024F' } | Select-Object Status,Class,FriendlyName | ConvertTo-Json -Compress"
    rc,out=c.command(['powershell.exe','-NoProfile','-NonInteractive','-Command',cmd],timeout=30);c.require(rc==0,'USB inspection failed.')
    return json.loads(out) if out.strip() else []

def change_mode(root,action):
    if action=='exit_recovery':
        d=c.get_device(root); return run(root,'irecovery',['-i',hex(d.ecid),'-n']) or 'Exit Recovery requested; verify device screen.'
    u=normal_id(root);run(root,'ideviceinfo',['-u',u,'-k','ProductType'])
    if action=='enter_recovery': return run(root,'ideviceenterrecovery',[u]) or 'Recovery requested.'
    if action=='restart':return run(root,'idevicediagnostics',['-u',u,'restart']) or 'Restart requested.'
    raise ValueError('Unknown operation')

def copy_panics(root,dest):
    u=normal_id(root); dest=Path(dest);dest.mkdir(parents=True,exist_ok=False)
    run(root,'idevicecrashreport',['-u',u,'-k',str(dest)],timeout=180);return {'folder':str(dest),'panic_files':sum(1 for p in dest.rglob('*') if p.is_file() and 'panic' in p.name.lower())}

def encrypted_backup(root,dest):
    u=normal_id(root)
    flag=run(root,'ideviceinfo',['-u',u,'-q','com.apple.mobile.backup','-k','WillEncrypt'])
    c.require(flag.strip().lower() in ('true','1'),'Enable encrypted local backup in Apple Devices/iTunes first. Encryption state must be confirmed. No password is collected by HD Recovery.')
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=False)
    c.require(normal_id(root)==u,'Connected device changed.')
    proc=subprocess.Popen([str(tool(root,'idevicebackup2')),'-u',u,'backup','--full',str(dest)],env=c.env_for(root),creationflags=c.NEW_CONSOLE)
    c.require(proc.wait()==0,'Backup did not finish. Partial files retained.')
    manifests=list(dest.glob('*/Manifest.plist'));c.require(len(manifests)==1,'Cannot verify backup encryption.')
    with manifests[0].open('rb') as f:manifest=plistlib.load(f)
    c.require(manifest.get('IsEncrypted') is True,'Backup encryption not confirmed. Treat files as sensitive.')
    return {'folder':str(dest),'encrypted':True,'note':'Backup completed. A restore test is still needed to verify recoverability.'}

def catalog(product):
    c.require(re.fullmatch(r'iPhone\d+,\d+',product),'iPhone model identifier required.')
    req=urllib.request.Request('https://api.ipsw.me/v4/device/'+product+'?type=ipsw',headers={'User-Agent':'SRecovery'})
    with urllib.request.urlopen(req,timeout=20) as r:obj=json.loads(r.read(4*1024*1024))
    return [{'version':str(x.get('version','')),'build':str(x.get('buildid','')),'signed':x.get('signed') is True,'size':x.get('filesize')} for x in obj.get('firmwares',[])][:150]

def firmware_inventory():
    rows=[]
    for p in c.discover_ipsw():
        try:
            with zipfile.ZipFile(p) as z:
                x=z.getinfo('BuildManifest.plist');c.require(x.file_size<32*1024*1024,'Manifest too large');m=plistlib.loads(z.read(x))
            rows.append({'file':str(p),'version':m.get('ProductVersion'),'build':m.get('ProductBuildVersion'),'size':p.stat().st_size,'models':m.get('SupportedProductTypes',[])})
        except (OSError,ValueError,KeyError,zipfile.BadZipFile,plistlib.InvalidFileException):continue
    return rows

def session_history():
    root=c.DATA/'sessions';rows=[]
    if root.is_dir():
        for p in sorted(root.iterdir(),reverse=True)[:500]:
            log=p/'restore.log'
            if not log.is_file():continue
            try:
                with log.open('rb') as f:f.seek(max(0,log.stat().st_size-512*1024));tail=f.read().decode('utf-8','replace')
                rows.append({'session':p.name,'result':'Restore Finished (data not verified)' if re.search(r'(?m)^.*Status: Restore Finished\s*$',tail) else 'Not confirmed'})
            except OSError:pass
    return {'sessions':rows,'total':len(rows),'finished':sum(r['result'].startswith('Restore Finished') for r in rows)}

def release_check(repo):
    """Find the highest published numeric version, including preview releases.

    Never trust external download URLs or automatically install software.
    Only releases with both installer and checksum assets are eligible.
    """
    c.require(isinstance(repo,str) and repo.casefold()=='w5fy4stvm9-cpu/hd-recovery','Official release repository not configured.')
    repo='w5fy4stvm9-cpu/HD-Recovery'
    current=tuple(map(int,c.VERSION.split('.')))
    candidates=[]
    for page in range(1,11):
        url=f'https://api.github.com/repos/{repo}/releases?per_page=100&page={page}'
        req=urllib.request.Request(url,headers={'User-Agent':'SRecovery/'+c.VERSION,'Accept':'application/vnd.github+json'})
        with urllib.request.urlopen(req,timeout=20) as response:
            raw=response.read(8*1024*1024+1)
        c.require(len(raw)<=8*1024*1024,'GitHub release response too large.')
        rows=json.loads(raw)
        c.require(isinstance(rows,list) and len(rows)<=100,'Unexpected GitHub release response.')
        for item in rows:
            if not isinstance(item,dict) or item.get('draft') is not False or not item.get('published_at') or type(item.get('prerelease')) is not bool:continue
            tag=item.get('tag_name')
            m=re.fullmatch(r'v?(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})',tag or '') if isinstance(tag,str) else None
            if not m:continue
            assets=item.get('assets')
            if not isinstance(assets,list):continue
            names={a.get('name') for a in assets if isinstance(a,dict) and isinstance(a.get('name'),str) and a.get('state')=='uploaded' and type(a.get('size')) is int and a['size']>0}
            if not {'HDRecovery_Setup.exe','SHA256SUMS.txt'}<=names:continue
            candidates.append((tuple(map(int,m.groups())),not item['prerelease'],tag))
        if len(rows)<100:break
    else:raise ValueError('Too many release pages to verify; open the official release page manually.')
    base='https://github.com/'+repo+'/releases'
    if not candidates:return {'latest':None,'current':c.VERSION,'newer':False,'prerelease':None,'status':'no_eligible_release','page':base,'note':'No published release with installer and checksums found.'}
    version,stable,tag=max(candidates)
    return {'latest':tag,'current':c.VERSION,'newer':version>current,'prerelease':not stable,'status':'update_available' if version>current else 'up_to_date','page':base+'/tag/'+tag,'note':'Manual update only. Verify publisher signature and checksum before installing.'}

def standard_plan(root,ipsw,log):
    """Independent Update-only plan. Never substitute standard update for Cryptex evidence."""
    root,ipsw,log=map(lambda p:Path(p).resolve(),(root,ipsw,log))
    c.check_engine(root);d=c.get_device(root);f=c.firmware(ipsw,d)
    lh=c.sha(log);text=c.read_log(log);e=c.analyse(text);diag=restore_diagnostics(text)
    starts=list(re.finditer(r'(?im)^.*?restore library built [^\n]*',text));current=text[starts[-1].start():] if starts else text
    update=bool(re.search(r'(?i)requested restore behavior:\s*Update',current)) and not bool(re.search(r'(?i)requested restore behavior:\s*Erase',current))
    failure=bool(re.search(r'(?im)^.*State is now set to error:.*$',current))
    c.require(c.sha(log)==lh,'Log changed.')
    c.require(e.kind=='unknown' and update and failure and e.ecids==(d.ecid,) and e.build.lower()==f.build.lower(),'Standard Update requires a matching failed Update log without Cryptex/storage evidence.')
    c.require(not diag['hints'],'Recognized error requires diagnosis before another Update. Standard Update blocked.')
    stat=c.get_fingerprint(ipsw);c.verify_local_ipsw(ipsw,c.sign_info(d.product,f.build));sign=c.tss.require(c.read_manifest(ipsw),d);eh=c.sha(c.engine_bin(root))
    rc,out=c.command([c.engine_bin(root),'--no-action','-i',hex(d.ecid),'--variant',f.variant,ipsw],c.env_for(root),90)
    c.require(rc==0 and 'Found device in Recovery mode' in out and d.product in out,'Preflight failed.')
    c.require(c.sha(c.engine_bin(root))==eh and c.get_fingerprint(ipsw)==stat,'Files changed.')
    return c.Plan(d,f,0,ipsw,log,root,lh,stat,eh,sign)

def launch_standard(p):
    c.require(os.name=='nt' and p.value==0,'Standard Update only on Windows.')
    c.DATA.mkdir(parents=True,exist_ok=True);c.revalidate(p)
    c.require(c.analyse(c.read_log(p.log)).kind=='unknown','Cryptex or successful restore log detected. Standard Update blocked.')
    dest=c.DATA/'sessions'/time.strftime('%Y%m%d-%H%M%S');dest.mkdir(parents=True,exist_ok=False)
    log=dest/'restore.log';env=c.env_for(p.engine) # removes the override; never inject it here
    proc=subprocess.Popen(c.restore_args(p,log),env=env,cwd=dest,creationflags=c.NEW_CONSOLE)
    return proc,log

def verify_firmware(root,path):
    d=c.get_device(root);f=c.firmware(path,d);c.verify_local_ipsw(path,c.sign_info(d.product,f.build))
    # The catalog row says what was true when IPSW.me last looked; Apple says what is true now.
    sign=c.tss.check(c.read_manifest(path),d)
    return {'version':f.version,'build':f.build,'signing':{'signed':sign.signed,'status':sign.status,'message':sign.message,'ticket_bytes':sign.ticket_bytes,'checked_at':sign.checked_at},'status':'File hash and catalog row verified. Apple TSS signing checked for this iPhone: '+('signed' if sign.signed else 'NOT signed')}

def resumable_download(device,build,notify=lambda _:None):
    """Resume only a known signed catalog asset; never promote partial/unverified data."""
    from urllib.parse import urlparse
    import hashlib
    row=c.sign_info(device.product,build);url=row.get('url','');size=int(row.get('filesize',0))
    def apple_url(value):
        u=urlparse(value);h=(u.hostname or '').lower()
        c.require(u.scheme=='https' and (h.endswith('.apple.com') or h.endswith('.cdn-apple.com')) and not u.username and not u.password,'Invalid Apple CDN URL.');return u
    filename=apple_url(url).path.rsplit('/',1)[-1];c.require(re.fullmatch(r'[A-Za-z0-9_,.\-]+\.ipsw',filename,re.I) and 0<size<40*1024**3,'Invalid firmware metadata.')
    digest=str(row.get('sha256sum','')).lower();algo='sha256'
    if not re.fullmatch(r'[a-f0-9]{64}',digest):digest=str(row.get('sha1sum','')).lower();algo='sha1'
    c.require(re.fullmatch(r'[a-f0-9]{64}' if algo=='sha256' else r'[a-f0-9]{40}',digest),'Missing catalog checksum.')
    dest=c.DATA/'firmware';dest.mkdir(parents=True,exist_ok=True);final=dest/filename
    c.require(not final.exists(),'Firmware already exists; choose it on the Firmware page.')
    partial=dest/(filename+'.'+digest+'.partial');offset=partial.stat().st_size if partial.exists() else 0
    c.require(not partial.is_symlink() and 0<=offset<=size,'Invalid partial file.')
    c.require(shutil.disk_usage(dest).free>=size*3-offset,'Insufficient disk space.')
    class Redirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,req,fp,code,msg,headers,newurl):
            apple_url(newurl);return super().redirect_request(req,fp,code,msg,headers,newurl)
    opener=urllib.request.build_opener(Redirect())
    if offset<size:
        headers={'User-Agent':'SRecovery','Accept-Encoding':'identity'}
        if offset:headers['Range']=f'bytes={offset}-'
        with opener.open(urllib.request.Request(url,headers=headers),timeout=60) as res:
            apple_url(res.geturl());status=res.getcode()
            if offset and status==206:
                c.require(res.headers.get('Content-Range')==f'bytes {offset}-{size-1}/{size}','Unexpected Content-Range; partial retained.')
            elif status==200:offset=0
            else:raise ValueError('Unexpected HTTP response; partial retained.')
            total=offset;last=0
            with partial.open('ab' if offset else 'wb') as f:
                while True:
                    b=res.read(1024*1024)
                    if not b:break
                    total+=len(b);c.require(total<=size,'Unexpected response size.');f.write(b)
                    if time.monotonic()-last>4:notify(f'IPSW {total/1024**3:.2f} / {size/1024**3:.2f} GiB');last=time.monotonic()
            c.require(total==size,'Incomplete download; select Resume again.')
    try:c.verify_local_ipsw(partial,row)
    except ValueError:
        # Never reuse a full but invalid partial; keep for inspection under a different name.
        bad=partial.with_name(partial.name+'.invalid-'+str(time.time_ns()));partial.rename(bad);raise
    c.require(not final.exists(),'Destination already exists.')
    # Windows rename fails if the destination appeared; no replacement.
    partial.rename(final)
    try:c.require(c.firmware(final,device).build.lower()==build.lower(),'BuildManifest mismatch.')
    except Exception:
        final.rename(partial.with_name(partial.name+'.invalid-'+str(time.time_ns())));raise
    return final

def inspect_installer(path):
    c.require(os.name=='nt','Windows only.');p=Path(path);c.require(p.is_file() and p.suffix.lower()=='.exe','Select installer EXE.')
    # Pass path via environment, not interpolated into PowerShell source.
    env=os.environ.copy();env['SREC_PACKAGE']=str(p.resolve());cmd="$s=Get-AuthenticodeSignature -LiteralPath $env:SREC_PACKAGE; [pscustomobject]@{Status=$s.Status.ToString();Signer=$s.SignerCertificate.Subject;Thumbprint=$s.SignerCertificate.Thumbprint} | ConvertTo-Json -Compress"
    rc,out=c.command(['powershell.exe','-NoProfile','-NonInteractive','-Command',cmd],env,60);c.require(rc==0,'Signature inspection failed.')
    return {'sha256':c.sha(p),'authenticode':json.loads(out),'note':'Compare hash and signer fingerprint with an independently trusted publisher source. Does not install anything.'}
