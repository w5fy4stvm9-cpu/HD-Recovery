"""HD Recovery — local Windows workflow; no erase or automatic retries."""
from pathlib import Path
import os, re, subprocess, zipfile, plistlib, json, urllib.request, urllib.parse, hashlib, shutil, time, base64
from dataclasses import dataclass
import tss
from i18n import t, said

VERSION='1.26.0'
# The one place the official release repository is written down. Everything that builds a
# release URL or checks a checksum file reads it from here, so a second copy cannot drift.
OFFICIAL_REPO='w5fy4stvm9-cpu/HD-Recovery'
USER_AGENT='HDRecovery/'+VERSION
BASE=Path(__file__).resolve().parent
HOME=Path(os.environ.get('USERPROFILE', Path.home()))
DATA=Path(os.environ.get('LOCALAPPDATA',HOME))/'HDRecovery'
# The names this program used before it was renamed. They appear here and nowhere else:
# the folders are moved into the current names once, at startup, and after that nothing
# reads the old ones. Two literals, both in this one function, because one is a folder and
# the other is a folder inside the MSYS2 home; neither can be derived from the other.
LEGACY_NAMES={'data':'SalmanTSPRecovery','engine':'salmantsp-recovery-engine-v03'}


def _migrate_folder(old,new):
    """Move one pre-rename folder into its current name, once. Never deletes anything.

    A rename when both are on the same volume, a move when they are not. A failure leaves
    the old folder exactly where it was, so the data is still there to be found by hand.
    """
    try:
        if new.exists() or not old.exists():return False
        old.rename(new)
        return True
    except OSError:
        try:
            shutil.move(str(old),str(new))
            return True
        except OSError:
            return False


def migrate_legacy():
    """Carry an install made before the rename forward, then stop looking at the old names."""
    moved=[]
    if _migrate_folder(Path(os.environ.get('LOCALAPPDATA',HOME))/LEGACY_NAMES['data'],DATA):
        moved.append(str(DATA))
    home=MSYS/'home'
    try:
        for owner in home.iterdir():
            if _migrate_folder(owner/LEGACY_NAMES['engine'],owner/'hd-recovery-engine'):
                moved.append(str(owner/'hd-recovery-engine'))
    except OSError:
        pass
    return moved


MSYS=Path(r'C:\msys64')
# Run once at startup, after the folders it moves are named.
migrate_legacy()
NO_WINDOW=getattr(subprocess,'CREATE_NO_WINDOW',0)
NEW_CONSOLE=getattr(subprocess,'CREATE_NEW_CONSOLE',0)
MARKER=b'IDEVICERESTORE_CRYPTEX_SIZE_MIB'
COMMIT='60192e9'

@dataclass(frozen=True)
class Device:
    ecid:int
    product:str
    board:str
    name:str='iPhone'
    # The two descriptor fields the phone prints itself and nothing used to read.
    # CPFM is the fuse byte; None means the phone did not report one, which is
    # what a booted phone looks like. SRTG is the running bootloader's version tag.
    cpfm:int|None=None
    srtg:str=''

    @property
    def fuse(self):
        return tss.fuse_kind(self.cpfm)

@dataclass(frozen=True)
class Evidence:
    kind:str
    reason:str
    build:str=''
    ecids:tuple=()
    declared:int=0
    needed:int=0
    free:int=0
    update:bool=False
    @property
    def proposed(self): return self.declared + self.free - self.needed + 150

@dataclass(frozen=True)
class Firmware:
    version:str
    build:str
    variant:str
    real:int

@dataclass(frozen=True)
class Plan:
    device:Device
    fw:Firmware
    value:int
    ipsw:Path
    log:Path
    engine:Path
    log_hash:str
    ipsw_stat:tuple
    engine_hash:str
    signing:object=None


def require(ok,msg):
    if not ok: raise ValueError(msg)

def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()

def mac(value):
    """A hardware address in the casing the phone shows it in: FC:66:CF:18:66:B7.

    The About screen prints the Wi-Fi and Bluetooth addresses in upper case and ideviceinfo
    prints the same bytes in lower case, so one field would otherwise appear in two casings
    depending on where it was read or which page printed it.
    """
    return str(value or '').strip().upper()

def read_bytes(path):
    p=Path(path); require(p.is_file(),t('Файл журнала не найден.'))
    require(p.stat().st_size<=100*1024*1024,t('Журнал больше 100 МБ; выберите отдельную попытку.'))
    return p.read_bytes()

def decode_bytes(b):
    """The text of a log file, whichever of the encodings these tools write it in."""
    if b.startswith((b'\xff\xfe',b'\xfe\xff')): return b.decode('utf-16',errors='replace')
    if b[:4096].count(b'\x00')>100: return b.decode('utf-16-le',errors='replace')
    return b.decode('utf-8-sig',errors='replace')

def read_log(path):
    return decode_bytes(read_bytes(path))

