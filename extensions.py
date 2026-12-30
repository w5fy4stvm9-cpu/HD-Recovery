"""Independent optional tools; never change the Cryptex plan or invoke erase."""
import re, json, os, time, hashlib, base64, subprocess, plistlib, zipfile, shutil, tarfile, tempfile, http.client, urllib.request, urllib.error
from pathlib import Path
from datetime import datetime
import core as c
import ibootconsole
import minisign, signing
import parts
import panicheader
import panicsensors
import devicetable, devicenames, panic_terms
from i18n import t, get_language

# Diagnostic hints, not a component-level diagnosis.
RULES={
 '1110':('Хранилище / обновление','Проверьте свободное место и фактический журнал восстановления. Не повторяйте вслепую.'),
 '14':('USB / прошивка / хранилище','Проверьте кабель, порт USB, целостность прошивки и данные о свободном месте.'),
 '9':('USB / прерванное восстановление','Проверьте кабель, прямой порт USB, драйверы и обрывы связи с компьютером.'),
 '4013':('Связь / возможна аппаратная причина','Проверьте USB и последний этап, на котором произошёл сбой; аппаратная диагностика может понадобиться.'),
 '4014':('Связь / возможна аппаратная причина','Проверьте USB и последний этап, на котором произошёл сбой; аппаратная диагностика может понадобиться.'),
 '3194':('Подпись / сеть','Проверьте подпись Apple, сеть и настройки компьютера.'),
 '21':('Проверка прошивки / возможна аппаратная причина','Проверьте прошивку и журнал восстановления; по одному коду аппаратный вывод не делается.'),
 '-100':('Сбой установки','Нехватка места для Cryptex требует явных доказательств и совпадающих чисел.')}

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
        if re.search(pattern,current):hits.append({'code':code,'area':t(area),'hint':t(hint)})
    return {'state':e.kind,'build':e.build,'cryptex_mib':e.proposed if e.kind=='confirmed' else None,'hints':hits,'note':t('Подтверждённые данные Cryptex включают только исходный сценарий восстановления. Остальные совпадения — подсказки, а не автоматический ремонт.')}

PANIC_RULES=[('thermalmonitord','Термоконтроль / связь с датчиками'),('missing sensor','Нет сигнала датчика; нужна карта датчиков для конкретной модели'),('userspace watchdog','Watchdog пользовательских процессов / зависшая служба'),('watchdog','Сработал watchdog'),('baseband','Связь с модемом / прошивка модема'),('SEP','Контекст Secure Enclave; сам по себе не доказывает отказ'),('ANS','Контекст контроллера памяти; не доказывает отказ NAND'),('SMC PANIC','SMC / датчики или питание')]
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
    if not found: return {'recognized':False,'note':t('panicString не найден. Выберите отчёт panic-full .ips или текстовый файл.')}
    hints=[{'marker':marker,'hint':t(hint),'hint_key':hint} for marker,hint in PANIC_RULES if re.search(r'(?i)(?<!\w)'+re.escape(marker)+r'(?!\w)',panic)]
    sensors=re.findall(r'(?i)missing sensor\(s\)\s*:\s*([A-Za-z0-9_, -]{1,100})',panic)
    # The log's own first line, so a page that cannot answer still says what it read
    # instead of showing an empty card.
    headline=' '.join(str(panic).split())[:180]
    # What the capture states about its own silicon, taken from the report rather than asked.
    # A panic-full carries socId beside product, and an SMC panic carries the board name inside
    # the panic string itself: target/d73/target.cpp, and AppleSMCFirmware-....d73.REL.
    soc=''
    found=re.search(r'(?i)"socId"\s*:\s*"?(?:0x)?([0-9a-f]{4,8})"?',text)
    if found:soc='0x'+found.group(1).lower()
    board=''
    found=re.search(r'(?i)\btarget/([a-z0-9]{2,6})/target\.cpp',panic)
    if found:board=found.group(1).lower()
    else:
        found=re.search(r'(?i)\b([a-z]\d{2}[a-z]?)\.REL\b',panic)
        if found:board=found.group(1).lower()
    device=devicetable.by_product(product) if product else None
    board_models=devicetable.by_board(board) if board else []
    return {'recognized':True,'headline':headline,'product':product,'version':version,'hints':hints,'sensor_codes':sensors[:5],
            'soc_id':soc,'board':board,'device':device,'board_models':board_models,
            'sensors':panic_terms.decorate(panicsensors.analyse(panic,product,soc),get_language()),
            'note':t('Это только гипотеза. Сравните повторяющиеся panic-журналы и документацию по конкретной модели. Автоматический аппаратный диагноз не ставится.'),'note_key':'Это только гипотеза. Сравните повторяющиеся panic-журналы и документацию по конкретной модели. Автоматический аппаратный диагноз не ставится.'}

# The header's refusals, in the catalogue's own words. panicheader raises codes and numbers.
HEADER_ERRORS={
 'short_version':'Заголовок паники обрывается до поля версии.',
 'unknown_version':'Версия {version}: такой версии нет в исходниках Apple, по которым собрана программа, поэтому поля не читались.',
 'short_for_version':'Заголовку паники версии {version} нужно минимум {need} байт, а в файле {size}.',
 'log_inside_header':'Смещение журнала {offset} указывает внутрь заголовка ({header} байт).',
 'log_past_end':'Смещение журнала {offset} за концом файла ({size} байт).',
 'part_inside_header':'Смещение части «{part}» ({offset}) указывает внутрь заголовка ({header} байт).',
 'part_past_end':'Часть «{part}» выходит за конец файла: {offset} + {length} > {size}.',
}
PART_LABEL={'log':'лог','stackshot':'стекшот','other':'другой лог','extended':'расширенный лог','initiator':'инициатор'}


def panic_from_bytes(data):
    """Read a panic blob: Apple's header when it carries one, and the text either way.

    The text path is unchanged when there is no header or when the header cannot be
    trusted: the same decode, the same panic_analysis. What the header changes is where
    the text comes from, the log sliced at its own offset instead of the whole file read
    as if it were text, and the facts only the header knows, the parts it points at and
    the boot session UUID.
    """
    header=None; refused=''
    try:
        header=panicheader.read(data)
    except panicheader.HeaderError as error:
        # A header that is present and untrustworthy is reported by name, and the blob is
        # still read as text: refusing to answer would be worse than answering with a caveat.
        fields=dict(error.fields)
        if 'part' in fields: fields['part']=t(PART_LABEL.get(fields['part'],fields['part']))
        refused=t(HEADER_ERRORS.get(error.code,'Заголовок паники не прочитан.'),**fields)
    if header:
        log=header['data'].get('log') or b''
        result=panic_analysis(c.decode_bytes(log) if log else c.decode_bytes(data))
        result['header']=panicheader.summary(header)
    else:
        result=panic_analysis(c.decode_bytes(data))
        if refused: result['header_error']=refused
    return result


def tool(root,name):
    p=Path(root)/'deps/bin'/f'{name}.exe'; c.require(p.is_file(),t('Нет инструмента: {name}. Подготовьте движок.',name=name));return p

def run(root,name,args=(),timeout=30):
    c.require(os.name=='nt',t('Требуются Windows и драйверы Apple USB.'))
    rc,out=c.command([tool(root,name),*args],c.env_for(root),timeout)
    c.require(rc==0,t('{name}: код выхода {rc}. Проверьте кабель, разблокировку и доверие компьютеру.',name=name,rc=rc));return out.strip()

def normal_id(root):
    out=run(root,'idevice_id',['-l']); ids=[x.strip() for x in out.splitlines() if re.fullmatch(r'[0-9a-fA-F-]{20,50}',x.strip())]
    c.require(len(ids)==1,t('Подключите ровно один разблокированный и доверенный iPhone в обычном режиме.'));return ids[0]

def normal_info(root):
    u=normal_id(root); result={'mode':'Normal'}
    for key in ('ProductType','ProductVersion','BuildVersion','HardwareModel'):
        try:result[key]=run(root,'ideviceinfo',['-u',u,'-k',key])[:100]
        except (OSError,ValueError,subprocess.SubprocessError):result[key]=t('Недоступно')
    # The recovery branch answers with the loader's own names, lowercase: product, board, name.
    # A phone in Normal mode answered with the phone's names instead, so a caller that asked
    # device_info for its model got nothing and said the model could not be read, on the very
    # phone the device card was showing. One function, one shape: the model and the board are
    # the same two facts in both modes, under the names the callers already use.
    result['product']=result.get('ProductType') or t('Недоступно')
    result['board']=result.get('HardwareModel') or t('Недоступно')
    for domain,key in [('com.apple.mobile.battery','BatteryCurrentCapacity'),('com.apple.disk_usage','AmountDataAvailable'),('com.apple.disk_usage','TotalDataCapacity')]:
        try:
            value=run(root,'ideviceinfo',['-u',u,'-q',domain,'-k',key]);result[key]=int(value) if value.isdigit() else t('Недоступно')
        except (OSError,ValueError,subprocess.SubprocessError):result[key]=t('Недоступно')
    return result

APP_ATTRIBUTES=('CFBundleIdentifier','CFBundleDisplayName','CFBundleName','CFBundleShortVersionString','StaticDiskUsage','DynamicDiskUsage','ApplicationType')