def analyse(text):
    # iTunes can append multiple sessions. Restrict to the latest host header.
    starts=list(re.finditer(r'(?im)^.*?restore library built [^\n]*',text))
    if starts: text=text[starts[-1].start():]
    else:
        starts=list(re.finditer(r'(?im)^.*?\bStart flash\s*$',text))
        if starts: text=text[starts[-1].start():]
    # Apple's host log may contain a copied older on-device log. Ignore it for current metrics.
    cut=list(re.finditer(r'(?im)^.*?==== end of previous restore log ====\s*$',text))
    current=text[cut[-1].end():] if cut else text
    builds=re.findall(r'(?i)Software payload version:\s*([0-9]+[A-Z][0-9]+[a-z]?)',text)
    if not builds: builds=re.findall(r'(?im)(?:Product Build:|BuildNumber\s*=>|new OS version:|Product BuildVersion:)\s*([0-9]+[A-Z][0-9]+[a-z]?)',current)
    build=builds[-1] if builds else ''
    ids=set()
    for m in re.finditer(r'(?im)^(?:\[[^\n\]]+\]\s*)?\s*ECID:\s*(0x[0-9a-f]+|[0-9]+)\s*$',text):
        s=m[1]; ids.add(int(s,16 if s.lower().startswith('0x') else 10))
    update=bool(re.search(r'(?i)requested restore behavior:\s*Update|Customer Upgrade Install \(IPSW\)',text)) and not bool(re.search(r'(?i)requested restore behavior:\s*Erase',text))
    if re.search(r'(?im)^.*Status:\s*Restore Finished\s*$',current):
        return Evidence('success','В журнале уже есть успешное завершение. Повторный запуск заблокирован.',build,tuple(sorted(ids)))
    terminal=list(re.finditer(r'(?im)^.*State is now set to error:.*$',current))
    if terminal and not re.search(r'(?i)failed to install splat',current[terminal[-1].start():]):
        return Evidence('unknown','Последняя ошибка хоста не подтверждает install_splat.',build,tuple(sorted(ids)))
    splat=bool(re.search(r'(?i)failed to install splat',current))
    failure=list(re.finditer(r'(?i)Failed preallocation[^\r\n]*?/mnt9/cryptex1/current/os\.dmg',current))
    sizes=list(re.finditer(r'(?i)Size of Cryptex1,SystemOS is (\d+) MB',current))
    pairs=list(re.finditer(r'(?i)SpaceNeededForRestore:\s*(\d+) MB\s*ContainerFreeSpace:\s*(\d+) MB',current))
    if failure and sizes and pairs and splat:
        f=failure[-1]; pp=[x for x in pairs if x.start()<f.start()]; ss=[x for x in sizes if pp and x.start()<pp[-1].start()]
        if pp and ss and re.search(r'(?i)Failed preallocation due to space',current[f.start():]) and re.search(r'(?i)failed to install splat',current[f.start():]):
            d=int(ss[-1][1]); n,fr=map(int,pp[-1].groups())
            # Refuse mixed or stale metrics followed by another space check.
            if pairs[-1].start()==pp[-1].start() and sizes[-1].start()==ss[-1].start():
                return Evidence('confirmed','Недостаток места при выделении Cryptex подтверждён.',build,tuple(sorted(ids)),d,n,fr,update)
    if splat or failure or re.search(r'(?i)Unable to restore iDevice\s*\(-100\)',current):
        return Evidence('suspected','Сбой установки обнаружен, но доказательств и чисел для безопасного расчёта недостаточно.',build,tuple(sorted(ids)))
    return Evidence('unknown','Подтверждённая ошибка Cryptex в последней попытке не найдена.',build,tuple(sorted(ids)))

def cpfm_value(value):
    """The fuse byte irecovery prints as 0x03, or None when it printed nothing usable."""
    m=re.fullmatch(r'(?:0x)?([0-9a-fA-F]{1,2})',(value or '').strip())
    return int(m.group(1),16) if m else None


def srtg_value(value):
    """The bootloader version tag irecovery printed, or '' when it printed N/A."""
    s=(value or '').strip()
    return '' if s.upper()=='N/A' else s


# The MODE words irecovery's own tool can print (tools/irecovery.c, mode_to_str):
# Recovery, DFU, Port DFU, WTF, and the KIS debug line. It has no Restore word, so
# the app names the modes it can actually receive rather than a mode nobody sends.
# Nothing here reads a USB PID: the mode comes from the word the bootloader prints.
# The mode vocabulary is the one the field already uses. idevicerestore's own table
# (src/common.c, idevicerestore_modes) is: Unknown, WTF, DFU, Recovery, Restore, Normal,
# Port DFU, and it prints "Found device in %s mode". irecovery's tool prints the same
# words for the modes it can see (tools/irecovery.c, mode_to_str). The app keeps those
# words and localises only the word "mode" around them, so a technician reads the same
# names here as in the tools he already runs. Nothing here reads a USB PID.
MODE_NAMES={'recovery':'Recovery','dfu':'DFU','portdfu':'Port DFU','wtf':'WTF','restore':'Restore','booted':'Normal','unknown':'Unknown','absent':''}
# Every name MODE_NAMES carries maps to itself, because the app reads the bootloader's word and
# its own name through the same function: core.attached_state has already turned "Booted" into
# 'booted', and passing that back through here read as 'unknown'. The card said "Mode: Unknown"
# over a phone the row beneath it called booted.
MODE_ALIASES={'recovery':'recovery','dfu':'dfu','port dfu':'portdfu','portdfu':'portdfu','dfu via debug usb (kis)':'portdfu','wtf':'wtf','restore':'restore','normal':'booted','booted':'booted','unknown':'unknown','absent':'absent'}


def mode_name(raw):
    """irecovery's MODE word, as one of the names idevicerestore's table uses."""
    return MODE_ALIASES.get(' '.join(str(raw or '').split()).lower(),'unknown')


class ModeError(ValueError):
    """A refusal that names the mode the phone is in and the mode the action needed."""
    def __init__(self,message,mode):
        super().__init__(message); self.mode=mode


def mode_refusal(found,needed='recovery'):
    """The sentence for a phone in the wrong mode. `found` is a mode_name value."""
    found=found if found in MODE_NAMES else 'unknown'
    mode=MODE_NAMES[found]
    if needed=='normal':
        if found=='recovery':return t('Телефон в режиме Recovery. Для скачивания отчётов нужен режим Normal (iOS загружен): выйдите из Recovery и включите телефон.')
        if found=='dfu':return t('Телефон в режиме DFU. Для скачивания отчётов нужен режим Normal (iOS загружен): выйдите из DFU и включите телефон.')
        if found=='absent':return t('Телефон не найден: не подключён, выключен или не отвечает. Для скачивания отчётов нужен включённый телефон.')
        if found=='unknown':return t('Режим телефона: Unknown. Для скачивания отчётов нужен режим Normal (iOS загружен).')
        return t('Телефон в режиме {mode}. Для скачивания отчётов нужен режим Normal (iOS загружен).',mode=mode)
    if found=='dfu':return t('Телефон в режиме DFU, а не в режиме Recovery. DFU — это чёрный экран и ожидание прошивки. Выйдите из DFU и подключите телефон в режиме Recovery.')
    if found=='portdfu':return t('Телефон в режиме Port DFU, а не в режиме Recovery. Выйдите из Port DFU и подключите телефон в режиме Recovery.')
    if found=='booted':return t('Телефон в режиме Normal (iOS загружен). Выключите его и включите в режиме Recovery.')
    if found=='absent':return t('Телефон не найден: не подключён, выключен или не отвечает. Проверьте Recovery, кабель, USB и драйверы Apple, но не меняйте драйверы вслепую. Нужен режим Recovery.')
    if found=='unknown':return t('Режим телефона: Unknown. Переведите телефон в режим Recovery и повторите.')
    return t('Телефон в режиме {mode}, а не в режиме Recovery. Переведите телефон в режим Recovery и повторите.',mode=mode)


def mode_payload_text(mode,pwnd=''):
    """The sentence the card shows for one mode. One place, so the card cannot drift."""
    if mode=='dfu' and pwnd:
        # The fields in a pwned descriptor were written by the payload, not by the phone's
        # own bootrom, so nothing in it is a fact about this phone. Saying that is the whole
        # point of the state: a technician reading CPID or ECID off it would be misled.
        # The mode is not repeated here: the pill names it, and a Latin token glued to
        # Arabic prose with a colon is exactly the seam this line must not have.
        return t('Описание записал эксплойт ({pwnd}), а не загрузчик телефона, поэтому его поля, включая CPID и ECID, могут быть не от этого телефона, и по ним нельзя выбирать модель, сборку или проверять подпись.',pwnd=pwnd)
    if mode=='noengine':
        return t('Движок не подготовлен: без irecovery режим телефона не прочитать. Подготовьте движок и нажмите «Проверить снова».')
    if mode=='booted':
        return t('Телефон в режиме Normal. Кнопка ниже читает отчёты с него: телефон должен быть разблокирован и доверен этому компьютеру.')
    return mode_refusal(mode,'normal')


def mode_payload_need(mode,pwnd=''):
    """What the action needs, on its own line, so the reason is read before the instruction."""
    if mode=='dfu' and pwnd:
        return t('Для скачивания отчётов нужен режим Normal: выйдите из DFU и включите телефон.')
    return ''


def mode_payload(root):
    """What the panic card shows: the mode, whether an exploit wrote the descriptor, and the words.

    Four keys only: nothing here can be handed to a model lookup, a build choice or a
    signing request, which is what keeps a pwned reading out of those decisions.
    """
    mode,pwnd=attached_state(root)
    text=mode_payload_text(mode,pwnd);need=mode_payload_need(mode,pwnd)
    # The reading is cached in the window for as long as the phone stays in that mode, so the
    # sentence cannot be the only thing carried: a string read in one language would stay in
    # that language for every repaint. The key and its values travel with it.
    told=said(text);told_need=said(need)
    return {'mode':mode,'pwnd':pwnd,'text':text,'need':need,
            'text_key':told['key'],'text_fields':told['fields'],
            'need_key':told_need['key'],'need_fields':told_need['fields']}


def mode_error(found,needed='recovery'):
    return ModeError(mode_refusal(found,needed),found)


def booted(root,timeout=20):
    """True when a booted phone answers on usbmux. Only asked after irecovery found nothing."""
    try:
        rc,out=command([Path(root)/'deps/bin/idevice_id.exe','-l'],env_for(root),timeout)
    except (OSError,ValueError,subprocess.SubprocessError):
        return False
    return rc==0 and any(re.fullmatch(r'[0-9a-fA-F-]{20,50}',x.strip()) for x in out.split())


PWND_RE=re.compile(r'PWND:\s*\[?([^\]\r\n]*)')