# What a device accepts from its iBoot prompt in plain recovery, and why only these.
# libirecovery's own helpers in recovery mode send exactly these four strings:
# irecv_setenv -> "setenv <variable> <value>" (src/libirecovery.c:5822), irecv_getenv ->
# "getenv <variable>" (:5598), irecv_saveenv -> "saveenv" (:5808), irecv_reboot ->
# "reboot" (:5872), at commit d767ca5. bootx, devicetree, ramdisk, go and memboot belong
# to a pwned or legacy device: they boot an image that has to pass iBoot's signature
# check, which an unsigned payload cannot, so this console does not offer them.
IBOOT_COMMANDS=('setenv','getenv','saveenv','reboot')
# Recovery only. In DFU the phone runs the DFU image and answers DFU class requests, not
# the iBoot command prompt: libirecovery sends commands with the recovery-mode vendor
# request (src/libirecovery.c:5065) and uses a different transfer for DFU uploads.
IBOOT_MODES=('recovery',)

def iboot_send(root,line):
    """Send one line to iBoot over USB and return what the phone answered.

    The send itself is ibootconsole.run, which spawns iboot_console.exe: the CLI's own
    `irecovery -c` sends and exits without reading the reply, so a panel built on it could
    never show the phone's answer. Everything that stops a send is named before it happens
    (not connected, Normal, DFU, Debug USB), and the reply is returned exactly as it arrived,
    with no trimming and no interpretation.
    """
    text=str(line or '').strip()
    c.require(bool(text),t('Введите команду.'))
    result=ibootconsole.run(root,text)
    return {'sent':result['sent'],'mode':result['mode'],'outcome':result['outcome'],
            'reason':result.get('reason',''),'reply':result.get('reply',''),
            'drain_ms':result['drain_ms'],'breq':result['breq'],'limit':result['limit'],
            'exit':result.get('exit'),'tool':result['tool']}

# The phone's own words, in English, are the only reliable signal: our own refusal text
# is translated, so matching it would only ever work in one language.
class DeviceReadError(ValueError):
    """A read that failed for a reason the card can name, with an untranslated code.

    The message is what the technician reads and is translated; the code is what the
    window switches on, so a state is never decided by matching translated words.
    """
    def __init__(self,message,code='unavailable'):
        super().__init__(message); self.code=code

# Only phrases the phone itself prints decide the state. A bare "Could not connect to
# lockdownd" is not evidence of anything: it is printed for a locked screen, a denied
# pairing and a broken cable alike, so it stays 'unavailable' with its own words.
TRUST_WORDS=re.compile(r'has not trusted|invalidhostid|userdeniedpairing|denied pairing|not paired',re.I)
LOCK_WORDS=re.compile(r'please unlock|unlock your device|passcode|password protected',re.I)
LOCKDOWN_CODE=re.compile(r'lockdownd, error code (-?\d+)')
# Read from libimobiledevice's own lockdown.h at a7c6a13, not guessed: these are the
# constants the tool prints as a number. A locked screen and a refused pairing are two
# different things to tell a technician, so they are two different sentences.
LOCKDOWN_STATES={-17:'locked',-18:'untrusted',-19:'untrusted',-20:'untrusted',-21:'untrusted',-4:'untrusted'}

DETAIL_KEYS=(('name','DeviceName'),('product','ProductType'),('version','ProductVersion'),
             ('build','BuildVersion'),('serial','SerialNumber'))
# The same answer carries these, so they cost nothing extra to show. Every one of them can be
# absent on some hardware or in some state, and an absent key stays empty rather than being
# filled from a neighbour: a Wi-Fi-only phone has no IMEI, and a phone whose baseband is down
# reports nothing for it.
IDENTITY_KEYS=(('ecid','UniqueChipID'),('model_number','ModelNumber'),('region','RegionInfo'),
               ('wifi','WiFiAddress'),('bluetooth','BluetoothAddress'),
               ('imei','InternationalMobileEquipmentIdentity'),('baseband','BasebandVersion'),
               ('activation','ActivationState'),('timezone','TimeZone'),('cpu','CPUArchitecture'),
               ('hardware','HardwareModel'),('password_protected','PasswordProtected'),
               ('chip_id','ChipID'),('board_id','BoardId'),('hardware_platform','HardwarePlatform'),
               # Four the identity read carried all along on the builds that print them, and
               # this program never kept: the die's own identifier beside the chip's, the logic
               # board's serial, the wireless module's board serial, and the bootloader's
               # version. Each is a value the phone printed in the same one answer, so reading
               # them costs no extra call; a build that does not print one leaves the field
               # empty and the row says the source answered without it.
               ('die_id','DieID'),('mlb_serial','MLBSerialNumber'),
               ('wifi_serial','WirelessBoardSerialNumber'),('iboot','FirmwareVersion'),
               # The four the reference dialog shows and this card did not: the partition scheme
               # the volume uses, the radio the phone is registered on, whether the hardware
               # supports telephony at all, and the locale region the phone is set to, which is
               # a different fact from RegionInfo (the region the phone was sold in).
               ('partition','PartitionType'),('wireless_technology','ActiveWirelessTechnology'),
               ('telephony','TelephonyCapability'),('locale','Locale'))

# Keys the global answer sometimes leaves out and the cached copy of the device's own values
# still carries. One call asks for the whole domain; asking per key would be one process each.
CACHE_DOMAIN='com.apple.mobile.lockdown_cache'
CACHE_KEYS=(('partition','PartitionType'),('wireless_technology','ActiveWirelessTechnology'),
            ('telephony','TelephonyCapability'),('locale','Locale'),
            ('protocol','ProtocolVersion'),('sim_tray','SIMTrayStatus'),
            ('imsi','InternationalMobileSubscriberIdentity'),
            # The board's serial is the one identity key a build can leave out of the global
            # answer and still hold in the cache of values it has already answered with.
            ('mlb_serial','MLBSerialNumber'))

# The domain the phone keeps its language and region settings in, asked once when the global
# answer carried no locale. AppleLocale is the name iOS uses for the same value.
LOCALE_DOMAIN='com.apple.international'
LOCALE_KEYS=('Locale','AppleLocale')

# The About screen's cellular rows. Every one of them is optional: a single-SIM phone has no
# second IMEI and a phone with no SIM has no ICCID, so a key the phone does not print stays out
# of the answer entirely and the card shows no row for hardware that is not there.
CELLULAR_KEYS=(('iccid','IntegratedCircuitCardIdentity'),('iccid2','IntegratedCircuitCardIdentity2'),
               ('meid','MobileEquipmentIdentifier'),('imei2','InternationalMobileEquipmentIdentity2'),
               ('mcc','MobileSubscriberCountryCode'),('mnc','MobileSubscriberNetworkCode'),
               ('sim_status','SIMStatus'),('sim1_esim','SIM1IsEmbedded'),('sim2_esim','SIM2IsEmbedded'),
               # The rest of the reference dialog's rows, from the same one answer. A key this
               # phone does not publish stays out of the fields and the details page says why,
               # which is the difference between "not on the phone" and "we did not look".
               ('sim_tray','SIMTrayStatus'),('imsi','InternationalMobileSubscriberIdentity'),
               ('baseband_status','BasebandStatus'),('baseband_serial','BasebandSerialNumber'),
               ('baseband_activation','BasebandActivationVersion'),
               ('protocol','ProtocolVersion'))
OPTIONAL_KEYS=('iccid','iccid2','meid','imei2','network','carrier','carrier_id','carrier_lock',
               'sim_status_code','sim1','sim2')

# CoreTelephony's SIM status constants (CTSIMSupport.h) in words a technician can use. The
# locked ones are the phone refusing this SIM; the rest describe the SIM itself. A constant
# this table does not know is printed as the phone printed it, never guessed at.
SIM_STATES={'kCTSIMSupportSIMStatusReady':'Готова',
            'kCTSIMSupportSIMStatusNotReady':'Не готова',
            'kCTSIMSupportSIMStatusNotInserted':'Нет сим-карты',
            'kCTSIMSupportSIMStatusPINLocked':'Заблокирована PIN-кодом',
            'kCTSIMSupportSIMStatusPUKLocked':'Заблокирована PUK-кодом',
            'kCTSIMSupportSIMStatusBlacklisted':'В чёрном списке',
            'kCTSIMSupportSIMStatusMemoryFailure':'Сбой памяти сим-карты'}
SIM_LOCKED=('kCTSIMSupportSIMStatusOperatorLocked','kCTSIMSupportSIMStatusNetworkLocked',
            'kCTSIMSupportSIMStatusServiceProviderLocked','kCTSIMSupportSIMStatusCorporateLocked',
            'kCTSIMSupportSIMStatusOperatorSubsetLocked')
SIM_LOCKED_WORD='Заблокирована оператором'

# The About rows this program cannot read over USB, each with the reason. A closed row is named
# and explained rather than left out: a technician comparing the phone with the card needs to
# see that the row exists, and a blank would read as a reading that failed.
CLOSED_FIELDS=(('eid','EID не читается по USB: его нет ни в одном домене lockdown, а MobileGestalt закрыт с iOS 17.4.'),
               ('seid','SEID не читается по USB: он принадлежит Secure Element и доступен только Apple Pay.'),
               ('carrier_lock','Блокировка оператора не читается по USB: состояние активации есть только в CommCenter.'))


def carrier_bundles(text):
    """The CarrierBundleInfoArray entries ideviceinfo prints in the global domain.

    ideviceinfo prints an array as `Key[N]:` and each entry as an indented `0:` block of
    `name: value` lines, which the flat key parser above never sees. A real dump on a phone
    with a SIM carries CFBundleIdentifier (com.apple.Docomo_jp), CFBundleVersion (42.0), MCC,
    MNC and the ICCID inside that block, and the block ends at the next top-level key.
    """
    lines=(text or '').splitlines()
    start=next((index for index,line in enumerate(lines)
                if re.match(r'^CarrierBundleInfoArray\[\d+\]:',line)),None)
    if start is None:return []
    entries,current=[],None
    for line in lines[start+1:]:
        if not line.strip() or not line[:1].isspace():break
        stripped=line.strip()
        if re.match(r'^\d+:$',stripped):
            current={}
            entries.append(current)
            continue
        found=re.match(r'^([A-Za-z0-9_]+):[ 	]*(.*)$',stripped)
        if found and current is not None:current[found.group(1)]=found.group(2).strip()
    return [entry for entry in entries if entry.get('CFBundleIdentifier')]


def carrier_label(bundle):
    """com.apple.Bell + 73.0 as the About screen writes it: "Bell 73.0".

    The bundle's own identifier is the only name the phone gives; the short part is what the
    About row shows, and the full identifier stays beside it so nothing is lost in the trim.
    """
    identifier=(bundle or {}).get('CFBundleIdentifier','')
    version=(bundle or {}).get('CFBundleVersion','')
    short=identifier.rsplit('.',1)[-1] if identifier else ''
    return ' '.join(part for part in (short,version) if part)


def sim_state(value):
    """The catalogue sentence for a SIMStatus constant, and the constant when it is a lock.

    The sentence stays untranslated here on purpose: it is a catalogue key, and the page
    translates it as it draws the row, so a language switch re-labels it with everything else.

    Ready is not evidence that the device is unlocked: a reported iPhone SE printed
    kCTSIMSupportSIMStatusReady while its own About screen said SIM locked, because this key
    describes the inserted SIM while that row describes the device's activation policy. Only a
    locked constant is evidence, and only in one direction.
    """
    name=(value or '').strip()
    if not name:return '',''
    if name in SIM_LOCKED:return SIM_LOCKED_WORD,name
    return (SIM_STATES[name] if name in SIM_STATES else name),''



def device_details(root):
    """The phone's own identity, read through ideviceinfo. Read only, nothing written.

    One call, not one per field: the phone prints every key it has in a single answer, and
    the same answer carries the reason when it refuses. A refusal is reported as its own
    state with the phone's own words, because "empty card" tells a technician nothing: a
    locked phone, a phone that has not trusted this computer and a broken engine all looked
    the same before this. A field the phone does not report stays a dash.
    """
    udid=normal_id(root)
    rc,out=c.command([tool(root,'ideviceinfo'),'-u',udid],c.env_for(root),30)
    text=(out or '').strip()
    if rc!=0:
        found=LOCKDOWN_CODE.search(text)
        by_code=LOCKDOWN_STATES.get(int(found.group(1))) if found else None
        if by_code=='locked':
            raise DeviceReadError(t('Телефон заблокирован: разблокируйте экран и повторите. Пока экран заблокирован, телефон не отдаёт свои данные.'),'locked')
        if by_code=='untrusted':
            raise DeviceReadError(t('Телефон не доверяет этому компьютеру. Разблокируйте его и нажмите «Доверять» в запросе на экране.'),'untrusted')
        if LOCK_WORDS.search(text):
            raise DeviceReadError(t('Телефон заблокирован: разблокируйте экран и повторите. Пока экран заблокирован, телефон не отдаёт свои данные.'),'locked')
        if TRUST_WORDS.search(text):
            raise DeviceReadError(t('Телефон не доверяет этому компьютеру. Разблокируйте его и нажмите «Доверять» в запросе на экране.'),'untrusted')
        # The numeric code goes into the sentence: it is the one part of a lockdownd failure
        # that is the same in every language, and it is what a report needs.
        code=LOCKDOWN_CODE.search(text)
        raise DeviceReadError(t('ideviceinfo не прочитал телефон: код выхода {rc}{lockdown}. {out}',
                                rc=rc,lockdown=(' · lockdownd '+code.group(1)) if code else '',out=text[:200]),'unavailable')
    lines=dict(re.findall(r'(?m)^([A-Za-z0-9_]+):[ \t]*(.*)$',text))
    result={'udid':udid,'fields':{},'untrusted':False}
    # The UDID is the handle every tool asks for and the record is keyed by serial, so it is
    # kept as a field too: a phone whose NAND or serial was rewritten keeps this number while
    # its serial changes, and that difference is the one that tells a technician the board did
    # not move.
    result['fields']['udid']=udid
    for field,key in DETAIL_KEYS: result['fields'][field]=lines.get(key,'')[:120]
    for field,key in IDENTITY_KEYS: result['fields'][field]=lines.get(key,'')[:120]
    for field,key in CELLULAR_KEYS:
        value=lines.get(key,'')[:120]
        if value:result['fields'][field]=value
    # A key the global answer left out is asked for once, in the domain that keeps a cached copy
    # of the phone's own values: one call for all of them, not one process per row. The answer is
    # the phone's, so a row filled from here says nothing the phone did not say.
    if any(not result['fields'].get(field) for field,_key in CACHE_KEYS):
        try:
            rc,out=c.command([tool(root,'ideviceinfo'),'-u',udid,'-q',CACHE_DOMAIN],c.env_for(root),20)
        except (OSError,subprocess.SubprocessError):
            rc,out=1,''
        if rc==0 and out:
            cached=dict(re.findall(r'(?m)^([A-Za-z0-9_]+):[ \t]*(.*)$',out))
            for field,key in CACHE_KEYS:
                value=(cached.get(key) or '').strip()
                if value and not result['fields'].get(field):result['fields'][field]=value[:120]
    # ECID. The global answer carries it as UniqueChipID on the builds this was tested against,
    # but that key is not promised to be there: when it is missing the row said "not available
    # in this mode" about an identifier the phone does have. One more question, to the domain
    # that owns the key, settles it without reading anything else. Only a run of digits is
    # taken: an error sentence from ideviceinfo is not a chip ID, and the row stays empty and
    # says so when neither domain answers.
    if not result['fields'].get('ecid'):
        rc,out=c.command([tool(root,'ideviceinfo'),'-u',udid,'-q','com.apple.mobile.device','-k','UniqueChipID'],c.env_for(root),20)
        value=(out or '').strip() if rc==0 else ''
        if re.fullmatch(r'\d{1,25}',value):result['fields']['ecid']=value[:120]
    # The version can arrive without its separator, and the row prints whatever the phone
    # answered either way. When the global answer carries no dot, the domains that own the key
    # are asked directly: a dotted answer there is still the phone's own answer, not a value
    # this program rebuilt, and the row says which source it came from.
    if result['fields'].get('version') and '.' not in result['fields']['version']:
        for domain in ('com.apple.mobile.build','com.apple.mobile.lockdown_cache'):
            try:
                rc,out=c.command([tool(root,'ideviceinfo'),'-u',udid,'-q',domain,'-k','ProductVersion'],c.env_for(root),20)
            except (OSError,subprocess.SubprocessError):
                continue
            value=(out or '').strip() if rc==0 else ''
            if re.fullmatch(r'[0-9]{1,3}(\.[0-9]{1,3}){1,3}',value):
                result['fields']['version']=value[:120]
                result['fields']['version_source']=domain
                break
    # The locale region is what the phone is set to, and it is not RegionInfo: that key is the
    # region the phone was sold in (VC/A on a Canadian model set to en_EG). The language and
    # region settings live in their own domain, so a global answer without the key is asked
    # there once before the row gives up. Only a value shaped like a locale is taken.
    if not result['fields'].get('locale'):
        for key in LOCALE_KEYS:
            try:
                rc,out=c.command([tool(root,'ideviceinfo'),'-u',udid,'-q',LOCALE_DOMAIN,'-k',key],c.env_for(root),20)
            except (OSError,subprocess.SubprocessError):
                continue
            value=(out or '').strip() if rc==0 else ''
            if re.fullmatch(r'[a-z]{2,3}_[A-Za-z0-9]{2,4}',value):
                result['fields']['locale']=value[:120]
                break

    # Which slot is the eSIM. IMEI 2 and ICCID 2 belong to the second slot, and on every iPhone
    # that has an eSIM that slot is the eSIM, so the card says which identifier is whose rather
    # than printing two bare numbers. The phone states it in these two keys; when it does not,
    # the rows keep their slot and claim nothing about the kind.
    for slot in ('1','2'):
        flag=result['fields'].pop('sim%s_esim'%slot,'').strip().lower()
        if flag in ('true','false'):result['fields']['sim'+slot]='esim' if flag=='true' else 'physical'
    # The SIM's own network, not the one it is registered on while roaming: these two come
    # from the IMSI, so the row says MCC-MNC rather than naming an operator it did not read.
    mcc=result['fields'].pop('mcc','');mnc=result['fields'].pop('mnc','')
    if mcc and mnc:result['fields']['network']=mcc+'-'+mnc
    bundles=carrier_bundles(text)
    if bundles:
        first=bundles[0]
        result['fields']['carrier_id']=first.get('CFBundleIdentifier','')[:120]
        label=carrier_label(first)
        if label:result['fields']['carrier']=label[:120]
        # The bundle block carries the SIM's own identifiers too, and a real dump shows them in
        # both places (libideviceactivation issue 37). A global answer without them still fills
        # the rows from the phone's own block, and only a run of digits is taken.
        for field,key,shape in (('imsi','InternationalMobileSubscriberIdentity',r'\d{6,15}'),
                                ('iccid','IntegratedCircuitCardIdentity',r'\d{10,22}')):
            if result['fields'].get(field):continue
            value=(first.get(key) or '').strip()
            if re.fullmatch(shape,value):result['fields'][field]=value[:120]
    # The About screen's carrier lock is the device's activation policy, which no lockdown key
    # carries. A SIM the phone refuses is the one direction it can be settled from here, so
    # that fills the row and the rest of the time the row states why it is closed.
    sentence,locked=sim_state(result['fields'].get('sim_status',''))
    if sentence:result['fields']['sim_status']=sentence
    if locked:
        result['fields']['sim_status_code']=locked[:120]
        result['fields']['carrier_lock']='Заблокирован: телефон не принимает эту сим-карту'
    result['closed']=dict(CLOSED_FIELDS)
    # The baseband serial arrives base64 of the raw bytes; the page prints the hex the other
    # tools print for the same phone, and the encoded string stays in the raw answer.
    if result['fields'].get('baseband_serial'):
        result['fields']['baseband_serial']=c.decoded_serial(result['fields']['baseband_serial'])
    # The two addresses print in upper case on the phone's own About screen, and one field
    # may not appear in two casings depending on where it was read.
    for field in ('wifi','bluetooth'):
        if result['fields'].get(field):result['fields'][field]=c.mac(result['fields'][field])
    # The reference dialog's "hardware version" is the SoC's own chip id, which every other tool
    # prints as the hex CPID (Apple's BuildManifest for iPhone13,2 gives CPID 0x8101), while
    # ideviceinfo prints the same number in decimal (ChipID: 32800 is 0x8020 on an A12). Both
    # rows keep their own name: the model identifier is HardwareModel, this one is the chip.
    chip_id=str(result['fields'].get('chip_id') or '').strip()
    result['fields']['hardware_version']=''
    if re.fullmatch(r'\d{1,10}',chip_id):result['fields']['hardware_version']='%04X'%int(chip_id)
    # Free space is AmountDataAvailable, not TotalDataAvailable. Total is the phone's own
    # "available" estimate: it counts the space it would have to reclaim by evicting caches
    # and purgeable data, so a phone with 280 MB actually free read 33.4 GB free here, and a
    # full phone looked half empty. The capacity is TotalDataCapacity, not TotalDiskCapacity,
    # so both numbers describe the same volume; TotalDiskCapacity is the whole NAND, and the
    # share of one divided by the other is not a fill ratio. TotalDataAvailable is still read,
    # as its own field, so the reclaimable share is shown instead of hidden inside one number.
    for field,domain,key in (('storage_total','com.apple.disk_usage','TotalDataCapacity'),
                             ('storage_free','com.apple.disk_usage','AmountDataAvailable'),
                             ('storage_reclaimable','com.apple.disk_usage','TotalDataAvailable'),
                             ('battery','com.apple.mobile.battery','BatteryCurrentCapacity')):
        rc,out=c.command([tool(root,'ideviceinfo'),'-u',udid,'-q',domain,'-k',key],c.env_for(root),20)
        result['fields'][field]=out.strip()[:40] if rc==0 else ''
    # ideviceinfo does not report the battery cycle count at all, so the row says so instead
    # of borrowing a number from somewhere else.
    result['fields']['cycles']=''
    return result