def pwnd_tag(out):
    """The tag the exploit payload wrote into the descriptor, or '' when the phone wrote it.

    irecovery prints it as its own line (tools/irecovery.c:196-201) when the bootloader's
    serial string carries PWND:[...], and checkm8 appends " PWND:[checkm8]" there
    (ipwndfu, src/checkm8_arm64.S:84). A pwned phone is still DFU on the same PID: this is
    a qualifier, never a mode, and it never becomes a model, a build, or a signing input.
    """
    m=PWND_RE.search(out or '')
    return re.sub(r'[^A-Za-z0-9._-]','',(m.group(1) if m else '').strip())[:40]


_LAST_SEEN = {'at': 0.0}


def _seen(mode):
    """Remember when a phone last answered, so one empty read is not taken for a departure."""
    if mode and mode != 'absent':
        _LAST_SEEN['at'] = time.time()


def _seen_recently(seconds=20.0):
    return bool(_LAST_SEEN['at']) and (time.time() - _LAST_SEEN['at']) < seconds


def attached_reading(root,timeout=20):
    """Everything one look at the bus says: the mode, the marker, and the text irecovery printed.

    One spawn, and one place the question is answered. The mode the card shows and the mode the
    timeline writes down are this function's answer, so the two can never name one phone two
    different ways. The text is kept because the identifiers a technician reads - CPID, ECID,
    the serial - are in it, and a caller that shows them parses it with devicestate.read.

    The engine check comes first: without irecovery nothing was read, and reporting
    "no phone" for a phone nobody looked for is the same mistake as guessing a mode.
    """
    if not (Path(root)/'deps/bin/irecovery.exe').is_file():
        return {'mode':'noengine','pwnd':'','output':''}
    try:
        rc,out=command([Path(root)/'deps/bin/irecovery.exe','-q'],env_for(root),timeout)
    except (OSError,ValueError,subprocess.SubprocessError):
        rc,out=1,''
    if rc==0:
        m=re.search(r'(?m)^MODE:\s*([^\r\n]+)',out)
        if m:
            mode=mode_name(m.group(1)); _seen(mode)
            return {'mode':mode,'pwnd':pwnd_tag(out),'output':out}
    mode='booted' if booted(root,timeout) else 'absent'
    if mode=='absent' and _seen_recently():
        # A phone that answered a moment ago does not leave because one read came back empty:
        # the bus re-enumerates while a mode changes, and another program holding the device
        # makes irecovery print nothing. One more look before "not found" is written down, so
        # the log cannot say the phone is gone while the card beside it still shows its identity.
        time.sleep(0.4)
        try:
            rc2,out2=command([Path(root)/'deps/bin/irecovery.exe','-q'],env_for(root),timeout)
        except (OSError,ValueError,subprocess.SubprocessError):
            rc2,out2=1,''
        if rc2==0:
            m=re.search(r'(?m)^MODE:\s*([^\r\n]+)',out2)
            if m:
                mode=mode_name(m.group(1)); _seen(mode)
                return {'mode':mode,'pwnd':pwnd_tag(out2),'output':out2}
    if mode!='absent':_seen(mode)
    return {'mode':mode,'pwnd':'','output':out}


def attached_state(root,timeout=20):
    """(mode, pwnd) for the phone attached now.

    The two-word summary of attached_reading, kept because half the app asks only which mode
    the phone is in and never looks at the text.
    """
    reading=attached_reading(root,timeout)
    return (reading['mode'],reading['pwnd'])



def attached_mode(root):
    """The mode alone, for callers that do not need the qualifier."""
    return attached_state(root)[0]


def parse_device(out):
    d={k:v.strip() for k,v in re.findall(r'(?m)^([A-Z]+):\s*([^\r\n]+)',out)}
    mode=mode_name(d.get('MODE',''))
    if mode!='recovery':raise mode_error(mode,'recovery')
    require(re.fullmatch(r'0x[0-9a-fA-F]+',d.get('ECID','')) and re.fullmatch(r'iPhone\d+,\d+',d.get('PRODUCT','')) and re.fullmatch(r'[A-Za-z0-9]+',d.get('MODEL','')),t('Не удалось однозначно определить iPhone.'))
    srtg=d.get('SRTG','').strip()
    return Device(int(d['ECID'],16),d['PRODUCT'],d['MODEL'],d.get('NAME','iPhone'),
                  cpfm_value(d.get('CPFM','')),srtg_value(srtg))

def read_manifest(path):
    p=Path(path); require(p.is_file() and p.suffix.lower()=='.ipsw',t('Выберите оригинальный файл IPSW.'))
    with zipfile.ZipFile(p) as z:
        x=z.getinfo('BuildManifest.plist'); require(x.file_size<32*1024*1024,t('Необычный BuildManifest.'))
        return plistlib.loads(z.read(x))

def firmware(path,device):
    m=read_manifest(path)
    require(device.product in m.get('SupportedProductTypes',[]),t('IPSW не соответствует модели телефона.'))
    found=set()
    for item in m.get('BuildIdentities',[]):
        i=item.get('Info',{})
        if i.get('DeviceClass','').lower()==device.board.lower() and i.get('RestoreBehavior','').lower()=='update':
            size=i.get('Cryptex1,SystemOSSize'); variant=i.get('Variant','')
            if isinstance(size,int) and size>0 and variant=='Customer Upgrade Install (IPSW)': found.add((size,variant))
    require(len(found)==1,t('Не найден однозначный Customer Upgrade Install для платы.'))
    size,var=found.pop(); return Firmware(str(m['ProductVersion']),str(m['ProductBuildVersion']),var,size)