def app_usage(value):
    """A usage figure the phone did not report is zero, never a guess."""
    try:return max(0,int(value))
    except (TypeError,ValueError):return 0

def app_rows(data):
    """One row per app from the installation_proxy answer, biggest first.
    No device and no process, so a saved answer can be parsed again in a test."""
    text=data.decode('utf-8','replace') if isinstance(data,(bytes,bytearray)) else str(data)
    starts=[index for index in (text.find('<?xml'),text.find('<plist')) if index>=0]
    c.require(bool(starts),t('Ответ ideviceinstaller не разобран. Подготовьте движок заново и повторите.'))
    try:rows=plistlib.loads(text[min(starts):].encode('utf-8'))
    except (plistlib.InvalidFileException,ValueError):rows=None
    c.require(isinstance(rows,list),t('Ответ ideviceinstaller не разобран. Подготовьте движок заново и повторите.'))
    apps=[]
    for row in rows:
        if not isinstance(row,dict):continue
        bundle=str(row.get('CFBundleIdentifier') or '').strip()
        if not bundle:continue
        static=app_usage(row.get('StaticDiskUsage'));dynamic=app_usage(row.get('DynamicDiskUsage'))
        apps.append({'bundle':bundle[:200],'name':str(row.get('CFBundleDisplayName') or row.get('CFBundleName') or bundle)[:120],
                     'version':str(row.get('CFBundleShortVersionString') or '')[:40],'system':row.get('ApplicationType')=='System',
                     'static':static,'dynamic':dynamic,'total':static+dynamic})
    apps.sort(key=lambda a:(-a['total'],a['name'].lower(),a['bundle']))
    return apps

def app_inventory(root):
    """Read-only: which apps are on the phone and how much space each one uses.
    The list comes from installation_proxy through ideviceinstaller. Nothing is
    installed, upgraded or removed, and nothing is written to the phone."""
    u=normal_id(root)
    args=['list','--all','--xml','-u',u]
    for attribute in APP_ATTRIBUTES:args+=['-a',attribute]
    apps=app_rows(run(root,'ideviceinstaller',args,timeout=180))
    user=[app for app in apps if not app['system']]
    return {'apps':apps,'count':len(apps),'user_count':len(user),'system_count':len(apps)-len(user),
            'total':sum(app['total'] for app in apps),'user_total':sum(app['total'] for app in user),
            'note':t('Список прочитан с телефона. Ничего не установлено, не удалено и не изменено.')}

# The keys irecovery -q prints, in the order tools/irecovery.c prints them
# (print_device_info): CPID, CPRV, BDID, ECID, CPFM, SCEP, IBFL, SRTG, then the serial,
# IMEI and nonces when that libirecovery knows them, then MODE, and PRODUCT / MODEL / NAME
# when the phone matches a device record. Anything absent from the output is absent from
# the card: the read is the answer, never a filled-in template.
RECOVERY_KEYS = ('CPID', 'CPRV', 'BDID', 'ECID', 'CPFM', 'SCEP', 'IBFL', 'SRTG',
                 'SRNM', 'IMEI', 'MODE', 'PRODUCT', 'MODEL', 'NAME')


def recovery_fields(output):
    """The key: value lines irecovery -q prints, uppercase keys only."""
    # The line end is not anchored. irecovery on Windows prints \r\n, and a `$` that has
    # to sit in front of the \n cannot match in front of the \r: a phone in Recovery
    # answered with every field blank while the same binary, read by the parser that does
    # not anchor, named the phone. A field the phone did not print is still absent.
    return {key: value.strip() for key, value in
            re.findall(r'(?m)^([A-Z]+):[ \t]*([^\r\n]*)', output or '')}


def recovery_details(root):
    """What the phone says about itself in Recovery or DFU, read with irecovery -q.

    Read only, no jailbreak, nothing written to the phone. The chip name is looked up from
    CPID in chip_names.json and says where that name came from; the board class is MODEL as
    the phone prints it. A field the phone does not print stays out of the answer rather
    than being filled from the model, and a failed read says so instead of returning blanks.
    """
    argv = [str(tool(root, 'irecovery')), '-q']
    try:
        rc, out = c.command(argv, c.env_for(root), 30)
    except ValueError as error:  # c.require: the engine folder has no irecovery
        return {'state': 'failed', 'message': str(error)[:300], 'fields': {}}
    except (OSError, subprocess.SubprocessError) as error:
        return {'state': 'failed', 'message': str(error)[:300], 'fields': {}}
    fields = recovery_fields(out)
    if not fields:
        detail = (out or '').strip()[:300]
        message = t('irecovery не прочитал телефон: код выхода {rc}. {detail}', rc=rc, detail=detail) if rc else t('irecovery ничего не ответил: телефон не в Recovery и не в DFU.')
        return {'state': 'failed', 'message': message, 'fields': {}}
    product = fields.get('PRODUCT', '')
    row = devicetable.by_product(product) if product else {}
    chip = devicetable.chip_name(fields.get('CPID', ''))
    # The phone's own NAME wins: it is what the phone calls itself. The name table is the
    # fallback, and it keeps the source's regional qualifier ("iPhone 8 (Global)"), so the
    # card marks which of the two it used rather than passing one off as the other.
    name = fields.get('NAME', '')
    source = 'phone' if name else 'table'
    return {'state': 'ok', 'message': '', 'fields': fields, 'argv': argv,
            'product': product, 'name': name or devicenames.marketing_name(product),
            'name_source': source,
            'board_class': fields.get('MODEL', ''), 'chip': chip or {},
            'boards': row.get('board_all') or []}


def device_info(root):
    try:
        out=run(root,'irecovery',['-q']); fields=dict(re.findall(r'(?m)^([A-Z]+):\s*([^\r\n]+)',out)); mode=fields.get('MODE','')
        if mode:
            cpfm=c.cpfm_value(fields.get('CPFM',''))
            return {'mode':mode,'product':fields.get('PRODUCT',t('Недоступно')),'board':fields.get('MODEL',t('Недоступно')),'name':fields.get('NAME',t('Недоступно')),
                    'cpfm':fields.get('CPFM','').strip(),'fuse':c.tss.fuse_kind(cpfm),'srtg':c.srtg_value(fields.get('SRTG',''))}
    except (ValueError,OSError,subprocess.SubprocessError):pass
    return normal_info(root)

def usb_pid():
    """The USB product id Windows reports for the attached Apple device, or ''.

    Read from the same PnP tree `usb_check` walks, because in Recovery and in DFU the phone
    is present as a USB device whose id names the mode. It is read and never derived from
    the chip or the mode: a table of mode-to-PID would answer for a phone that is not on the
    cable. '' means nothing was read, and the card says unknown rather than a number.
    """
    cmd=("Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -match 'VID_05AC' } | "
         "ForEach-Object { if ($_.InstanceId -match 'PID_([0-9A-Fa-f]{4})') { $matches[1].ToUpper() } } | "
         "Select-Object -First 1")
    try:
        rc,out=c.command(['powershell.exe','-NoProfile','-NonInteractive','-Command',cmd],timeout=20)
    except (OSError,ValueError):
        return ''
    found=(out or '').strip().splitlines()
    return found[0].strip() if rc==0 and found and re.fullmatch(r'[0-9A-Fa-f]{4}',found[0].strip()) else ''


def usb_check():
    c.require(os.name=='nt',t('Только Windows.'))
    # Only public model IDs/status; do not export serial/ECID from instance paths.
    cmd="Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -match 'VID_05AC' -and $_.InstanceId -notmatch 'PID_024F' } | Select-Object Status,Class,FriendlyName | ConvertTo-Json -Compress"
    rc,out=c.command(['powershell.exe','-NoProfile','-NonInteractive','-Command',cmd],timeout=30);c.require(rc==0,t('Не удалось проверить USB.'))
    return json.loads(out) if out.strip() else []

def enter_recovery(root):
    """Ask a phone that is running to restart into Recovery Mode.

    The request goes over usbmux to a running, unlocked, paired phone, so this reaches
    Normal mode only: a phone already in DFU cannot be reached this way, and nothing here
    pretends it can. Each way it can fail is named, because "failed" tells a technician
    nothing to do next.
    """
    out=run(root,'idevice_id',['-l'])
    ids=[x.strip() for x in out.splitlines() if re.fullmatch(r'[0-9a-fA-F-]{20,50}',x.strip())]
    c.require(ids,t('Телефон не найден: ideviceenterrecovery не нашёл подключённого телефона. Проверьте кабель и порт USB.'))
    c.require(len(ids)==1,t('Подключено больше одного телефона ({n}). Оставьте один и повторите.',n=len(ids)))
    u=ids[0]
    # Read one field first: a phone that answers here is unlocked and paired, and one that
    # does not is neither, so the refusal names the thing to fix on the phone.
    rc,_=c.command([tool(root,'ideviceinfo'),'-u',u,'-k','ProductType'],c.env_for(root),30)
    c.require(rc==0,t('Телефон не отвечает как доверенный: разблокируйте экран и нажмите «Доверить» в запросе на телефоне, затем повторите.'))
    rc,out=c.command([tool(root,'ideviceenterrecovery'),u],c.env_for(root),60)
    c.require(rc==0,t('ideviceenterrecovery: код выхода {rc}. {out}',rc=rc,out=(out or '').strip()[:300]))
    return (out or '').strip() or t('Вход в Recovery запрошен. Телефон перезагрузится в Recovery Mode.')

def change_mode(root,action):
    if action=='exit_recovery':
        d=c.get_device(root); return run(root,'irecovery',['-i',hex(d.ecid),'-n']) or t('Выход из Recovery запрошен. Проверьте экран телефона.')
    if action=='enter_recovery': return enter_recovery(root)
    u=normal_id(root);run(root,'ideviceinfo',['-u',u,'-k','ProductType'])
    if action=='restart':return run(root,'idevicediagnostics',['-u',u,'restart']) or t('Перезагрузка запрошена.')
    raise ValueError(t('Неизвестная операция.'))

def part_serials(root):
    """One read of the part serials the phone reports, and which phone it was.

    The read is a diagnostics_relay query for the MobileGestalt keys the research
    established. A phone that refuses (iOS 17.4 and newer answers
    MobileGestaltDeprecated) is a state of the phone, not an empty table.
    """
    u=normal_id(root)
    rc,out=c.command([tool(root,'idevicediagnostics'),'-u',u,'mobilegestalt',*parts.KEYS],c.env_for(root),60)
    return u,parts.classify(out,rc)

def lockdown_value(root,domain,key):
    """One value from one lockdown domain, or '' when the phone does not answer it.

    The same shape as the ECID's second question: a key that the global answer does not carry
    is asked for in the domain that owns it, and only a plausible answer is taken.
    """
    try:
        u=normal_id(root)
    except ValueError:
        return ''
    try:
        rc,out=c.command([tool(root,'ideviceinfo'),'-u',u,'-q',domain,'-k',key],c.env_for(root),20)
    except (OSError,subprocess.SubprocessError):
        return ''
    return (out or '').strip() if rc==0 else ''


def panic_reports(dest):
    """The panic reports a copy left behind, newest first. Read only, no device."""
    # A panic report is named panic-full-... or panic-base-... . A file that merely
    # mentions the word is not one, and reading it would answer with an empty card.
    found=[p for p in Path(dest).rglob('*') if p.is_file() and p.name.lower().startswith('panic')]
    found.sort(key=lambda p:(p.stat().st_mtime,p.name),reverse=True)
    return found


def copy_panics(root,dest=None):
    try:
        u=normal_id(root)
    except ValueError:
        # A phone in a bootloader mode is a different answer from a phone that is not there,
        # and the card has to say which one it found rather than "connect a trusted iPhone".
        mode=c.attached_mode(root)
        if mode=='booted':raise
        raise c.mode_error(mode,'normal')
    # The card presses one button and gets a folder, so the destination is ours when
    # the caller does not name one: a fresh folder under the app's own data, never
    # somebody else's directory and never overwriting an earlier pull.
    dest=Path(dest) if dest else c.DATA/'panics'/time.strftime('%Y%m%d-%H%M%S')
    dest.mkdir(parents=True,exist_ok=False)
    # -k keeps the phone's own copies. Without it idevicecrashreport moves the reports
    # off the device, which would make this a write to somebody's phone.
    # -f panic copies only the panic set this card reads: the same reports, far less
    # off the phone, and much less chance of the timeout on a full Crash Reporter
    # directory. No -e (it only affects the legacy plist reports) and never
    # --remove-all, which would delete the phone's own reports.
    run(root,'idevicecrashreport',['-u',u,'-k','-f','panic',str(dest)],timeout=180)
    files=panic_reports(dest)
    return {'folder':str(dest),'panic_files':len(files),'files':[p.name for p in files]}

# A sysdiagnose holds the same reports the phone keeps, under one folder. The app
# promises one order and keeps it here: the Bug Type folder first, then any member
# whose own name says panic, newest first inside each group.
SD_PANIC_FOLDER='logs/apple/bug type/'

def _sd_members(path):
    """(member name, modification time) for every file inside a tar or zip archive."""
    p=Path(path)
    rows=[]
    if zipfile.is_zipfile(p):
        with zipfile.ZipFile(p) as z:
            for i in z.infolist():
                if not i.is_dir():rows.append((i.filename,datetime(*i.date_time).timestamp()))
    else:
        with tarfile.open(p,'r:*') as tar:
            for m in tar.getmembers():
                if m.isfile():rows.append((m.name,float(m.mtime)))
    return rows

def pick_panic_member(rows):
    """The one member the app reads, or None. Order: Bug Type folder, then any panic, newest first."""
    panic=[r for r in rows if Path(r[0]).name.lower().startswith('panic')]
    first=[r for r in panic if SD_PANIC_FOLDER in r[0].lower()]
    for group in (first,panic):
        if group:return sorted(group,key=lambda r:(r[1],Path(r[0]).name),reverse=True)[0]
    return None

def _sd_read(path,name):
    """The member's own bytes: a panic report may carry Apple's binary header."""
    p=Path(path)
    if zipfile.is_zipfile(p):
        with zipfile.ZipFile(p) as z:
            info=z.getinfo(name);c.require(info.file_size<8*1024*1024,t('Отчёт в архиве слишком большой.'))
            return z.read(name)
    with tarfile.open(p,'r:*') as tar:
        m=tar.getmember(name);c.require(m.size<8*1024*1024,t('Отчёт в архиве слишком большой.'))
        return tar.extractfile(m).read()

def _sd_root(rows):
    """The single top folder every member sits under, or '' when they do not share one."""
    tops={r[0].split('/',1)[0] for r in rows if '/' in r[0]}
    return tops.pop() if len(tops)==1 else ''

def sysdiagnose_panic(path):
    """The panic report inside a sysdiagnose, and what the archive held besides it. Read only."""
    p=Path(path)
    c.require(p.is_file() and p.stat().st_size<4*1024**3,t('Выберите архив sysdiagnose (.tar.gz или .zip).'))
    try:
        rows=_sd_members(p)
    except (tarfile.TarError,zipfile.BadZipFile,OSError,EOFError):
        raise ValueError(t('Это не читаемый архив sysdiagnose. Нужен .tar.gz или .zip, который сохранил телефон.'))
    chosen=pick_panic_member(rows)
    c.require(chosen is not None,t('В этом архиве нет отчёта panic. Нужен sysdiagnose с аварийной перезагрузкой.'))
    name=chosen[0]; root=_sd_root(rows)
    shown=name[len(root)+1:] if root and name.startswith(root+'/') else name
    others=len([r for r in rows if Path(r[0]).name.lower().startswith('panic')])-1
    folder=str(Path(shown).parent) if '/' in shown else ''
    return {'archive':str(p),'archive_name':p.name,'member':shown,'name':Path(shown).name,
            'folder':'' if folder=='.' else folder,'others':max(others,0),'data':_sd_read(p,name)}