def calculate(e,d,f):
    require(e.kind=='confirmed',e.reason)
    require(e.ecids==(d.ecid,), t('ECID в журнале не подтверждает именно подключённый телефон. Нужен подробный оригинальный журнал.'))
    require(e.update,t('Журнал не подтверждает режим Update.'))
    require(e.build and e.build.lower()==f.build.lower(),t('Номер сборки в журнале не совпадает с IPSW.'))
    require(e.declared==f.real,t('Журнал уже использовал другой размер Cryptex или другую прошивку. Автоматический повтор запрещён.'))
    # Conservative preview envelope; other cases require manual specialist review.
    require(0<e.needed<=e.free and 0<e.proposed-f.real<=2048,t('Расчёт вне консервативного диапазона этой версии. Нужен ручной анализ.'))
    return e.proposed

def env_for(root):
    env=os.environ.copy(); env.pop(MARKER.decode(),None)
    msys=next((x for x in Path(root).parents if (x/'mingw64/bin').is_dir()),MSYS)
    env['PATH']=os.pathsep.join([str(Path(root)/'deps/bin'),str(msys/'mingw64/bin'),env.get('PATH','')]); return env

def command(args,env=None,timeout=60):
    argv=[str(x) for x in args]
    try:
        p=subprocess.run(argv,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout,creationflags=NO_WINDOW)
    except FileNotFoundError:
        # One place for every spawn: a missing program becomes a sentence naming it, so
        # no page can ever print a raw [WinError 2] to a technician.
        raise ValueError(t('Не удалось запустить {name}: файл не найден.',name=Path(argv[0]).name)) from None
    return p.returncode,p.stdout.decode('utf-8',errors='replace')

def payload_engine():
    """Where a downloaded engine lives: the app's own data folder, never an MSYS tree."""
    return DATA/'engine'


def default_engine():
    # A downloaded engine is the normal case and it is ours, so it is looked at first.
    # The MSYS2 tree stays as the fallback for a machine that built the engine from source.
    try:
        if (payload_engine()/'deps/bin/idevicerestore.exe').is_file(): return payload_engine()
    except OSError: pass
    home=MSYS/'home'
    try:
        candidates=[p/'hd-recovery-engine' for p in home.iterdir()]+[p/'iphone-recovery' for p in home.iterdir()]+[p/'pcalman-recovery-engine-v02' for p in home.iterdir()]
        for p in candidates:
            if (p/'deps/bin/idevicerestore.exe').is_file(): return p
    except OSError: pass
    return home/os.environ.get('USERNAME','user')/'hd-recovery-engine'

def engine_bin(root): return Path(root)/'deps/bin/idevicerestore.exe'

# The payload's contents are named once, in this file, and the engine build reads the same
# list. A tool that is added to the code and not to the payload is what the technician found
# three times over: a page that offers something and a folder that has nothing behind it.
ENGINE_MANIFEST=BASE/'engine'/'payload.txt'

def engine_tools():
    """(name, required) for every tool the payload carries, in manifest order.

    The manifest is a plain text file because the engine build reads it too, and a build
    script cannot import this module. A line starting with ? is optional.
    """
    tools=[]
    for line in ENGINE_MANIFEST.read_text(encoding='utf-8').splitlines():
        line=line.strip()
        if not line or line.startswith('#'):
            continue
        optional=line.startswith('?')
        tools.append((line.lstrip('?').strip(),not optional))
    return tuple(tools)

def usable_file(path):
    """A tool is present when the file has bytes in it.

    An interrupted download, a killed unpack or a disk that filled up leaves a file with the
    right name and nothing in it, and `is_file()` calls that present: the card then says the
    engine is complete and the first spawn fails on a zero-byte exe. A name is not a tool.
    """
    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def engine_missing(root):
    """Names of the required payload tools this engine folder does not have.

    A version check cannot answer this: the payload on a technician's machine can answer
    `--version` for years while a tool added later was never unpacked there. This is the
    question that finds that folder.
    """
    bin_dir=Path(root or '')/'deps/bin'
    missing=[]
    for name,required in engine_tools():
        if not required:
            continue
        if not usable_file(bin_dir/f'{name}.exe'):
            missing.append(name)
    return tuple(missing)


def check_engine(root):
    exe=engine_bin(root); ir=Path(root)/'deps/bin/irecovery.exe'
    require(exe.is_file() and ir.is_file(),t('Движок не готов. Нажмите «Подготовить движок».'))
    require(MARKER in exe.read_bytes(),t('Маркер оригинального патча не обнаружен.'))
    rc,out=command([exe,'--version'],env_for(root),20)
    require(rc==0 and COMMIT in out,t('Версия движка отличается от проверенной сборки или не запускается.'))
    return out.strip()

# The sentence both log panes say when the engine has no log reader. One key, used by the live
# log (syslogrelay) and the service watch (servicewatch), so the two cards cannot drift into two
# different explanations of the same missing file.
LOG_TOOL_MISSING='В движке нет средства чтения журнала (idevicesyslog.exe). Нажмите «Подготовить движок», чтобы скачать движок заново.'

# Tools this build does not promise. idevicesyslog used to be listed here, which is how a card
# could offer a log and find no tool for it: it is part of the payload now (engine/payload.txt),
# so its absence is a broken payload, not a build that chose not to ship it.
OPTIONAL_TOOLS=('ideviceinstaller',)