def encrypted_backup(root,dest):
    u=normal_id(root)
    flag=run(root,'ideviceinfo',['-u',u,'-q','com.apple.mobile.backup','-k','WillEncrypt'])
    c.require(flag.strip().lower() in ('true','1'),t('Сначала включите шифрованную локальную копию в Apple Devices/iTunes. Состояние шифрования должно быть подтверждено. Пароль HD Recovery не запрашивает.'))
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=False)
    c.require(normal_id(root)==u,t('Подключённое устройство изменилось.'))
    proc=subprocess.Popen([str(tool(root,'idevicebackup2')),'-u',u,'backup','--full',str(dest)],env=c.env_for(root),creationflags=c.NEW_CONSOLE)
    c.require(proc.wait()==0,t('Копия не завершена. Частичные файлы сохранены.'))
    manifests=list(dest.glob('*/Manifest.plist'));c.require(len(manifests)==1,t('Не удалось проверить шифрование копии.'))
    with manifests[0].open('rb') as f:manifest=plistlib.load(f)
    c.require(manifest.get('IsEncrypted') is True,t('Шифрование копии не подтверждено. Считайте файлы конфиденциальными.'))
    return {'folder':str(dest),'encrypted':True,'note':t('Копия создана. Проверка восстановления всё равно нужна, чтобы убедиться в читаемости.')}

def catalog(product):
    c.require(re.fullmatch(r'iPhone\d+,\d+',product),t('Нужен идентификатор модели iPhone.'))
    obj=c.ipsw_catalog(product,timeout=20)
    return [{'version':str(x.get('version','')),'build':str(x.get('buildid','')),'signed':x.get('signed') is True,'size':x.get('filesize')} for x in obj.get('firmwares',[])][:150]

def firmware_inventory():
    rows=[]
    for p in c.discover_ipsw():
        try:
            with zipfile.ZipFile(p) as z:
                x=z.getinfo('BuildManifest.plist');c.require(x.file_size<32*1024*1024,t('Слишком большой BuildManifest.'));m=plistlib.loads(z.read(x))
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
    c.require(isinstance(repo,str) and repo.casefold()==c.OFFICIAL_REPO.casefold(),t('Официальный репозиторий релизов не настроен.'))
    repo=c.OFFICIAL_REPO
    current=tuple(map(int,c.VERSION.split('.')))
    candidates=[]
    for page in range(1,11):
        url=f'https://api.github.com/repos/{repo}/releases?per_page=100&page={page}'
        req=urllib.request.Request(url,headers={'User-Agent':'HDRecovery/'+c.VERSION,'Accept':'application/vnd.github+json'})
        with urllib.request.urlopen(req,timeout=20) as response:
            raw=response.read(8*1024*1024+1)
        c.require(len(raw)<=8*1024*1024,t('Ответ GitHub о релизах слишком большой.'))
        rows=json.loads(raw)
        c.require(isinstance(rows,list) and len(rows)<=100,t('Неожиданный ответ GitHub о релизах.'))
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
    else:raise ValueError(t('Слишком много страниц релизов. Откройте официальную страницу релиза вручную.'))
    base='https://github.com/'+repo+'/releases'
    if not candidates:return {'latest':None,'current':c.VERSION,'newer':False,'prerelease':None,'status':'no_eligible_release','page':base,'note':t('Опубликованный релиз с установщиком и контрольными суммами не найден.')}
    version,stable,tag=max(candidates)
    return {'latest':tag,'current':c.VERSION,'newer':version>current,'prerelease':not stable,'status':'update_available' if version>current else 'up_to_date','page':base+'/tag/'+tag,'note':t('Обновление только вручную. Перед установкой проверьте подпись издателя и контрольную сумму.')}

def update_check(repo,key_set_path=None):
    """The listing, then the release signature, then the answer the badge may use.

    A release can only advertise itself when its checksums are signed by a key this
    build ships. Anything else is reported as unverified and not as newer, so an
    unsigned or wrongly signed release cannot put a badge on a technician's screen.
    The failure is returned, never raised: a failed update check is not something a
    technician needs to see at launch.
    """
    result=release_check(repo)
    if not result.get('newer'):return result
    try:
        _text,role=verified_release_sums(result['latest'],key_set_path)
    except Exception as exc:  # noqa: BLE001 - the caller shows silence, not a traceback
        result.update({'newer':False,'verified':False,'signed_by':None,
                       'status':'unverified_release','verify_error':str(exc)[:200],
                       'note':t('Последний выпуск не прошёл проверку подписи, поэтому обновление не предлагается.')})
        return result
    result.update({'verified':True,'signed_by':role})
    return result

def _stated_length(response):
    """The body length the server stated, or None when it did not say."""
    try:
        length=response.headers.get('Content-Length')
        return int(length) if length and str(length).isdigit() else None
    except (AttributeError,TypeError,ValueError): return None


def _content_range(value):
    """(first byte, total) from a Content-Range header, (None, None) when it is unreadable."""
    m=re.fullmatch(r'\s*bytes\s+(\d+)-(\d+)/(\d+|\*)\s*',str(value or ''))
    if not m:return None,None
    return int(m.group(1)),(int(m.group(3)) if m.group(3)!='*' else None)


def sha256_file(path):
    """The digest of a file on disk, read in chunks so a large file is never held whole."""
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()


class DownloadError(OSError):
    """A transfer that stopped before its last byte. Whatever arrived stays on disk."""


def fetch_spool(url,limit,phase=None,report=None,opener=None):
    """Stream a URL to a temp file and hash it on the way.

    `report(phase,done,total)` is called as the bytes arrive. A server that states no length
    leaves `total` as None, and the caller shows bytes rather than invent a percentage.
    """
    req=urllib.request.Request(url,headers={'User-Agent':c.USER_AGENT})
    spool=tempfile.TemporaryFile();h=hashlib.sha256();done=0
    try:
        with (opener or urllib.request.urlopen)(req,timeout=180) as response:
            total=_stated_length(response)
            if phase and report:report(phase,0,total)
            while True:
                chunk=response.read(64*1024)
                if not chunk:break
                done+=len(chunk)
                c.require(done<=limit,t('Файл больше, чем выпуск может весить.'))
                spool.write(chunk);h.update(chunk)
                if phase and report:report(phase,done,total)
    except BaseException:
        spool.close();raise
    spool.seek(0)
    return spool,h.hexdigest(),done


def download_to(url,path,limit,report=None,resume=True,opener=None):
    """Stream `url` into `path`, continuing a partial file instead of starting over.

    `path` is the partial file itself. When it already holds bytes the request asks for the
    rest with `Range: bytes=N-`, and a 206 that starts where the file ends is appended to. A
    200 is taken at its word: the whole body is coming, so the partial file is dropped and
    written from zero rather than spliced. A transfer that breaks raises DownloadError and
    leaves the bytes it did receive on disk, so the next attempt has somewhere to continue
    from. Returns {'bytes','resumed_from','sha256'}.
    """
    target=Path(path);target.parent.mkdir(parents=True,exist_ok=True)
    have=target.stat().st_size if (resume and target.is_file()) else 0
    if have>limit:
        target.unlink(missing_ok=True);have=0
    resumed_from=have
    headers={'User-Agent':c.USER_AGENT}
    if have:headers['Range']='bytes=%d-'%have
    request=urllib.request.Request(url,headers=headers)
    try:
        reply=(opener or urllib.request.urlopen)(request,timeout=60)
    except urllib.error.HTTPError as error:
        if error.code==416 and have:
            # Nothing left to ask for: either the file is complete or the partial is wrong.
            # Fetching the whole file again is cheaper than guessing which.
            target.unlink(missing_ok=True)
            return download_to(url,path,limit,report=report,resume=False,opener=opener)
        raise DownloadError(str(error)) from None
    except (OSError,http.client.HTTPException) as error:
        raise DownloadError(str(error)) from None
    total=None
    try:
        with reply:
            status=getattr(reply,'status',None) or 200
            if status==206:
                start,total=_content_range(reply.headers.get('Content-Range'))
                if start is None or start!=have:
                    # Not the bytes that were asked for: start over rather than splice two files.
                    target.unlink(missing_ok=True)
                    return download_to(url,path,limit,report=report,resume=False,opener=opener)
            else:
                have=0;resumed_from=0
                total=_stated_length(reply)
            if report:report('download',have,total,resumed_from=resumed_from)
            with open(target,'ab' if have else 'wb') as out:
                while True:
                    chunk=reply.read(64*1024)
                    if not chunk:break
                    have+=len(chunk)
                    try:c.require(have<=limit,t('Файл больше, чем выпуск может весить.'))
                    except ValueError:
                        out.close();target.unlink(missing_ok=True);raise
                    out.write(chunk)
                    if report:report('download',have,total,resumed_from=resumed_from)
    except (OSError,http.client.HTTPException) as error:
        raise DownloadError(str(error)) from None
    size=target.stat().st_size
    if total is not None and size<total:
        raise DownloadError(t('Файл оборвался: получено {have} из {total} байт.').format(have=size,total=total))
    return {'bytes':size,'resumed_from':resumed_from,'sha256':sha256_file(target)}


ENGINE_ASSET='HDRecovery-engine.zip'

def engine_payload(repo,dest,opener=None,sums_text=None,progress=None):
    """Download the prepared engine, check it against the release checksums, unpack it.

    Nothing is unpacked before the digest matches, and nothing is put in place until the
    unpack succeeded, so a dropped download can never leave a half engine that later
    looks prepared. Returns the number of files written.

    `progress` is called with a dict as the work moves: the phase it is in, the bytes read
    and the total when the server states one. A server that sends no length leaves the
    total as None, and the caller must show bytes rather than invent a percentage.
    """
    c.require(bool(re.fullmatch(r'[\w.-]+/[\w.-]+',repo or '')),t('Не настроен репозиторий выпусков.'))
    base='https://github.com/'+c.OFFICIAL_REPO+'/releases/latest/download/'
    def report(phase,done=0,total=None,**extra):
        if progress:
            progress({'phase':phase,'done':done,'total':total,**extra})
    def fetch_bytes(url,limit,phase=None):
        spool,_,_=fetch_spool(url,limit,phase,report,opener)
        with spool:return spool.read()
    report('sums')
    text=sums_text if isinstance(sums_text,str) else fetch_bytes(base+'SHA256SUMS.txt',64*1024).decode('utf-8','replace')
    want=sums_entry(text,ENGINE_ASSET)
    c.require(bool(want),t('В выпуске нет подготовленного движка.'))
    spool,digest,size=fetch_spool(base+ENGINE_ASSET,512*1024*1024,'download',report,opener)
    try:
        report('verify',size,size)
        c.require(digest==want,t('Контрольная сумма движка не совпала. Ничего не распаковано.'))
        report('unpack',size,size)
        dest=Path(dest); staging=dest.parent/(dest.name+'.unpacking')
        if staging.exists():shutil.rmtree(staging)
        staging.mkdir(parents=True)
        try:
            with zipfile.ZipFile(spool) as z:
                for member in z.infolist():
                    target=(staging/member.filename).resolve()
                    c.require(target.is_relative_to(staging.resolve()),t('Архив движка указывает за пределы папки.'))
                z.extractall(staging)
            c.require((staging/'deps/bin/idevicerestore.exe').is_file(),t('В архиве движка нет idevicerestore.'))
            if dest.exists():shutil.rmtree(dest)
            staging.replace(dest)
        finally:
            if staging.exists():shutil.rmtree(staging,ignore_errors=True)
        return sum(1 for _ in dest.rglob('*') if _.is_file())
    finally:
        spool.close()

def release_sums(tag):
    """The published checksums for one release tag. Small, read-only, no installer download."""
    c.require(isinstance(tag,str) and re.fullmatch(r'v?(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})',tag),t('Неожиданный номер версии.'))
    url='https://github.com/'+c.OFFICIAL_REPO+'/releases/download/'+tag+'/SHA256SUMS.txt'
    req=urllib.request.Request(url,headers={'User-Agent':c.USER_AGENT})
    with urllib.request.urlopen(req,timeout=20) as response:
        raw=response.read(64*1024+1)
    c.require(len(raw)<=64*1024,t('Файл контрольных сумм слишком большой.'))
    return raw.decode('utf-8','replace')

SUMS_SIGNATURE_ASSET='SHA256SUMS.txt.minisig'
PUBLIC_KEY_ASSET='hd-recovery.pub'

def _fetch_small(url,limit):
    req=urllib.request.Request(url,headers={'User-Agent':c.USER_AGENT})
    with urllib.request.urlopen(req,timeout=20) as response:
        raw=response.read(limit+1)
    c.require(len(raw)<=limit,t('Файл контрольных сумм слишком большой.'))
    return raw

def release_sums_signature(tag):
    """The published minisign signature for the checksums of one release tag."""
    c.require(isinstance(tag,str) and re.fullmatch(r'v?(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})',tag),t('Неожиданный номер версии.'))
    url='https://github.com/'+c.OFFICIAL_REPO+'/releases/download/'+tag+'/'+SUMS_SIGNATURE_ASSET
    return _fetch_small(url,8*1024).decode('utf-8','replace')

def verified_sums(text,signature_text,key_set_path=None):
    """Check the release signature over a checksums file.

    Returns (text, role) where role says which embedded or adopted key signed it.
    The checksums are what name the hash of every asset, so nothing that comes
    out of them is trusted until this passes.
    """
    key_set=signing.load_key_set(key_set_path or (c.DATA/'release-keys.json'))
    try:
        signature=minisign.Signature.from_text(signature_text,'signature of SHA256SUMS.txt')
        role,key=signing.verify_manifest(text.encode('utf-8'),signature,key_set)
    except (minisign.MinisignError,signing.SigningError) as exc:
        c.require(False,t('Не удалось получить список контрольных сумм')+': '+str(exc)[:200])
    return text,role

def verified_release_sums(tag,key_set_path=None):
    """The published checksums for one tag, after the release signature checks out."""
    return verified_sums(release_sums(tag),release_sums_signature(tag),key_set_path)

def verified_latest_sums(key_set_path=None):
    """The same check against releases/latest, for the engine the app downloads.

    The repository is the official one, the same constant the release check pins itself to:
    this line used a name that was never defined, so every engine download died with
    "name 'repo' is not defined" before the first byte was asked for. Every test patched this
    function, so the fault never reached a test - and it reached the technician as a Python
    error in the log.
    """
    repo=c.OFFICIAL_REPO
    base='https://github.com/'+repo+'/releases/latest/download/'
    text=_fetch_small(base+'SHA256SUMS.txt',64*1024).decode('utf-8','replace')
    signature_text=_fetch_small(base+SUMS_SIGNATURE_ASSET,8*1024).decode('utf-8','replace')
    return verified_sums(text,signature_text,key_set_path)

def sums_entry(text,name):
    """The published digest for one file name, or None. sha256sum output: <hex> <name>, star form allowed."""
    if not isinstance(text,str) or not isinstance(name,str):return None
    for line in text.splitlines():
        parts=line.strip().split()
        if len(parts)==2 and parts[1].lstrip('*')==name and re.fullmatch(r'[0-9a-fA-F]{64}',parts[0]):return parts[0].lower()
    return None

def standard_plan(root,ipsw,log):
    """Independent Update-only plan. Never substitute standard update for Cryptex evidence."""
    root,ipsw,log=map(lambda p:Path(p).resolve(),(root,ipsw,log))
    c.check_engine(root);d=c.get_device(root);f=c.firmware(ipsw,d)
    lh=c.sha(log);text=c.read_log(log);e=c.analyse(text);diag=restore_diagnostics(text)
    starts=list(re.finditer(r'(?im)^.*?restore library built [^\n]*',text));current=text[starts[-1].start():] if starts else text
    update=bool(re.search(r'(?i)requested restore behavior:\s*Update',current)) and not bool(re.search(r'(?i)requested restore behavior:\s*Erase',current))
    failure=bool(re.search(r'(?im)^.*State is now set to error:.*$',current))
    c.require(c.sha(log)==lh,t('Журнал изменился.'))
    c.require(e.kind=='unknown' and update and failure and e.ecids==(d.ecid,) and e.build.lower()==f.build.lower(),t('Обычное обновление требует подходящего неудачного журнала Update без признаков Cryptex и нехватки места.'))
    c.require(not diag['hints'],t('Распознанная ошибка требует диагностики перед повторным обновлением. Обычное обновление заблокировано.'))
    stat=c.get_fingerprint(ipsw);c.verify_local_ipsw(ipsw,c.sign_info(d.product,f.build));sign=c.tss.require(c.read_manifest(ipsw),d);eh=c.sha(c.engine_bin(root))
    rc,out=c.command([c.engine_bin(root),'--no-action','-i',hex(d.ecid),'--variant',f.variant,ipsw],c.env_for(root),90)
    c.require(rc==0 and 'Found device in Recovery mode' in out and d.product in out,t('Предварительная проверка не прошла.'))
    c.require(c.sha(c.engine_bin(root))==eh and c.get_fingerprint(ipsw)==stat,t('Файлы изменились.'))
    return c.Plan(d,f,0,ipsw,log,root,lh,stat,eh,sign)

def launch_standard(p):
    c.require(os.name=='nt' and p.value==0,t('Обычное обновление доступно только на Windows.'))
    c.DATA.mkdir(parents=True,exist_ok=True);c.revalidate(p)
    c.require(c.analyse(c.read_log(p.log)).kind=='unknown',t('В журнале обнаружен Cryptex или успешное восстановление. Обычное обновление заблокировано.'))
    dest=c.DATA/'sessions'/time.strftime('%Y%m%d-%H%M%S');dest.mkdir(parents=True,exist_ok=False)
    log=dest/'restore.log';env=c.env_for(p.engine) # removes the override; never inject it here
    proc=subprocess.Popen(c.restore_args(p,log),env=env,cwd=dest,creationflags=c.NEW_CONSOLE)
    return proc,log

def verify_firmware(root,path,build=''):
    d=c.get_device(root);f=c.firmware(path,d)
    c.require(not build or f.build==build,t('Выбрана сборка {build}, а файл — сборка {file}. Выберите файл этой сборки или снимите выбор строки.',build=build,file=f.build))
    # The catalogue's word is not the verdict: the row is read without the signing gate, and
    # Apple is asked below. A build IPSW.me calls unsigned can still be signed now, and the
    # card says what Apple answered instead of refusing on the catalogue's behalf.
    c.verify_local_ipsw(path,c.catalog_row(d.product,f.build,signed_only=False))
    # The catalog row says what was true when IPSW.me last looked; Apple says what is true now.
    sign=c.tss.check(c.read_manifest(path),d)
    return {'version':f.version,'build':f.build,'signing':{'signed':sign.signed,'status':sign.status,'message':sign.message,'ticket_bytes':sign.ticket_bytes,'checked_at':sign.checked_at},'status':t('Хеш файла и строка каталога проверены. Подпись у Apple TSS для этого iPhone: {state}',state=t('подписывается' if sign.signed else 'не подписывается'))}