def absent_tools(root):
    """Every tool payload.txt names that this folder does not have, required or optional.

    `engine_missing` answers "is this engine broken", which is about the required tools only.
    This answers "is this payload older than the build", and an optional tool the build can use
    is exactly as much evidence of that as a required one: the wallpaper reader reached a
    technician's machine this way - the new exe installed, the old payload stayed, and the tool
    it wanted was never there.
    """
    bin_dir=Path(root or '')/'deps/bin'
    return tuple(name for name,_required in engine_tools() if not usable_file(bin_dir/f'{name}.exe'))


def missing_tools(root):
    """Optional tools the Apps page needs. The restore engine works without them,
    so this is a separate question from whether the engine itself is ready."""
    return tuple(name for name in OPTIONAL_TOOLS if not usable_file(Path(root)/'deps/bin'/f'{name}.exe'))

def get_device(root):
    rc,out=command([Path(root)/'deps/bin/irecovery.exe','-q'],env_for(root),30)
    if rc!=0:
        # No bootloader mode answered. A phone that answers on usbmux instead is booted, and
        # saying so is the difference between "wrong mode" and "nothing plugged in".
        if booted(root):raise mode_error('booted','recovery')
        raise mode_error('absent','recovery')
    return parse_device(out)

def get_fingerprint(p):
    s=Path(p).stat(); return (s.st_size,s.st_mtime_ns)

# Which way the last catalogue read went: 'system' through the proxy Windows names, or
# 'direct' with the proxies switched off. The page says so when it had to go direct,
# because that is a fact about this machine and not about the build.
LAST_ROUTE=''


def _resolution_fault(error):
    """True when the name itself never resolved: the fault a proxy or a VPN leaves behind.

    A proxy that urllib picks up and cannot use answers getaddrinfo failed on a machine
    whose browser is online, so the same URL is worth one more try without it.
    """
    text=str(error).lower()
    return ('getaddrinfo' in text or 'name or service not known' in text or '11001' in text
            or 'name resolution' in text or 'temporary failure' in text)


def open_url(url,headers=None,timeout=18,data=None,opener=None):
    """(body, route) for one URL: through the system proxy, then once without it.

    Two things this fixes. A system proxy or VPN that the browser is fine with can make
    urllib fail on the name, so the second attempt goes out with ProxyHandler({}); the
    route that answered is returned so the caller can say which one it was. And a failure
    names the host and the exact URL, because "urlopen error" on its own cannot be traced
    back to the call that raised it.
    """
    host=urllib.parse.urlsplit(url).hostname or url
    req=urllib.request.Request(url,data=data,headers=dict(headers or {}))
    if opener is not None:
        with opener.open(req,timeout=timeout) as res:return res.read(8*1024*1024),'given'
    last=None
    for route in ('system','direct'):
        op=None if route=='system' else urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with (op.open(req,timeout=timeout) if op else urllib.request.urlopen(req,timeout=timeout)) as res:
                return res.read(8*1024*1024),route
        except Exception as error:
            last=error
            if route=='system' and not _resolution_fault(error):break
    raise ValueError(t('Не удалось открыть {host}: {error}. Адрес: {url}',
                       host=host,error=str(last)[:200],url=url)) from None


def ipsw_catalog(product,timeout=18):
    """The public IPSW.me catalog for one model. Nothing about the device is sent."""
    global LAST_ROUTE
    body,route=open_url('https://api.ipsw.me/v4/device/'+product+'?type=ipsw',
                        {'User-Agent':USER_AGENT},timeout)
    LAST_ROUTE=route
    return json.loads(body)

def catalog_row(product,build,signed_only=True):
    """The catalogue's own row for one build of one model. Nothing about the device is sent.

    `signed_only` is the difference between the two questions a technician can ask. A
    restore needs Apple to sign the build now, so it asks for a signed row. A download
    only needs the build to exist for this model: the size and the hash he is promised
    come from the same row, and an old build that Apple stopped signing is still a file
    worth having on the bench. Whichever he picks, the row is read here and not taken
    from the page, so a build the page listed and the catalogue no longer carries is
    refused instead of downloaded.
    """
    # Public third-party catalog; no ECID, serial, or logs are sent.
    require(re.fullmatch(r'iPhone\d+,\d+',product),t('Неверная модель.'))
    data=ipsw_catalog(product)
    rows=[f for f in data.get('firmwares',[]) if str(f.get('buildid','')).lower()==build.lower()]
    require(len(rows)==1,t('Каталог IPSW.me не знает эту сборку для этой модели.'))
    if signed_only:require(rows[0].get('signed') is True,t('Каталог IPSW.me не подтверждает, что эта сборка подписывается. Запуск заблокирован.'))
    return rows[0]

def sign_info(product,build):
    return catalog_row(product,build,True)

def verify_local_ipsw(path,row):
    p=Path(path); size=int(row.get('filesize',0)); require(size>0 and p.stat().st_size==size,t('Размер IPSW не совпадает с каталогом.'))
    expected=str(row.get('sha256sum','')).lower(); algorithm='sha256'
    if not re.fullmatch(r'[a-f0-9]{64}',expected):expected=str(row.get('sha1sum','')).lower(); algorithm='sha1'
    require(re.fullmatch(r'[a-f0-9]{64}' if algorithm=='sha256' else r'[a-f0-9]{40}',expected),t('Каталог не предоставляет контрольную сумму.'))
    before=get_fingerprint(p); h=hashlib.new(algorithm)
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(4*1024*1024),b''):h.update(chunk)
    require(h.hexdigest()==expected and get_fingerprint(p)==before,t('Контрольная сумма IPSW не совпадает или файл изменился.'))