def resumable_download(device,build,notify=lambda _:None):
    """Resume only a known signed catalog asset; never promote partial/unverified data."""
    import hashlib
    row=c.sign_info(device.product,build);url=row.get('url','');size=int(row.get('filesize',0))
    filename=c.apple_url(url).path.rsplit('/',1)[-1];c.require(re.fullmatch(r'[A-Za-z0-9_,.\-]+\.ipsw',filename,re.I) and 0<size<40*1024**3,t('Некорректные метаданные прошивки.'))
    digest=str(row.get('sha256sum','')).lower();algo='sha256'
    if not re.fullmatch(r'[a-f0-9]{64}',digest):digest=str(row.get('sha1sum','')).lower();algo='sha1'
    c.require(re.fullmatch(r'[a-f0-9]{64}' if algo=='sha256' else r'[a-f0-9]{40}',digest),t('В каталоге нет контрольной суммы.'))
    dest=c.DATA/'firmware';dest.mkdir(parents=True,exist_ok=True);final=dest/filename
    c.require(not final.exists(),t('Файл прошивки уже существует. Выберите его на странице «Прошивка».'))
    partial=dest/(filename+'.'+digest+'.partial');offset=partial.stat().st_size if partial.exists() else 0
    c.require(not partial.is_symlink() and 0<=offset<=size,t('Некорректный частично загруженный файл.'))
    c.require(shutil.disk_usage(dest).free>=size*3-offset,t('Недостаточно места на диске.'))
    opener=c.apple_opener()
    if offset<size:
        headers={'User-Agent':'HDRecovery/'+c.VERSION,'Accept-Encoding':'identity'}
        if offset:headers['Range']=f'bytes={offset}-'
        with opener.open(urllib.request.Request(url,headers=headers),timeout=60) as res:
            c.apple_url(res.geturl());status=res.getcode()
            if offset and status==206:
                c.require(res.headers.get('Content-Range')==f'bytes {offset}-{size-1}/{size}',t('Неожиданный Content-Range. Частичный файл сохранён.'))
            elif status==200:offset=0
            else:raise ValueError(t('Неожиданный ответ сервера. Частичный файл сохранён.'))
            total=offset;last=0
            with partial.open('ab' if offset else 'wb') as f:
                while True:
                    b=res.read(1024*1024)
                    if not b:break
                    total+=len(b);c.require(total<=size,t('Неожиданный размер ответа.'));f.write(b)
                    if time.monotonic()-last>4:notify(f'IPSW {total/1024**3:.2f} / {size/1024**3:.2f} GiB');last=time.monotonic()
            c.require(total==size,t('Загрузка не завершена. Нажмите «Продолжить» ещё раз.'))
    try:c.verify_local_ipsw(partial,row)
    except ValueError:
        # Never reuse a full but invalid partial; keep for inspection under a different name.
        bad=partial.with_name(partial.name+'.invalid-'+str(time.time_ns()));partial.rename(bad);raise
    c.require(not final.exists(),t('Файл уже существует.'))
    # Windows rename fails if the destination appeared; no replacement.
    partial.rename(final)
    try:c.require(c.firmware(final,device).build.lower()==build.lower(),t('BuildManifest не совпадает.'))
    except Exception:
        final.rename(partial.with_name(partial.name+'.invalid-'+str(time.time_ns())));raise
    return final

def inspect_installer(path):
    c.require(os.name=='nt',t('Только Windows.'));p=Path(path);c.require(p.is_file() and p.suffix.lower()=='.exe',t('Выберите установочный EXE.'))
    # Pass path via environment, not interpolated into PowerShell source.
    env=os.environ.copy();env['HDREC_PACKAGE']=str(p.resolve());cmd="$s=Get-AuthenticodeSignature -LiteralPath $env:HDREC_PACKAGE; [pscustomobject]@{Status=$s.Status.ToString();Signer=$s.SignerCertificate.Subject;Thumbprint=$s.SignerCertificate.Thumbprint} | ConvertTo-Json -Compress"
    rc,out=c.command(['powershell.exe','-NoProfile','-NonInteractive','-Command',cmd],env,60);c.require(rc==0,t('Не удалось проверить подпись установщика.'))
    return {'sha256':c.sha(p),'authenticode':json.loads(out),'note':t('Сравните хеш и отпечаток подписи с независимым доверенным источником издателя. Ничего не устанавливается.')}


# The entries the details page reads, so the file it writes can be traced back from any value
# on the page. The camera node is added by the caller, because which one answers depends on the
# model and the probe is the only thing that knows.
IOREG_ENTRIES = ('AppleSmartBattery', 'AppleSmartBatteryPack', 'IOPMPowerSource',
                 'AppleARMPMUCharger', 'ASPStorage', 'AppleBCMWLANCore', 'AppleSPU',
                 'ApplePearlSEPDriver', 'AppleMultitouchDevice',
                 'AppleEmbeddedTouchEEPROMDriver', 'AppleCLCD2', 'AppleCLCD', 'AppleDCP')


def _scalar(value):
    """One value as the text a person reads, without hiding what it is."""
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, (bytes, bytearray)):
        return '<%d bytes> %s' % (len(value), base64.b64encode(bytes(value)).decode('ascii'))
    if isinstance(value, float):
        return repr(value)
    return str(value)


def _lines(node, depth, out):
    """One property list as `key = value` lines, nested the way the registry nests."""
    pad = '  ' * depth
    if isinstance(node, dict):
        for key, value in node.items():
            if isinstance(value, (dict, list)):
                out.append('%s%s' % (pad, key))
                _lines(value, depth + 1, out)
            else:
                out.append('%s%s = %s' % (pad, key, _scalar(value)))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            if isinstance(value, (dict, list)):
                out.append('%s[%d]' % (pad, index))
                _lines(value, depth + 1, out)
            else:
                out.append('%s[%d] = %s' % (pad, index, _scalar(value)))
    else:
        out.append('%s%s' % (pad, _scalar(node)))


def ioregistry_folder():
    """Where the registry dumps are written."""
    folder = c.DATA / 'logs'
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def ioregistry_file(root, serial='', extra=()):
    """The phone's IORegistry as one readable file, so a value on the page can be traced to a line.

    The page names the entry and key beside every value it reads, and this is the other half of
    that answer: the same entries, as the phone published them, in a text file a technician can
    open and read. Plain `key = value` lines nested the way the registry nests, because he is
    reading it and not parsing it.

    Two parts, in this order: the whole registry as the relay answers it, then each entry by
    name. The named entries are there because the whole-registry request has been empty on some
    iOS versions since iOS 12 (libimobiledevice issue 1255) while a single entry still answers,
    and because the page's values come from those entries: with both in the file, a value can be
    followed from the page to the line it came from even when the big dump is empty.

    Nothing is truncated: a large dump is written whole, and a file that cannot be written
    raises with the reason instead of leaving a half file behind.
    """
    import time
    udid = normal_id(root)
    folder = ioregistry_folder()
    safe = re.sub(r'[^A-Za-z0-9-]', '', str(serial or '')) or 'nophone'
    path = folder / ('ioregistry-%s-%s.txt' % (safe, time.strftime('%Y%m%d-%H%M%S')))
    lines = ["# HD Recovery - the phone's IORegistry as the phone published it",
             '# serial: %s' % (serial or 'not read'),
             '# udid: %s' % udid,
             '# written: %s' % time.strftime('%Y-%m-%d %H:%M:%S %z'),
             '# every entry the details page reads is in here, by name, after the whole registry',
             '']
    sections = 0
    reasons = []

    def ask(node=None):
        """One call's answer and the reason it did not come.

        A call that fails is written in the file as the reason it failed, because the file is
        still worth having: the whole-registry request is the one that has come back empty on
        newer iOS (libimobiledevice issue 1255) while a named entry still answers, and one bad
        call must not cost the rest.
        """
        try:
            if node is None:
                return run(root, 'idevicediagnostics', ['-u', udid, 'ioreg'], 300), ''
            return run(root, 'idevicediagnostics', ['-u', udid, 'ioregentry', node], 120), ''
        except Exception as error:  # noqa: BLE001 - the reason goes in the file, not up the stack
            return None, str(error)[:200]

    whole, reason = ask()
    lines.append('=== ioreg (the whole registry) ===')
    if reason:
        lines.append('(the call did not answer: %s)' % reason)
        reasons.append(reason)
    parsed = _plist_text(whole)
    if parsed:
        _lines(parsed, 0, lines)
        sections += 1
    else:
        lines.append('(the relay answered without a registry: %d characters)' % len(whole or ''))
    seen = []
    for node in list(IOREG_ENTRIES) + [name for name in extra if name and name not in IOREG_ENTRIES]:
        if node in seen:
            continue
        seen.append(node)
        answer, reason = ask(node)
        lines.append('')
        lines.append('=== entry: %s (ioregentry %s) ===' % (node, node))
        if reason:
            lines.append('(the call did not answer: %s)' % reason)
            reasons.append('%s: %s' % (node, reason))
        parsed = _plist_text(answer)
        if parsed:
            _lines(parsed, 0, lines)
            sections += 1
        else:
            lines.append('(no answer: %d characters)' % len(answer or ''))
    c.require(sections > 0, t('IORegistry не прочитан: {reason}',
                              reason=reasons[0] if reasons else t('телефон не ответил ни на один запрос')))
    text = '\n'.join(lines) + '\n'
    partial = path.with_suffix('.part')
    partial.write_text(text, encoding='utf-8', errors='replace')
    os.replace(partial, path)
    return {'path': str(path), 'name': path.name, 'bytes': len(text.encode('utf-8')),
            'entries': sections, 'folder': str(folder)}


def _plist_text(text):
    """The property list in an answer, or None when the answer is not one."""
    try:
        return plistlib.loads((text or '').encode('utf-8'))
    except Exception:  # noqa: BLE001 - an answer that is not a plist is written as its length
        return None