def make_plan(root,ipsw,log,online=True):
    root,ipsw,log=map(lambda x:Path(x).resolve(),(root,ipsw,log))
    check_engine(root); d=get_device(root); f=firmware(ipsw,d)
    before=sha(log); e=analyse(read_log(log)); require(sha(log)==before,t('Журнал изменился во время проверки.'))
    value=calculate(e,d,f)
    stat=get_fingerprint(ipsw)
    if online: verify_local_ipsw(ipsw,sign_info(d.product,f.build))
    # Ask Apple itself, before the device is touched: a catalog row can be stale,
    # and an unsigned build fails at the signing stage after time is spent.
    sign=tss.require(read_manifest(ipsw),d) if online else None
    exe=engine_bin(root); before_exe=sha(exe)
    rc,out=command([exe,'--no-action','-i',hex(d.ecid),'--variant',f.variant,ipsw],env_for(root),90)
    require(rc==0 and 'Found device in Recovery mode' in out and d.product in out,t('Предварительная проверка idevicerestore не прошла.'))
    require(sha(exe)==before_exe and get_fingerprint(ipsw)==stat,t('Файлы изменились во время проверки.'))
    return Plan(d,f,value,ipsw,log,root,before,stat,before_exe,sign)

def restore_args(plan,logfile):
    return [str(engine_bin(plan.engine)),'-d','-P','-i',hex(plan.device.ecid),'--variant',plan.fw.variant,'--logfile='+str(logfile),str(plan.ipsw)]

def revalidate(plan):
    require(get_device(plan.engine)==plan.device,t('Подключён другой телефон или изменился режим.'))
    require(sha(plan.log)==plan.log_hash and get_fingerprint(plan.ipsw)==plan.ipsw_stat and sha(engine_bin(plan.engine))==plan.engine_hash,t('После диагностики изменились файлы. Повторите проверку.'))
    require(firmware(plan.ipsw,plan.device)==plan.fw,t('Изменился BuildManifest.'))
    verify_local_ipsw(plan.ipsw,sign_info(plan.device.product,plan.fw.build))
    # Last gate before the engine starts: signing can be revoked between the
    # preflight and this moment, and this is the check that has to be fresh.
    tss.require(read_manifest(plan.ipsw),plan.device)
    require(get_device(plan.engine)==plan.device,t('Телефон изменился во время проверки IPSW.'))
    require(shutil.disk_usage(DATA).free>=2*plan.ipsw_stat[0], t('Недостаточно места в рабочей папке. Освободите хотя бы два размера IPSW.'))

def launch_restore(plan):
    require(os.name=='nt',t('Реальное восстановление доступно только на Windows.'))
    DATA.mkdir(parents=True,exist_ok=True); revalidate(plan)
    run=DATA/'sessions'/time.strftime('%Y%m%d-%H%M%S'); run.mkdir(parents=True,exist_ok=False)
    logfile=run/'restore.log'; env=env_for(plan.engine); env[MARKER.decode()]=str(plan.value)
    # Native console preserves every upstream safety prompt. No stdin automation.
    proc=subprocess.Popen(restore_args(plan,logfile),env=env,cwd=run,creationflags=NEW_CONSOLE)
    return proc,logfile

def candidate_roots(extra=None):
    roam=Path(os.environ.get('APPDATA',HOME/'AppData/Roaming')); local=Path(os.environ.get('LOCALAPPDATA',HOME/'AppData/Local'))
    program=Path(os.environ.get('PROGRAMDATA',r'C:\ProgramData'))
    roots=[roam/'Apple Computer/iTunes/iPhone Updater Logs',roam/'Apple Computer/Logs',local/'Apple Computer/Logs',HOME/'Apple/Logs',program/'Apple Computer/iTunes',roam/'3uTools',local/'3uTools',program/'3uTools',Path(r'C:\3uTools'),Path(r'D:\3uTools'),Path(os.environ.get('ProgramFiles(x86)',r'C:\Program Files (x86)'))/'3uTools',Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'3uTools',DATA/'sessions']
    if extra: roots.append(Path(extra))
    return roots

def discover_logs(extra=None):
    found={}
    for root in candidate_roots(extra):
        if not root.is_dir(): continue
        for folder,dirs,files in os.walk(root,followlinks=False):
            depth=len(Path(folder).relative_to(root).parts)
            dirs[:]=[d for d in dirs if depth<4 and d.lower() not in {'firmware','download','downloads','backup','mobilesync','cache','app','apps','iphone temporary files'}]
            for f in files:
                p=Path(folder)/f
                if p.suffix.lower() not in {'.log','.txt','.md'} and not re.search(r'(?i)iphoneupdater|restore.*log',f): continue
                try:
                    if 0<p.stat().st_size<=100*1024*1024: found[p.resolve()]=p.stat().st_mtime
                except OSError: pass
    return sorted(found,key=found.get,reverse=True)[:100]

def discover_ipsw(product='',build=''):
    dirs=[DATA/'firmware',HOME/'Downloads',HOME/'Desktop',HOME/'AppData/Roaming/Apple Computer/iTunes/iPhone Software Updates',Path(r'C:\3uTools\Firmware'),Path(r'D:\3uTools\Firmware')]
    found=[]
    for root in dirs:
        if root.is_dir():
            found.extend(p for p in root.glob('*.ipsw') if (not product or product.lower() in p.name.lower()) and (not build or build.lower() in p.name.lower()))
    return sorted(set(found),key=lambda p:p.stat().st_mtime,reverse=True)

def apple_url(value):
    """The parsed URL when it is an https Apple CDN address without credentials; a refusal otherwise."""
    from urllib.parse import urlparse
    u=urlparse(value); host=(u.hostname or '').lower()
    require(u.scheme=='https' and (host.endswith('.apple.com') or host.endswith('.cdn-apple.com')) and not u.username and not u.password,t('URL прошивки не относится к HTTPS CDN Apple.'))
    return u

class _AppleRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        apple_url(newurl);return super().redirect_request(req,fp,code,msg,headers,newurl)

def apple_opener():
    """An opener that refuses any redirect leaving the Apple CDN."""
    return urllib.request.build_opener(_AppleRedirect())

def download_build(product,build,notify=lambda x:None,signed_only=True):
    """Download one build of one model, checked against the catalogue's size and hash.

    The same body the restore path uses: the Apple CDN host, the expected size and the
    checksum all come from the catalogue row, the bytes are counted as they arrive, and
    the file is renamed into place only after both match. The last check reads the
    BuildManifest inside the download, so the file on disk is the build and the model
    the catalogue promised rather than a name that looks right.
    """
    import tempfile
    row=catalog_row(product,build,signed_only)
    url=row.get('url',''); u=apple_url(url)
    filename=u.path.rsplit('/',1)[-1]; require(re.fullmatch(r'[A-Za-z0-9_,.\-]+\.ipsw',filename,re.I),t('Неожиданное имя IPSW.'))
    size=int(row.get('filesize',0)); require(0<size<40*1024**3,t('Неизвестный или необычный размер IPSW.'))
    expected=str(row.get('sha256sum','')).lower(); algorithm='sha256'
    if not re.fullmatch(r'[a-f0-9]{64}',expected):expected=str(row.get('sha1sum','')).lower(); algorithm='sha1'
    require(re.fullmatch(r'[a-f0-9]{64}' if algorithm=='sha256' else r'[a-f0-9]{40}',expected),t('Каталог не предоставляет контрольную сумму.'))
    dest=DATA/'firmware'; dest.mkdir(parents=True,exist_ok=True); final=dest/filename
    require(not final.exists(),t('Файл уже существует. Выберите его через «…»; перезапись запрещена.'))
    require(shutil.disk_usage(dest).free>=size*3,t('Недостаточно места для скачивания и последующей работы.'))
    opener=apple_opener(); h=hashlib.new(algorithm); total=0; last=0
    fd,tmp=tempfile.mkstemp(prefix='download-',suffix='.partial',dir=dest)
    try:
        with os.fdopen(fd,'wb') as f, opener.open(urllib.request.Request(url,headers={'User-Agent':USER_AGENT}),timeout=60) as res:
            apple_url(res.geturl())
            while True:
                b=res.read(1024*1024)
                if not b:break
                total+=len(b);require(total<=size,t('Сервер прислал больше ожидаемого размера.'));f.write(b);h.update(b)
                if time.monotonic()-last>4:notify(t('IPSW: {done} / {total} ГиБ',done=f'{total/1024**3:.2f}',total=f'{size/1024**3:.2f}'));last=time.monotonic()
        require(total==size and h.hexdigest()==expected,t('Размер или контрольная сумма IPSW не совпадают.'))
        require(not final.exists(),t('Файл появился во время загрузки. Перезапись запрещена.'))
        os.rename(tmp,final)
        try:
            manifest=read_manifest(final)
            require(str(manifest.get('ProductBuildVersion','')).lower()==build.lower()
                    and product in manifest.get('SupportedProductTypes',[]),t('Загружена другая сборка.'))
        except Exception:final.unlink();raise
        return final
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def download_firmware(device,build,notify=lambda x:None):
    """The matching build for a plan: the same download, plus the board's own identity."""
    final=download_build(device.product,build,notify)
    try:require(firmware(final,device).build.lower()==build.lower(),t('Загружена другая сборка.'))
    except Exception:final.unlink();raise
    return final


def decoded_serial(value):
    """A serial the phone sends as base64, printed as the hex the other tools print.

    BasebandSerialNumber arrives encoded: the phone answers "7hb2yQ==" where 3uTools shows
    ee16f6c9 for the same phone and the same field, which is exactly the bytes that string
    decodes to. Only a value that really is base64 of raw bytes is converted, and only where
    the caller knows the key is binary, so an ordinary serial is never mangled into hex.
    """
    text = str(value or '').strip()
    if len(text) < 4 or len(text) % 4:
        return text
    if '=' not in text:
        return text
    try:
        raw = base64.b64decode(text, validate=True)
    except Exception:  # noqa: BLE001 - not base64 is not an error here
        return text
    if not raw or base64.b64encode(raw).decode('ascii') != text:
        return text
    return raw.hex()
