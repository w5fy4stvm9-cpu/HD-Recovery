"""HD Recovery. Local native WebView2 window and controlled recovery backend."""
import os, sys, threading, time, subprocess, webbrowser, traceback, json, re, codecs
from datetime import datetime, timezone
from pathlib import Path
from dataclasses import asdict
import core as c
import mids
import nand
import nandmatrix
import nandidentity
import nandpackages
import syscfgmap
import unbind
import servicewatch
import selfupdate
import extensions as x
import devicenames, devicetable
import devicerecord
import i18n
import backupdata
import backupdata_types
import forensics
import backupfiles
import crashlogs
import devicefiles
import commands
import errorcodes
import logcheck
import logintel.restorelive as restorelive
from logintel import direction as _direction
from logintel import render as _lrender
import bootlog
import diagnostics
import gauge
import power
import dfutimer
import mdm
import iornodes
import nodefields
import flashfix
import baudprobe
import console
import ibootpanic
import ibootref
import panicread
import serialport
import iboot
import ibootenv
import prerestore
import syslogrelay
import usbhost
import usbtimeline
import ramdisk
import devicestate
import session
import report
import diagnostics_matrix
import applediag
import details
import benchrecord
import egyptreg
import matrix_readings
import arduino_a5
import picom8
import wallpaper
import displayrecord
import camerarecord
import audiorecord
import radiosrecord
import batteryrecord
import sensorsrecord
import storagerecord
import socrecord
import checkparts
import schematic
import models
import picoboard
import panicrank
import panicrecord
import purple

AGREEMENT_VERSION='1.1'
# The languages the app offers come from translations.json, not from this file.
LANGUAGES=tuple(i18n.catalog().codes)
DEFAULT_LANGUAGE='en' if 'en' in LANGUAGES else i18n.catalog().source

def load_language():
    try:
        value=json.loads((c.DATA/'preferences.json').read_text(encoding='utf-8')).get('language')
        return value if value in LANGUAGES else DEFAULT_LANGUAGE
    except (OSError,ValueError,AttributeError):return DEFAULT_LANGUAGE

def speak_early_language():
    """Put the chosen language in place before anything can speak to the technician.

    The already-running box and the missing-runtime box are shown before Studio() is built, and
    the catalogue answers in its source language until something calls set_language(). Without
    this the interface could be Arabic and those two boxes still came out Russian.
    """
    i18n.set_language(load_language())


def load_preferences():
    """The small file of interface choices. Never holds a secret."""
    try: value=json.loads((c.DATA/'preferences.json').read_text(encoding='utf-8'))
    except (OSError,ValueError):return {}
    return value if isinstance(value,dict) else {}

def save_preferences(changes):
    """Merge, so switching the language cannot wipe the update setting."""
    data=load_preferences();data.update(changes)
    c.DATA.mkdir(parents=True,exist_ok=True)
    tmp=c.DATA/'preferences.tmp';tmp.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8');tmp.replace(c.DATA/'preferences.json')
    return data

def ui_html(language=None):
    """The window page with the catalogue injected, so adding a language stays a data change.

    The whole catalogue, because the page switches language in place and that is what keeps a
    technician where he was: the page he is looking at, the filters, the log he is reading. The
    size that used to matter no longer does, because the page is written to a file and opened by
    URL instead of being handed to WebView2 as one string.
    """
    page=(c.BASE/'ui.html').read_text(encoding='utf-8')
    data=json.dumps(i18n.catalog().payload(),ensure_ascii=False).replace('</','<\\/')
    return page.replace('/*__I18N__*/','window.__i18n='+data+';',1)


# The runtime this program draws its window with, and the two registry views the installer
# asks. Both read the same key the same way, so the app and the setup cannot disagree about
# whether the runtime is there.
WEBVIEW2_KEY=r'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'
WEBVIEW2_INSTALLER='MicrosoftEdgeWebView2RuntimeInstallerX64.exe'
MISSING_RUNTIME=('Окно HD Recovery рисует Microsoft Edge WebView2 Runtime, а на этом компьютере его нет. '
                 'Запустите {file} из папки установки: он ставится без интернета. Если файла нет, '
                 'скачайте WebView2 Evergreen Runtime на компьютере с интернетом и перенесите его сюда.')


def _read_webview2(hive):
    """One registry view: the pv value under the runtime's EdgeUpdate client key."""
    import winreg
    root=winreg.HKEY_LOCAL_MACHINE if hive=='HKLM32' else winreg.HKEY_CURRENT_USER
    view=winreg.KEY_WOW64_32KEY if hive=='HKLM32' else 0
    with winreg.OpenKey(root,WEBVIEW2_KEY,0,winreg.KEY_READ|view) as key:
        return str(winreg.QueryValueEx(key,'pv')[0])


def webview2_version(read=None):
    """The installed WebView2 Evergreen runtime version, or '' when there is none.

    WebView2 does not raise when it cannot start: pywebview logs one line and leaves the
    frame empty, so from outside the program is a titled window with nothing in it. That is
    why the check has to happen before the window is created. `read` takes a hive name, so
    the tests answer from a dictionary instead of a registry.
    """
    read=read or _read_webview2
    for hive in ('HKLM32','HKCU'):
        try: value=read(hive)
        except Exception: continue
        value=str(value or '').strip()
        if value and value!='0.0.0.0': return value
    return ''


def _runtime_folder():
    r"""A runtime whose files are there but whose EdgeUpdate key is not.

    The Evergreen runtime lands in Program Files (x86)\Microsoft\EdgeWebView\Application,
    and a fixed-version deployment has no EdgeUpdate client at all. Refusing to open the
    window on a machine that can draw one would be worse than the blank window, so the
    files count as proof too.
    """
    for base in (os.environ.get('ProgramFiles(x86)',''),os.environ.get('ProgramFiles','')):
        if base and (Path(base)/'Microsoft'/'EdgeWebView'/'Application').is_dir(): return True
    return False


def runtime_missing():
    """True when this machine has nothing to draw the window with."""
    return os.name=='nt' and not (webview2_version() or _runtime_folder())


def _refuse_without_runtime():
    """Say what is wrong in a dialog, because a window with no runtime says nothing.

    The same line goes into the log: a screenshot of a dialog is not a report, and the file
    is what a technician can send.
    """
    try:
        c.DATA.mkdir(parents=True,exist_ok=True)
        with (c.DATA/'webview.log').open('a',encoding='utf-8') as log:
            log.write('WebView2 runtime not found: the window cannot be drawn\n')
    except OSError:
        pass
    _say(i18n.t(MISSING_RUNTIME,file=WEBVIEW2_INSTALLER))


def _log_pywebview():
    """Keep the one line pywebview writes when WebView2 refuses to start.

    The build has no console, so a --windowed exe drops that line on the floor and the
    technician is left with an empty window and nothing to send.
    """
    try:
        import logging
        c.DATA.mkdir(parents=True,exist_ok=True)
        path=str(c.DATA/'webview.log')
        logger=logging.getLogger('pywebview')
        if not any(getattr(handler,'baseFilename','')==path for handler in logger.handlers):
            handler=logging.FileHandler(path,encoding='utf-8')
            handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
            logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    except Exception:
        pass


PAGE_NOT_LOADED=('Окно не смогло загрузить свою страницу, поэтому оно пустое. Это ошибка программы, '
                 'а не телефона: закройте HD Recovery и откройте снова. Если окно снова пустое, '
                 'пришлите файл %LOCALAPPDATA%\\HDRecovery\\webview.log.')

_PAGE_NAMES={}


def _say(text):
    """The one dialog this program shows when there is no window to say it in.

    Kept in one place so a test can replace it: a modal dialog on a build machine waits for
    a person who is not there, which is how a test suite hung a runner for half an hour.
    """
    if os.name=='nt':
        import ctypes
        ctypes.windll.user32.MessageBoxW(None,text,'HD Recovery',0x30)


def _log_page(line):
    """One line in the file a technician can send when a window misbehaves."""
    try:
        c.DATA.mkdir(parents=True,exist_ok=True)
        with (c.DATA/'webview.log').open('a',encoding='utf-8') as log:
            log.write(datetime.now().strftime('%Y-%m-%d %H:%M:%S ')+line+'\n')
    except OSError:
        pass


def _page_url(page,language=None):
    """Write the page to disk and return its file URL.

    The page reaches WebView2 as a document, not as one string. A string becomes
    NavigateToString, which refuses anything near 2 MB and leaves the frame empty without a
    word; a file has no such ceiling. Two alternating names per language mean a rewritten
    page is never served out of a cache.
    """
    c.DATA.mkdir(parents=True,exist_ok=True)
    language=language or 'page'
    name='b' if _PAGE_NAMES.get(language)=='a' else 'a'
    _PAGE_NAMES[language]=name
    path=c.DATA/f'ui-{language}-{name}.html'
    path.write_text(page,encoding='utf-8')
    return path.as_uri()


def _watch_first_paint(loaded,seconds=25):
    """Say so on screen when the page never arrives.

    A window that never painted looks exactly like a window with nothing in it, and that is
    the one failure this program must never hand to a technician silently again.
    """
    if loaded.wait(seconds):
        _log_page('window page loaded')
        return
    _log_page('the window page did not load within %d seconds' % seconds)
    _say(i18n.t(PAGE_NOT_LOADED))


def engine_mb():
    """The measured size of the prepared engine asset, read from the release config.

    The confirmation and the Settings paragraph both say how big the download is, and
    neither may invent a number: it comes from the same file the download reads.
    """
    try:
        cfg=json.loads((c.BASE/'release_config.json').read_text(encoding='utf-8'))
        size=float(cfg.get('engine_bytes') or 0)
    except (OSError,ValueError,TypeError): size=0.0
    return round(size/1048576,1) if size>0 else ''


def fw_size(value):
    """A firmware's size in the units the page shows, or a dash when the catalogue did not say.

    The page draws the same row with fmtGB, which counts decimal gigabytes. Two formats for
    one file would put 10.4 GB in the dialog and 11.1 GB on the card behind it.
    """
    try: n=int(value)
    except (TypeError,ValueError): return '—'
    if n<=0: return '—'
    if n>=1e9: return f'{n/1e9:.1f} GB'
    return f'{round(n/1e6)} MB'


def battery_brief(root):
    """The battery counters, read once with the device card. Never raises.

    The card used to say "not available in this mode" for the cycle count and the battery's
    life, which was wrong on every iOS this program runs against: the count is in the phone's
    own entry and is readable over the cable. The read is done here, beside the identity, so
    the card shows it without the technician opening the diagnostics page first; a phone that
    will not answer leaves the fields empty and the row says which numbers it did not get.
    """
    try:
        return power.read(root, mode='booted')
    except Exception as error:  # noqa: BLE001 - no engine, no device: a state, not a crash
        return {'state': 'empty', 'reason': str(error)[:200], 'missing': list(gauge.WANTED)}


class Studio:
    def __init__(self):
        self._language=load_language();i18n.set_language(self._language); self._update_check=bool(load_preferences().get('update_check',True)); self._lock=threading.RLock(); self._window=None; self._plan=None; self._device=None; self._evidence=None
        self._busy=False; self._proc=None; self._lines=[]; self._seq=0; self._logs=[]; self._extra=None
        self._paths={'engine':str(c.default_engine()),'log':'','ipsw':'','sysdiagnose':''}; self._crashlog=None; self._stage='Готово к диагностике'; self._engine_ready=False; self._result=''; self._fw=''; self._progress=None
        # The firmware page's picker: the catalogue rows for one model, the model they were
        # read for, and the line the page shows under its buttons. Kept apart from _tools
        # because it is not a tool's answer, it is the page's own state.
        self._fw_rows=[]; self._fw_rows_at=''; self._fw_model_name=''; self._fw_notice_data=None; self._fw_pick_data=None
        self._watch_services=None
        self._tools={};self._standard_plan=None;self._update_checking=False
        self._console=[];self._accounts=None;self._backup_survey=None;self._backup_export=None
        self._boot=bootlog.Stream();self._stream=console.Console();self._boot_path='';self._boot_offset=0;self._boot_codec=None
        # The device line is a reading, not a memory of a button press. This is the
        # last answer the watcher got, and it is all state() ever reports about it.
        # The forensic snapshot: the last run's answer, or the reason it did not start. Kept
        # apart from _device_details because it is a document with its own folder and hashes,
        # not a card the page repaints from a live read.
        self._forensics=None
        self._watch=None;self._watch_stop=False;self._watch_last_state=0.0
        # The DFU stability timer: what the watcher saw, folded in one sample at a time. It is
        # a reading of the device line, so it lives beside the watch and not in a page.
        self._dfu=dfutimer.new()
        # The charging readout: the last snapshot, the mode and moment it was taken in, and the
        # switch that runs the sampler only while a page showing it is open.
        self._power=None;self._power_watch=False;self._power_thread=None
        # Every mode the phone was seen in, with the moment this program saw it. One entry per
        # change, not one per probe: a list that repeats 'Normal' every two seconds says nothing.
        self._mode_history=[];self._mode_last=None;self._watch_at='';self._watch_paused=False
        self._direction=None;self._direction_key=None;self._engine_progress=None;self._build_offered=False;self._device_details=None;self._recovery_details=None;self._details_for=None;self._ioreg_nodes=[];self._panic_reader=None;self._panic_list=None;self._diagnostics=None;self._iboot_history=[];self._iboot_block=None;self._iboot_env=None;self._iboot_env_doc=None;self._iboot_env_panel=None;self._schematic=None;self._models=None;self._model=None
        # The USB line, timed. The device card says which mode the phone is in now; this keeps
        # the order of the events and the moment each one was seen, which is the one thing a
        # technician cannot do by eye on a phone that drops out of DFU after two seconds.
        self._usb=usbtimeline.Timeline();self._usb_watch=None
        # The update that installs itself: the download runs on its own thread and reports
        # here, the same way the engine payload does, so the page can draw a bar from state.
        self._update_progress=None;self._update_result=None;self._update_running=False;self._update_thread=None
        self._arduino=None;self._arduino_stop=False
        # The phone's wallpaper, once per connection: the picture, and the last reason it had none.
        self._wallpaper={};self._wallpaper_reason=''
        # Purple mode: the folder he chose, what it holds, the board he picked, the last read
        # of the phone, and the run. Kept apart from _arduino because the two rigs are
        # different routes to different modes and must never share a state machine.
        self._purple={'folder':'','scan':None,'selected':'','run':None,'device':None,'ipsw':'','ipsw_info':None,'fallback':True,'exit':None}
        self._purple_stop=False
        self._details_retry_at=0.0
        threading.Thread(target=self._watch_loop,daemon=True).start()
        self._boot_error='';self._boot_watch=True
        self._panic_files=[];self._panic_index=0
        # The UART source. The same stream the file source fills, so one parser serves both.
        self._serial=None;self._serial_thread=None;self._serial_state='off'
        self._serial_port='';self._serial_baud=serialport.BAUD_DEFAULT;self._syslog=None;self._serial_since=None
        self._serial_error='';self._serial_lines=None;self._serial_bytes=0
        self._serial_auto={'state':'idle','best':None,'scores':[]};self._serial_rate_source='manual'
        self._serial_stop_flag=threading.Event()
        self._stage_key=None;self._stage_fields={}
        # The restore log the program writes itself, and what reading it says. The run that
        # is writing it, the one it finished, or the newest one an earlier session left -
        # each is its own state, because a reading nobody computed must never look like a
        # clean result.
        self._run_log={'state':'none'};self._run_live=None
        self._write(None,key='HD Recovery · локальная диагностика. Начните с проверки движка.')
        self._run_log=self._earlier_run_log()
    def _tr(self,text,**fields):
        return i18n.t(text,**fields)
    def _set_stage(self,key,**fields):
        """Keep the stage as its catalogue key, so a language switch re-reads the status bar."""
        with self._lock:
            self._stage_key=key;self._stage_fields=fields;self._stage=self._tr(key,**fields)
    def set_language(self,language):
        if language not in LANGUAGES:return {'ok':False}
        with self._lock:
            self._language=language;i18n.set_language(language)
            if self._stage_key:self._stage=self._tr(self._stage_key,**self._stage_fields)
            # A notice the code wrote as a sentence was translated when it was written; it
            # cannot be re-read in the new language, so it goes instead of sitting there in
            # the old one. A notice stored as a key is re-read and stays.
            for slot in ('_fw_notice_data','_fw_pick_data'):
                entry=getattr(self,slot)
                if entry and not entry.get('key'):setattr(self,slot,None)
            try:save_preferences({'language':language})
            except OSError:return {'ok':False}
        return {'ok':True}
    def _write(self,text,level='info',key=None):
        # A line written before the technician has chosen a language is stored as its catalogue
        # key, so it is read in whatever language is on screen rather than in the one that
        # happened to be loaded when the program started.
        if key is None and text:
            # The same rule as the firmware note: a line that is a catalogue sentence is kept
            # as its key and the values it carried, so the log card reads it in whatever
            # language is on screen instead of the one it was written in.
            found, values = i18n.key_for(str(text))
            if found:
                key, text, extra = found, None, values
            else:
                extra = {}
        else:
            extra = {}
        with self._lock:
            for line in (str(text).splitlines() if text is not None else [None]):
                self._seq+=1; entry={'id':self._seq,'text':line,'level':level}
                if key: entry['key']=key
                if key and extra: entry['fields']=extra
                self._lines.append(entry)
            self._lines=self._lines[-700:]
    def _clear(self):
        self._plan=None; self._standard_plan=None; self._result=''; self._progress=None; self._fw=''
    def state(self,after=0):
        with self._lock:
            self._watch_last_state=time.time()
            e=self._evidence; d=self._device; p=self._plan
            return {'signing':asdict(p.signing) if p and isinstance(getattr(p,'signing',None),c.tss.Signing) else None,'tools':dict(self._tools),'watch':dict(self._watch) if self._watch else None,'standard_ready':bool(self._standard_plan and not self._busy),'language':self._language,'busy':self._busy,'stage':self._stage,'engine_ready':self._engine_ready,'paths':dict(self._paths),'device':{'name':d.name,'product':d.product,'board':d.board} if d else None,'evidence':({**asdict(e),'ecids':[], 'proposed':e.proposed if e.kind=='confirmed' else None} if e else None),'firmware':self._fw,'fw_builds':list(self._fw_rows),'fw_builds_model':self._fw_model_name,'fw_builds_at':self._fw_rows_at,'fw_note':self._fw_payload('main'),'fw_pick_note':self._fw_payload('pick'),'ready':bool(p and not self._busy),'result':self._result,'progress':self._progress,'logs':list(self._logs),'lines':[{'id':x['id'],'level':x['level'],'key':x['key'],'fields':x.get('fields') or {},'text':self._tr(x['key'],**(x.get('fields') or {}))} if x.get('key') else x for x in self._lines if x['id']>int(after)],'seq':self._seq,'console':list(self._console),'accounts':self._accounts,'survey':self._backup_survey,'export':self._backup_export,'crashlog':(dict(self._crashlog) if self._crashlog else None),'run_log':self.run_log(),'direction':self.direction_card(),'run_live':self.run_log_live(),'usb_timeline':self._usb_panel(),'version':c.VERSION,'engine_mb':engine_mb(),'engine_progress':(dict(self._engine_progress) if self._engine_progress else None),'update_progress':(dict(self._update_progress) if self._update_progress else None),'update_result':(dict(self._update_result) if self._update_result else None),'device_details':(dict(self._device_details) if self._device_details else None),'recovery':(dict(self._recovery_details) if self._recovery_details else None),'panic_reader':({k:v for k,v in self._panic_reader.items() if k!='raw'} if self._panic_reader else None),'panic_list':(self._panic_list or None),'diagnostics':(dict(self._diagnostics) if self._diagnostics else None),'arduino':(dict(self._arduino) if self._arduino else None),'purple':self.purple_state(),'mode_history':list(self._mode_history),'watch_at':self._watch_at,'watch_paused':bool(self._watch_paused),'dfu':dfutimer.view(self._dfu,time.time()),'power':(dict(self._power) if self._power else None),'iboot_history':list(self._iboot_history),'iboot_block':(dict(self._iboot_block) if self._iboot_block else None),'iboot_env':(dict(self._iboot_env_panel) if self._iboot_env_panel else None),'update_pending':(self.update_pending() or None),'panic_saved':self.panic_saved(),'build_offered':self._build_offered,'optional_missing':list(c.missing_tools(self._paths['engine'])),'forensics':(dict(self._forensics) if self._forensics else None),'boot':self._boot_payload(),'update_check':self._update_check,'updates_visible':bool(not d and not self._busy)}
    def _job(self,title,fn,key=None):
        with self._lock:
            if self._busy:return {'ok':False,'error':self._tr('Дождитесь завершения операции.')}
            self._busy=True; self._stage_key=title; self._stage_fields={}; self._stage=self._tr(title); self._progress=None
        def run():
            try:
                fn()
                with self._lock:self._stage_key='Операция завершена';self._stage_fields={};self._stage=self._tr('Операция завершена')
            except Exception as e:
                message=str(e)[:300]
                with self._lock:
                    self._plan=None; self._standard_plan=None; self._stage_key='Требуется проверка';self._stage_fields={};self._stage=self._tr('Требуется проверка'); self._result=self._tr('Остановлено')
                    # The refusal belongs where the press happened. The stage line renders on
                    # the Dashboard, and the page that raised it has no console, so a refusal
                    # written only to the log and the stage left the card looking untouched:
                    # the press read as a dead button. It is stored under the same key the
                    # success path uses, so the card that owns the button shows it.
                    if key:
                        said=i18n.said(message)
                        self._tools[key]={'ok':False,'error':said['text'],'error_key':said['key'],'error_fields':said['fields']}
                self._write(message,'warn')
            finally:
                with self._lock:self._busy=False; self._proc=None
        threading.Thread(target=run,daemon=True).start(); return {'ok':True}
    def _dialog(self,kind):
        import webview
        D=getattr(webview,'FileDialog',None)
        folder=kind in ('engine','folder','backupfolder','purplefolder'); save=kind in ('report','panic_text','console_text','syscfg_text')
        mode=(D.FOLDER if folder else D.SAVE if save else D.OPEN) if D else (webview.FOLDER_DIALOG if folder else webview.SAVE_DIALOG if save else webview.OPEN_DIALOG)
        kw={}
        if kind=='ipsw':kw['file_types']=('Apple IPSW (*.ipsw)', 'All files (*.*)')
        if kind=='package':kw['file_types']=('Installer (*.exe)', 'All files (*.*)')
        if kind=='pdf':kw['file_types']=('PDF (*.pdf)', 'All files (*.*)')
        if kind=='panic':kw['file_types']=('Panic (*.ips;*.panic;*.log;*.txt)', 'All files (*.*)')
        if kind=='panic_text':kw.update(save_filename='panic-report.txt',file_types=('Text (*.txt)',))
        if kind=='console_text':kw.update(save_filename='console-capture.txt',file_types=('Text (*.txt)',))
        if kind=='syscfg_text':kw.update(save_filename='syscfg-backup.txt',file_types=('Text (*.txt)',))
        if kind=='sysdiagnose':kw['file_types']=('Sysdiagnose (*.tar.gz;*.tgz;*.tar;*.zip)', 'All files (*.*)')
        if kind=='log':kw['file_types']=('Logs (*.log;*.txt;*.md)', 'All files (*.*)')
        if kind=='logfile':kw['file_types']=('Logs (*.log;*.txt;*.md)', 'All files (*.*)')
        if kind=='schematic':kw['file_types']=('Schematic (*.png;*.jpg;*.jpeg;*.webp;*.bmp;*.json)', 'All files (*.*)')
        if kind=='capture':kw['file_types']=('Console capture (*.log;*.txt;*.uart)', 'All files (*.*)')
        if save:kw.update(save_filename='HD-Recovery-summary.txt',file_types=('Text (*.txt)',))
        r=self._window.create_file_dialog(mode,**kw)
        chosen=(r[0] if isinstance(r,(tuple,list)) else r) if r else None
        if kind=='panic' and chosen:
            # Opening the report is the whole action: the file is read and shown, and a file
            # with fields missing says which ones rather than showing a blank card. It has to
            # happen after the dialog: the branch above used to read a name that was never
            # bound, so choosing a panic report raised NameError instead of showing it.
            try:
                reader=self._panic_read(path=chosen)
            except OSError as error:
                with self._lock:self._panic_reader={'state':'failed','message':str(error)[:300]}
                return {'ok':True}
            reader['state']='ok'
            with self._lock:self._panic_reader=reader
            return {'ok':True}
        return chosen
    def browse(self,kind):
        if kind not in ('engine','log','logfile','ipsw','folder','backupfolder','capture','sysdiagnose','panic'):return {'ok':False}
        if kind=='capture':return self.boot_attach()
        with self._lock:
            if self._busy:return {'ok':False}
        p=self._dialog(kind)
        if not p:return {'ok':False,'error':self._tr('Файл или папка не выбраны: ничего не изменилось.')}
        if kind=='logfile':
            # The log check page's own picker. It reads the file it was given and touches
            # nothing else: not the Fix card's log, not the plan, not a restore.
            try:text=c.read_log(p)
            except (OSError,ValueError) as error:return {'ok':False,'error':str(error)}
            return {'ok':True,'name':Path(p).name,'partial':bool(text) and not text.endswith(('\n','\r')),
                    'walk':logcheck.walk(text,self._language)}
        if kind=='sysdiagnose':
            # Picking the archive is the whole action: the report inside it is read at once,
            # so a technician holding a sysdiagnose with no phone attached gets an answer.
            with self._lock:
                if self._busy:return {'ok':False}
                self._paths['sysdiagnose']=p
            return self.utility('panic_archive')
        with self._lock:
            if self._busy:return {'ok':False}
            self._clear()
            if kind=='backupfolder':self._paths['backup']=p;self._backup_survey=None;self._backup_export=None
            elif kind=='folder':self._extra=p
            else:
                self._paths[kind]=p
                if kind=='engine':self._engine_ready=False; self._device=None
                if kind=='log':self._evidence=None
        if kind=='backupfolder':return {'ok':True}
        if kind=='folder':return self.action('logs')
        if kind=='log':return self.action('analyse')
        return {'ok':True}
    def select_log(self,index):
        with self._lock:
            if self._busy or not isinstance(index,int) or not 0<=index<len(self._logs):return {'ok':False}
            self._clear();self._paths['log']=self._logs[index]['path'];self._evidence=None
        return self.action('analyse')
    def action(self,name):
        jobs={'setup':('Подготовка движка',self._setup),'build_engine':('Сборка движка из исходников',self._build_engine),'detect':('Проверка USB',self._detect),'logs':('Поиск журналов',self._find_logs),'analyse':('Анализ журнала',self._analyse),'find_ipsw':('Поиск IPSW',self._find_ipsw),'download':('Загрузка IPSW',self._download),'check':('Предварительная проверка',self._check),'auto':('Автоматическая диагностика',self._auto)}
        if name=='build_engine':
            # Entered only by the technician's yes. What it installs, what it downloads and
            # how long it takes come before anything starts, and a headless call is refused
            # rather than quietly compiling.
            if self._window is None:return {'ok':False}
            prompt='Собрать движок из исходников? Приложение установит MSYS2 через winget, скачает исходники и соберёт движок. Это около часа и нужен интернет. Отключите телефон на время сборки.'
            if not self._window.create_confirmation_dialog('HD Recovery',self._tr(prompt)):return {'ok':False}
            with self._lock:
                if self._busy:return {'ok':False,'error':self._tr('Дождитесь завершения операции.')}
                self._clear()
            return self._job('Сборка движка из исходников',self._build_engine)
        if name in ('setup','download') and self._window is not None:
            if name=='setup':
                # Two sentences, one per thing: what will happen, and what it costs. The old
                # line glued an internet warning and an iPhone line together and read as
                # though the phone needed the internet.
                # The size is named only when it is known: the same sentence without it is a
                # catalogue string of its own, because a bracket with nothing in it reads as a fault.
                prompt=('Подготовить движок? Приложение скачает готовый движок ({size} МБ) и распакует его в свою папку. Ничего не собирается. Нужен интернет.'
                        if engine_mb() else
                        'Подготовить движок? Приложение скачает готовый движок и распакует его в свою папку. Ничего не собирается. Нужен интернет.')
            else:
                prompt='Загрузить оригинальную IPSW? Размер может превышать 10 ГБ.'
            if not self._window.create_confirmation_dialog('HD Recovery',self._tr(prompt,size=engine_mb())):return {'ok':False}
        with self._lock:
            if self._busy:return {'ok':False,'error':self._tr('Дождитесь завершения операции.')}
            if name not in jobs:return {'ok':False,'error':'Неизвестная операция.'}
            self._clear()
            if name in ('detect','auto','setup'): self._device=None
            if name in ('analyse','auto'):self._evidence=None
            title,fn=jobs[name];return self._job(title,fn)
    def _engine_ok(self,root):
        """(True, version line) for a usable engine, (False, reason) for anything else."""
        try: return True,c.check_engine(root)
        except (ValueError,OSError,subprocess.SubprocessError) as error: return False,str(error)[:200]
    def _setup(self):
        root=Path(self._paths['engine'])
        ok,detail=self._engine_ok(root)
        if not ok:
            # A configured path that no longer holds an engine must not hide the payload the
            # app itself downloaded. The payload is ours and it was checksum-verified, so it
            # is adopted and every spawn after this uses it, with no folder picker involved.
            payload=c.payload_engine()
            if str(payload)!=str(root) and self._engine_ok(payload)[0]:
                root=payload;ok=True;detail=self._engine_ok(payload)[1]
                with self._lock:self._paths['engine']=str(root)
                self._write(self._tr('Движок взят из папки приложения: {path}.',path=str(root)))
        if not ok:
            # The download is tried first, and the source build only when the engine itself
            # is still unusable. An optional tool that this build does not ship is not a
            # reason to compile anything.
            try:
                root,count=self._download_payload('no_engine')
                detail=c.check_engine(root)
                with self._lock:self._paths['engine']=str(root);self._engine_ready=True;self._build_offered=False
                self._write(self._tr('Готовый движок на месте: файлов {n}.',n=count),'ok')
                ok=True
            except Exception as error:
                with self._lock:
                    phase=(self._engine_progress or {}).get('phase','download')
                    self._engine_progress={**(self._engine_progress or {}),'phase':phase,'state':'failed','error':str(error)[:200]}
                    # The build is never entered by itself. A download that could not happen
                    # only makes the offer, and the technician decides.
                    self._build_offered=True
                # Returning here left the job to stamp "Operation complete" over a run that
                # produced no engine at all. The job ends as a failure now, with the reason.
                #
                # A fault in this program is not a download failure, and its text is a Python
                # name, not something a technician can act on: a missing variable reached the
                # log as "name 'repo' is not defined" and read like his connection failing.
                # The kinds this code raises on purpose keep their own words; anything else is
                # named as an internal fault, with the raw text kept in the log for us.
                known=isinstance(error,(ValueError,OSError,subprocess.SubprocessError))
                detail=str(error)[:200] if known else self._tr('внутренняя ошибка программы ({kind})',kind=type(error).__name__)
                if not known:self._write('engine setup: %r' % (error,),'warn')
                c.require(False,self._tr('Готовый движок скачать не удалось: {error}. Сборку из исходников можно запустить отдельно.',error=detail))
        if not ok:
            root=Path(self._paths['engine'])
            ok,detail=self._engine_ok(root)
            c.require(ok,detail or self._tr('Движок не готов. Нажмите «Подготовить движок».'))
        # A folder can answer the version check and still be short a tool this build spawns,
        # because the payload it was unpacked from is older than the code. That is how the
        # service watch came to offer a log with no idevicesyslog.exe behind it: 1.13.0's
        # payload carried no such file, the engine it left behind kept answering --version,
        # and nothing ever replaced it. The payload the app downloaded itself is fetched again
        # here; a folder the technician chose is named, never overwritten.
        gaps=c.engine_missing(root)
        # An optional tool this build can use and the installed payload does not carry is the
        # same defect as a missing required one, and it is the one the updater used to leave
        # behind: the new exe arrived, the old payload stayed, and the wallpaper tool was never
        # there. Optional tools count here now, because a payload without them is older than
        # this build whatever its version line says.
        absent=c.absent_tools(root)
        if absent and str(root)==str(c.payload_engine()):
            if self._engine_refresh_due(absent):
                try:
                    root,count=self._download_payload('missing_tools',absent)
                    ok,detail=self._engine_ok(root)
                    gaps=c.engine_missing(root)
                    self._write(self._tr('Движок обновлён: файлов {n}.',n=count),'ok')
                    self._note_engine_refresh(())
                except Exception as error:
                    self._note_engine_refresh(absent)
                    self._write(self._tr('Движок обновить не удалось: {error}',error=str(error)[:200]),'warn')
        if gaps:
            self._write(self._tr('В движке нет: {tools}. Нажмите «Подготовить движок», чтобы скачать движок заново.',tools=', '.join(gaps)),'warn')
        with self._lock:self._paths['engine']=str(root);self._engine_ready=True
        self._write(detail,'ok')
        for name in c.missing_tools(root):
            self._write(self._tr('Нет инструмента: {name}. Эта сборка его не поставляет, список приложений недоступен.',name=name),'warn')
    ENGINE_REFRESH_HOURS=6
    def _engine_refresh_marker(self):
        try:return json.loads((c.DATA/'engine-refresh.json').read_text(encoding='utf-8'))
        except (OSError,ValueError):return {}
    def _engine_refresh_due(self,missing):
        """False while the same missing tools were attempted within the last few hours.

        A payload that genuinely does not carry a tool would otherwise download itself on every
        launch: eight megabytes each time, on the bench where it hurts most. The attempt is
        remembered with the set it was made for, so a different gap is tried at once.
        """
        marker=self._engine_refresh_marker()
        tried=tuple(marker.get('missing') or ())
        when=marker.get('at') or ''
        if tried!=tuple(sorted(missing)):return True
        try:
            age=time.time()-time.mktime(time.strptime(when,'%Y-%m-%dT%H:%M:%S'))
        except (ValueError,OverflowError):return True
        return age>self.ENGINE_REFRESH_HOURS*3600
    def _note_engine_refresh(self,missing):
        try:
            c.DATA.mkdir(parents=True,exist_ok=True)
            (c.DATA/'engine-refresh.json').write_text(json.dumps(
                {'at':time.strftime('%Y-%m-%dT%H:%M:%S'),'missing':sorted(missing)},ensure_ascii=False),
                encoding='utf-8')
        except OSError:pass
    def engine_self_check(self):
        """The engine the app owns brings itself up to date at start, without a dialog.

        1.23.28 said the payload is fetched again when a tool this build names is absent, and it
        was: inside _setup, which only the "Prepare engine" button reaches. A machine that
        updated by installing the new exe never pressed it, so an optional tool the new build
        can use - the wallpaper reader is the one that reached a technician - stayed missing for
        good, and the changelog promised otherwise. This is the same check, at start: only the
        app's own payload folder, only when a tool is absent or the engine does not answer, and
        not again inside the same six hours. The button stays as the manual way.
        """
        with self._lock:
            root=Path(self._paths['engine'])
        payload=c.payload_engine()
        if str(root)!=str(payload):
            # A folder the technician chose is named, never overwritten: the same rule _setup
            # keeps. Only the payload this program downloaded is its own to replace.
            return {'ok':False,'skipped':True,'reason':'foreign'}
        ok,_detail=self._engine_ok(root)
        absent=c.absent_tools(root) if ok else ()
        if ok and not absent:
            return {'ok':False,'skipped':True,'reason':'ready'}
        marker=absent or tuple(name for name,_required in c.engine_tools())
        if not self._engine_refresh_due(marker):
            return {'ok':False,'skipped':True,'reason':'recent'}
        self._write(self._tr('Движок на этом компьютере старше программы или неполный: скачиваю его заново.'),'info')
        if not ok:
            # A folder with no engine has no other record of the attempt, and a machine without
            # internet must not try eight megabytes on every start.
            self._note_engine_refresh(marker)
        return self._job('Подготовка движка',self._setup)
    def _download_payload(self,reason='no_engine',tools=()):
        """Fetch, verify and unpack the release payload. Returns (folder, file count).

        `reason` travels with the progress so the page can say why a download is running while
        the engine folder is already there: an engine that answers and is short a tool is
        fetched again, and without the reason the card showed "the engine is here" and
        "downloading, 0.0 MB" at the same time, which reads as two contradicting states.

        One implementation for two callers: the first time there is no usable engine, and
        when the engine on this machine is older than the payload this build expects. The
        download is verified against the signed checksums before it replaces anything, so
        running it over a folder that is merely short a tool is safe.
        """
        cfg=json.loads((c.BASE/'release_config.json').read_text(encoding='utf-8'))
        self._write(self._tr('Скачиваем готовый движок.'))
        started=time.time()
        with self._lock:self._engine_progress={'phase':'download','done':0,'total':None,'state':'running',
                                               'reason':reason,'tools':list(tools),'started_at':started}
        def progress(info):
            with self._lock:self._engine_progress={**info,'state':'running','reason':reason,
                                                   'tools':list(tools),'started_at':started}
        # The checksums name the engine's hash, so they are checked against the release
        # signature before the download is measured against them.
        signed_sums,_role=x.verified_latest_sums()
        for attempt in (1,2,3):
            try:
                count=x.engine_payload(cfg.get('github_repository',''),c.payload_engine(),progress=progress,sums_text=signed_sums);break
            except Exception as error:
                if attempt==3:raise
                # GitHub serves a cached 404 at releases/latest for a few minutes after
                # a promotion, so the first run after an update can miss the payload.
                self._write(self._tr('Загрузка не удалась ({error}). Повтор {n} из {total}.',error=str(error)[:160],n=attempt,total=3),'warn')
                time.sleep(3*attempt)
        with self._lock:self._engine_progress={'phase':'done','state':'ok','files':count}
        return c.payload_engine(),count
    def _build_engine(self):
        """The long road, taken only when no usable engine can be had any other way."""
        c.require(os.name=='nt',self._tr('Сборка движка доступна на Windows.'))
        bash=c.MSYS/'usr/bin/bash.exe'; env=os.environ.copy();env.update(MSYSTEM='UCRT64',CHERE_INVOKING='1')
        def stream(args,environment=None):
            argv=list(map(str,args))
            try:
                p=subprocess.Popen(argv,env=environment,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=c.NO_WINDOW)
            except OSError as error:
                # A program that cannot be started is a sentence naming it, never a raw
                # [WinError 2] in the technician's log pane.
                raise RuntimeError(self._tr('Не удалось запустить {name}: {error}',name=Path(argv[0]).name,error=str(error)[:120])) from None
            for line in iter(p.stdout.readline,b''):self._write(line.decode('utf-8',errors='replace'))
            c.require(p.wait()==0,self._tr('Сборка прервана. Проверьте журнал, интернет и обновление MSYS2.'))
        if not bash.is_file():
            stream(['winget','install','--id','MSYS2.MSYS2','--exact','--accept-package-agreements','--accept-source-agreements'])
            c.require(bash.is_file(),self._tr('MSYS2 не найден в C:\\msys64.'))
            try:stream([bash,'--login','-c','pacman -Syu --noconfirm'],env)
            except ValueError:self._write(self._tr('Повторная проверка обновлений MSYS2.'),'warn')
            stream([bash,'--login','-c','pacman -Syu --noconfirm'],env)
        stream([bash,'--login','-c','bash "$(cygpath -u "$1")"','hdrecovery',c.BASE/'build_engine.sh'],env)
        rc,out=c.command([bash,'--login','-c','cygpath -w "$HOME/hd-recovery-engine"'],env)
        c.require(rc==0 and out.strip(),self._tr('Не найден каталог движка.'))
        with self._lock:self._paths['engine']=out.strip().splitlines()[-1]
    def _detect(self):
        root=self._paths['engine'];c.check_engine(root)
        with self._lock:self._engine_ready=True
        d=c.get_device(root)
        with self._lock:self._device=d
        self._write(f'{d.name} · {d.product} · {d.board} · Recovery','ok')
    def _find_logs(self):
        rows=[]
        for p in c.discover_logs(self._extra):
            try:
                e=c.analyse(c.read_log(p))
                if e.kind in ('confirmed','suspected','success'):
                    rows.append({'path':str(p),'name':p.name,'kind':e.kind,'build':e.build,'date':time.strftime('%d.%m %H:%M',time.localtime(p.stat().st_mtime))})
            except (OSError,ValueError):pass
        with self._lock:self._logs=rows
        self._write(self._tr('Найдено подходящих журналов: {count}. Для расчёта нужен полный лог Apple; −100 отдельно недостаточно.',count=len(rows)))
    def _analyse(self):
        c.require(self._paths['log'],self._tr('Выберите журнал последнего неудачного обновления.'))
        e=c.analyse(c.read_log(self._paths['log']))
        with self._lock:self._evidence=e
        self._write(e.reason,'ok' if e.kind=='confirmed' else 'warn')
        if e.kind=='confirmed':self._write(self._tr('Cryptex: {declared} + ({free} − {needed}) + 150 = {proposed} МиБ. Сборка {build}.',declared=e.declared,free=e.free,needed=e.needed,proposed=e.proposed,build=e.build),'ok')
    def _find_ipsw(self):
        if not self._evidence:self._analyse()
        e=self._evidence;d=self._device
        c.require(d and e and e.build,self._tr('Нужны модель iPhone и сборка из журнала.'))
        found=[]
        for p in c.discover_ipsw(d.product,e.build):
            try:
                if c.firmware(p,d).build.lower()==e.build.lower():found.append(p)
            except Exception:pass
        c.require(found,self._tr('Совпадающая IPSW не найдена. Выберите файл или скачайте прошивку.'))
        c.require(len(found)==1,self._tr('Найдено несколько IPSW. Выберите нужный файл вручную: {files}',files=', '.join(map(str,found))))
        with self._lock:self._paths['ipsw']=str(found[0])
        self._write(self._tr('Найдена IPSW: {name}',name=found[0].name),'ok')
    def _download(self):
        try:
            if not self._device:self._detect()
            if not self._evidence:self._analyse()
            e=self._evidence;c.require(e and e.kind=='confirmed' and e.build,self._tr('Нужен журнал с подтверждённой ошибкой и сборкой: эта кнопка берёт сборку из журнала. Чтобы выбрать версию самому, нажмите «Показать сборки» в списке для подключённого iPhone.'))
            c.require(e.ecids==(self._device.ecid,) and e.update,self._tr('Журнал не соответствует подключённому iPhone и режиму Update.'))
            p=c.download_firmware(self._device,e.build,lambda text:self._fw_progress('main',text))
        except (ValueError,OSError,subprocess.SubprocessError) as error:
            # The button is on the firmware page and the log panel is on another one, so a
            # refusal that only went to the log read as a dead button. It is kept on the page
            # he pressed as well, and still raised so the run ends as a refusal, not a success.
            self._fw_say('main',text=str(error)[:300],level='warn'); raise
        with self._lock:self._paths['ipsw']=str(p)
        self._fw_say('main',key='IPSW скачана, размер и контрольная сумма проверены.',level='ok')
        self._write(self._tr('IPSW скачана, размер и контрольная сумма проверены.'),'ok')
    def _say_route(self):
        """One line when the catalogue had to go round the proxy this machine names.

        A proxy that the browser uses and urllib cannot resolve is a fact about the
        machine, not about the build, and the technician is the one who can change it.
        """
        if c.LAST_ROUTE=='direct':
            self._write(self._tr('Каталог прочитан без прокси: системный прокси не разрешил имя хоста.'),'warn')

    def _fw_say(self,slot,key=None,level='warn',text=None,**fields):
        """One line under the button that produced it.

        Two slots, because the firmware page has two download buttons and one line shared
        by both would print the picker's answer under the other button. A key is re-read on
        every render and follows the language he chose; a sentence was translated when it
        was produced and cannot be, which is why set_language drops that kind instead of
        leaving it in the old language.
        """
        if key is None and text:
            # A refusal that is a catalogue sentence was translated when it was produced - in
            # whatever language was on screen then - so keeping the string would keep that
            # language for every render after it. The key is found from the sentence itself, in
            # any language, and stored instead: the note is then read again on every render like
            # every other sentence the page shows. A message that is in no language of the
            # catalogue is a technical string and stays the text it arrived as.
            found, values = i18n.key_for(text)
            if found:
                key, text = found, None
                for name, value in values.items():
                    fields.setdefault(name, value)
        entry={'key':key,'text':text,'level':level,'fields':fields}
        with self._lock:
            if slot=='pick':self._fw_pick_data=entry
            else:self._fw_notice_data=entry
    def _fw_payload(self,slot):
        n=self._fw_pick_data if slot=='pick' else self._fw_notice_data
        if not n:return None
        return {'level':n['level'],'text':(self._tr(n['key'],**n['fields']) if n['key'] else n['text']) or ''}
    def _fw_progress(self,slot,text):
        # A multi-gigabyte download that reports nothing on the page it started from is the
        # same dead button as a refusal nobody sees. The console line stays as well.
        self._fw_say(slot,text=text,level='info');self._write(text)
    def _fw_model(self,root):
        """The model of the phone attached now, in any mode, or a refusal naming what to fix."""
        c.check_engine(root)
        info=x.device_info(root)
        # device_info answers with the loader's names in Recovery and DFU and with the phone's
        # own names in Normal mode. The model is the same fact under both, and asking for only
        # one of the two names is what made this page say the model could not be read while the
        # device card beside it was showing iPhone13,2 from the same phone.
        product=str(info.get('product') or info.get('ProductType') or '')
        if not re.fullmatch(r'iPhone\d+,\d+',product):
            # The refusal carries what the read did produce: a sentence that says only "could
            # not be read" cannot be told apart from a page that asked the wrong question.
            raise ValueError(self._tr('Модель подключённого телефона не определена: прочитано «{read}» в режиме {mode}, а список сборок строится по модели вида iPhone13,2. Подключите телефон и повторите.',
                                      read=product or '—',mode=str(info.get('mode') or '—')))
        return product
    def firmware_builds(self):
        """The builds the connected model can take, from the catalogue the Firmware Center reads.

        Same source as the center page's own list: IPSW.me, per model. A second catalogue
        here would be a second answer to the same question, and the page that offers a
        build the phone cannot take is the one that gets someone hurt.
        """
        with self._lock:
            if self._busy:return {'ok':False,'error':self._tr('Дождитесь завершения операции.')}
            root=self._paths['engine']
        def task():
            try:
                product=self._fw_model(root)
                rows=x.catalog(product)
                self._say_route()
            except (ValueError,OSError,subprocess.SubprocessError) as error:
                self._fw_say('pick',text=str(error)[:300],level='warn');raise
            with self._lock:
                self._fw_rows=rows;self._fw_model_name=product;self._fw_rows_at=datetime.now().isoformat(timespec='seconds')
            if not rows:
                self._fw_say('pick',key='Каталог IPSW.me не вернул ни одной сборки для модели {model}.',level='warn',model=product)
                return
            self._fw_say('pick',key='Сборки для модели {model}: {count}. Выберите версию и скачайте её.',level='ok',model=product,count=len(rows))
        return self._job('Каталог сборок',task)
    def download_build(self,build):
        """Download the build he picked, for the model the list was read for.

        The build has to be one the list carried, and the catalogue is read again inside
        the download, so the size and the checksum that are checked are the catalogue's
        own and not a number the page handed back.
        """
        with self._lock:
            if self._busy:return {'ok':False,'error':self._tr('Дождитесь завершения операции.')}
            product=self._fw_model_name;rows=list(self._fw_rows)
        if not rows or not product:
            return {'ok':False,'error':self._tr('Список сборок не загружен: нажмите «Показать сборки», затем выберите версию.')}
        row=next((r for r in rows if str(r.get('build',''))==str(build or '')),None)
        if row is None:return {'ok':False,'error':self._tr('Выберите сборку из списка для подключённой модели.')}
        # A list read for one model is not a list for whatever is on the bench now. With a
        # phone attached and a different model, the wrong IPSW is one press away, so the
        # refusal comes before the question instead of after the download.
        try:attached=self._fw_model(self._paths['engine'])
        except (ValueError,OSError,subprocess.SubprocessError):attached=''
        if attached and attached!=product:
            return {'ok':False,'error':self._tr('Список сборок прочитан для модели {list}, а подключён {attached}. Нажмите «Показать сборки» и выберите заново.',list=product,attached=attached)}
        if self._window is not None:
            # The same warning the matching-build button gets, with the numbers of this one:
            # he chose it, so the dialog names what he chose instead of the general size.
            prompt='Скачать iOS {version} ({build}) для модели {model}? Файл занимает {size}.'
            if not self._window.create_confirmation_dialog('HD Recovery',self._tr(prompt,version=str(row.get('version','')),build=row['build'],model=product,size=fw_size(row.get('size')))):return {'ok':False}
        def task():
            try:
                path=c.download_build(product,row['build'],lambda text:self._fw_progress('pick',text),signed_only=False)
                self._say_route()
            except ValueError as error:
                self._fw_say('pick',text=str(error)[:300],level='warn');raise
            except (OSError,subprocess.SubprocessError) as error:
                text=self._tr('Скачивание не завершилось: {error}',error=str(error)[:200])
                self._fw_say('pick',text=text,level='warn');raise ValueError(text)
            with self._lock:self._paths['ipsw']=str(path)
            # What the catalogue said about signing when the list was read, said again next
            # to the file he now has: an unsigned build is a file, not an install.
            if row.get('signed'):
                key='Сборка iOS {version} ({build}) скачана: размер и контрольная сумма совпали с каталогом.'
                level='ok'
            else:
                key='Сборка iOS {version} ({build}) скачана: размер и контрольная сумма совпали с каталогом. Apple её не подписывает, поэтому установить её на этот телефон сейчас нельзя.'
                level='warn'
            self._fw_say('pick',key=key,level=level,version=str(row.get('version','')),build=row['build'])
            self._write(self._tr(key,version=str(row.get('version','')),build=row['build']),level)
        return self._job('Загрузка IPSW',task)
    def _check(self):
        c.require(all(self._paths.values()),self._tr('Нужны движок, журнал и IPSW.'))
        self._analyse();self._write(self._tr('Проверяем ECID, BuildManifest, подпись, хеш IPSW и --no-action. Это может занять время.'))
        p=c.make_plan(self._paths['engine'],self._paths['ipsw'],self._paths['log'])
        with self._lock:self._plan=p;self._device=p.device;self._engine_ready=True;self._fw=f'iOS {p.fw.version} · {p.fw.build}';self._progress=100;self._result=self._tr('Проверка пройдена · запись не начиналась')
        if p.signing:self._write(p.signing.describe(),'ok')
        self._write(self._tr('Проверка пройдена. Cryptex {value} МиБ. Готово к запуску.',value=p.value),'ok')
    def _auto(self):
        self._detect();self._find_logs();d=self._device
        candidates=[]
        for r in self._logs:
            try:
                e=c.analyse(c.read_log(r['path']))
                if e.ecids==(d.ecid,) and e.kind in ('confirmed','success','suspected'):candidates.append((r,e))
            except (OSError,ValueError):pass
        # Never choose silently among distinct historical attempts; identical copies are OK.
        if not self._paths['log']:
            roots=[p for p in c.candidate_roots(self._extra) if p.is_dir()] or list(c.candidate_roots(self._extra))[:2]
            c.require(candidates,self._tr('Нет журнала с подтверждённым ECID. Выберите оригинальный лог Apple или положите его в одну из папок: {folders}.',folders=' · '.join(str(p) for p in roots[:3])))
            c.require(len({c.sha(r['path']) for r,e in candidates})==1,self._tr('Найдено несколько попыток этого телефона. Выберите именно последнюю в разделе «Журналы».'))
            r,e=candidates[0];c.require(e.kind=='confirmed' and e.update,self._tr('Журнал не подтверждает подходящую ошибку Update.'))
            with self._lock:self._paths['log']=r['path']
        self._analyse();e=self._evidence;c.require(e.kind=='confirmed' and e.ecids==(d.ecid,) and e.update,self._tr('Нужен подтверждённый журнал Update именно этого телефона.'))
        if not self._paths['ipsw']:self._find_ipsw()
        self._check()
    def agreement(self,language=None):
        # No argument means the source agreement, which is what the file set ships with.
        language=language if language in LANGUAGES else i18n.catalog().source
        # The source language uses agreement.txt; a new language without its own file falls back to English.
        names=(['agreement.txt'] if language==i18n.catalog().source else [f'agreement.{language}.txt'])+['agreement.en.txt','agreement.txt']
        for name in names:
            if (c.BASE/name).is_file():
                return {'version':AGREEMENT_VERSION,'language':language,'text':(c.BASE/name).read_text(encoding='utf-8-sig')}
        raise ValueError(i18n.t('Текст соглашения отсутствует в установке.'))
    def restore(self,consent,version=None):
        with self._lock:
            if consent is not True or version != AGREEMENT_VERSION or self._busy or not self._plan:return {'ok':False,'error':self._tr('Сначала выполните проверку и подтвердите согласие владельца.')}
            p=self._plan
        # Native confirmation, not only JavaScript state.
        if not self._window or not self._window.create_confirmation_dialog(self._tr('Подтверждение запуска'),f'{p.device.name} — iOS {p.fw.version}\nCryptex {p.value} MiB. '+self._tr('Подтвердите принятие соглашения {version} и согласие владельца на эту операцию. Начать обновление?').format(version=AGREEMENT_VERSION)):return {'ok':False}
        with self._lock:
            if self._busy or self._plan is not p:return {'ok':False,'error':self._tr('План изменился. Повторите проверку.')}
            self._write(self._tr('Соглашение {version} принято · {time} · {device} · {build}',version=AGREEMENT_VERSION,time=datetime.now(timezone.utc).isoformat(),device=p.device.name,build=p.fw.build), 'ok')
            self._plan=None
            return self._job('Восстановление · не отключайте iPhone',lambda:self._run_restore(p))
    def _run_restore(self,p,launcher=None):
        self._write(self._tr('Повторная проверка устройства, IPSW и подписи. Затем отдельная интерактивная консоль.'),'warn')
        with self._lock:self._run_log={'state':'starting'}
        try:
            proc,log=(launcher or c.launch_restore)(p)
        except Exception:
            # A restore that never started wrote no log, and that is its own answer: the page
            # must not fall back to the last log on disk and show it as this run's reading.
            with self._lock:self._run_log={'state':'missing','path':'','name':'','when':'','walk':None}
            raise
        # The log is read while the engine writes it, so the page can say where the restore is
        # now instead of where it ended. The reader is read-only: nothing here stops or signals
        # the restore, and the stop, if it ever exists, stays the technician's button.
        live=restorelive.Live(log,board=(getattr(p.device,'board','') or getattr(p.device,'product','')))
        with self._lock:
            self._proc=proc
            self._run_log={'state':'running','path':str(log),'name':Path(log).parent.name,
                           'when':time.strftime('%d.%m %H:%M')}
            self._run_live=live.tick()
        offset=0;tail=''
        while True:
            b=b''
            try:
                if log.is_file():
                    with log.open('rb') as f:f.seek(offset);b=f.read(256*1024);offset=f.tell()
            except OSError:pass
            if b:
                txt=b.decode('utf-8',errors='replace');tail=(tail+txt)[-200000:];self._write(txt)
                for token,stage in [('Sealing System Volume','Запечатывание системного тома'),('Done sending Cryptex1,SystemOS','Cryptex передан'),('Sending Cryptex1,SystemOS','Передача Cryptex')]:
                    if token in txt:
                        with self._lock:self._stage=stage
                        break
            with self._lock:self._run_live=live.tick()
            if proc.poll() is not None:
                try:
                    if b and log.stat().st_size>offset:continue
                except OSError:pass
                break
            time.sleep(.5)
        ok=proc.returncode==0 and 'Status: Restore Finished' in tail
        with self._lock:self._result=self._tr('Restore Finished · проверьте загрузку и данные') if ok else self._tr('Успех не подтверждён · код {code}',code=proc.returncode);self._progress=100 if ok else None;self._device=None
        self._write(self._result,'ok' if ok else 'warn')
        # The log this run wrote is read here, by itself, once the engine has stopped. The
        # technician pastes nothing, and the answer is this run's, not a leftover file's.
        with self._lock:
            self._run_live={**live.tick(),'state':'stopped'}
            self._run_log=self._read_run_log(log)
    def _earlier_run_log(self):
        """The newest log an earlier session left behind, named as one."""
        try:
            logs=sorted((c.DATA/'sessions').glob('*/restore.log'),key=lambda item:item.stat().st_mtime,reverse=True)
        except OSError:
            return {'state':'none'}
        for log in logs[:1]:
            try:when=time.strftime('%d.%m %H:%M',time.localtime(log.stat().st_mtime))
            except OSError:continue
            return {'state':'earlier','path':str(log),'name':log.parent.name,'when':when,'walk':None}
        return {'state':'none'}
    def _read_run_log(self,path):
        """What the log the program wrote says, in whatever state it is actually in.

        Read only. A missing file, an empty file, a file cut mid-write and a file that reads
        are four different answers, and none of them is allowed to read as a clean restore.
        """
        log=Path(path)
        record={'path':str(log),'name':log.parent.name,'when':'','walk':None}
        try:record['when']=time.strftime('%d.%m %H:%M',time.localtime(log.stat().st_mtime))
        except OSError:pass
        try:
            if not log.is_file():return {**record,'state':'missing'}
            size=log.stat().st_size
            if size==0:return {**record,'state':'empty','size':0}
            text=c.read_log(log)
        except (OSError,ValueError) as error:
            return {**record,'state':'unreadable','error':str(error)[:200]}
        # No line break at the end means the writer stopped inside a line: the last line is a
        # fragment, and saying so is not the same as reporting a finished restore.
        partial=bool(text) and not text.endswith(('\n','\r'))
        return {**record,'state':'done','size':size,'partial':partial,'walk':logcheck.walk(text,self._language)}
    def direction_card(self):
        """The crash reports this phone left, counted: the second half of idea 8.

        Read only, and read from the folder the pull already writes. Every report in it counts,
        not only this session's, because a direction is repetition over time; one incident
        counts once by its incident_id; a report belonging to another phone is set aside and
        counted as set aside. Nothing here names a failing part.
        """
        with self._lock:
            device=self._device
        product=getattr(device,'product','') or ''
        if not product:
            return {'claims':[],'reports':0,'folder':'','set_aside':0,'needs_device':True}
        base=c.DATA/'logs'
        folders=sorted([item for item in base.glob('*') if item.is_dir()],key=lambda item:item.name) if base.is_dir() else []
        if not folders:
            return {'claims':[],'reports':0,'folder':'','set_aside':0,'needs_device':False}
        folder=folders[-1]
        key=(str(folder),product,self._language)
        if self._direction_key!=key:
            claims,summary=_direction.claims(folder,product=product)
            self._direction={'claims':_lrender.rows(claims,self._language),
                             'reports':len(summary['reports']),
                             'set_aside':summary.get('set_aside',0),
                             'folder':folder.name,'needs_device':False}
            self._direction_key=key
        return self._direction
    def run_log(self):
        """The restore log's reading for the page. Read only."""
        with self._lock:return dict(self._run_log or {'state':'none'})
    def run_log_live(self):
        """The same log read while it is being written: claims, and how fresh they are."""
        with self._lock:return dict(self._run_live) if self._run_live else {'state':'none'}
    def read_run_log(self):
        """Read the log already on hand: the earlier run's, at the technician's ask."""
        with self._lock:record=dict(self._run_log or {})
        if not record.get('path'):return {'ok':False,'error':self._tr('Журнала восстановления нет.')}
        result=self._read_run_log(record['path'])
        if record.get('state')=='earlier':result['earlier']=True
        with self._lock:self._run_log=result
        return {'ok':True,'run_log':self.run_log()}
    def reports(self):
        c.DATA.mkdir(parents=True,exist_ok=True)
        if os.name=='nt':os.startfile(str(c.DATA))
        return {'ok':True}
    def export(self):
        path=self._dialog('report')
        if not path:return {'ok':False}
        s=self.state();e=s['evidence'] or {};d=s['device'] or {}
        Path(path).write_text(self._tr("HD Recovery\nРежим: Update\nУстройство: {device}\nСборка: {build}\nCryptex: {cryptex}\nРезультат: {result}\nСохранность данных не подтверждается отчётом.\n",device=d.get('name','—'),build=e.get('build','—'),cryptex=e.get('proposed','—'),result=s['result']),encoding='utf-8');return {'ok':True}
    def check_updates(self):
        # Read-only network check, independent of all device/recovery state.
        with self._lock:
            # Off when the user turned it off. The check itself stays quiet and cheap; the
            # badge is what never appears while a phone is connected or a job is running.
            if not self._update_check:return {'ok':False,'skipped':True,'reason':'disabled'}
            if self._update_checking:return {'ok':False,'error':self._tr('Проверка обновлений уже выполняется.')}
            self._update_checking=True
            self._tools['updates']={'status':'checking','newer':False,'current':c.VERSION}
        def task():
            try:
                cfg=json.loads((c.BASE/'release_config.json').read_text(encoding='utf-8'))
                result=x.update_check(cfg.get('github_repository',''))
            except Exception as exc:
                result={'status':'check_failed','newer':False,'current':c.VERSION,'error':str(exc)[:300]}
            with self._lock:
                self._tools['updates']=result;self._update_checking=False
        threading.Thread(target=task,daemon=True).start()
        return {'ok':True}
    def set_update_check(self,enabled):
        """The check is the user's to turn off: some shops work offline on purpose."""
        enabled=bool(enabled)
        with self._lock:
            self._update_check=enabled
            if not enabled:self._tools.pop('updates',None)
        try:save_preferences({'update_check':enabled})
        except OSError:return {'ok':False,'error':self._tr('Не удалось сохранить настройку.')}
        return {'ok':True,'update_check':enabled}
    def verify_installer(self,path=None):
        """Compare a downloaded installer with the checksums published for its release.

        The app never downloads and never runs an installer; this only reads the file
        the user already saved, and the small checksum file from the same release.
        """
        if not path:
            with self._lock:
                if self._busy:return {'ok':False}
            path=self._dialog('package')
        if not path:return {'ok':False}
        p=Path(path);name=p.name
        with self._lock:tag=(self._tools.get('updates') or {}).get('latest')
        if not isinstance(tag,str) or not re.fullmatch(r'v?(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})',tag):tag='v'+c.VERSION
        try:text,signed_by=x.verified_release_sums(tag)
        except Exception as exc:return {'ok':False,'error':self._tr('Не удалось получить список контрольных сумм')+': '+str(exc)[:200]}
        expected=x.sums_entry(text,name);actual=c.sha(p)
        if not expected:return {'ok':True,'match':False,'listed':False,'file':name,'actual':actual,'signed_by':signed_by,'note':self._tr('Файл не указан в списке контрольных сумм')}
        match=expected==actual
        return {'ok':True,'match':match,'listed':True,'file':name,'expected':expected,'actual':actual,'signed_by':signed_by,'note':self._tr('Хэш совпадает с опубликованным' if match else 'Хэш не совпадает')}
    def panic_previous(self):
        """The next older report from the last copy, analyzed the same way. Read only."""
        with self._lock:
            if not self._panic_files:return {'ok':False}
            self._panic_index=min(self._panic_index+1,len(self._panic_files)-1)
            path=self._panic_files[self._panic_index]
            self._tools['panic']=x.panic_from_bytes(c.read_bytes(path))
            return {'ok':True,'analyzed':Path(path).name,'others':len(self._panic_files)-self._panic_index-1}

    def utility(self,name,path=None,options=None):
        names={'diagnostics','panic','copy_panics','panic_pull','panic_archive','mode_check','apps','device_info','usb','enter_recovery','exit_recovery','restart','backup','inventory','catalog','history','updates','standard_prepare','verify_firmware','resume_ipsw','inspect_installer'}
        if name not in names:return {'ok':False,'error':self._tr('Неизвестный инструмент.')}
        if name=='updates':return self.check_updates()
        with self._lock:
            if self._busy:return {'ok':False,'error':self._tr('Дождитесь завершения операции.')}
        if name in ('panic','diagnostics','inspect_installer'):
            path=self._dialog('panic' if name=='panic' else 'package' if name=='inspect_installer' else 'log')
            if not path:return {'ok':False}
        if name in ('backup','copy_panics'):
            path=path or self._dialog('folder')
            # A cancelled picker is an answer, not silence: the page logs what the call returns,
            # and a bare {'ok':False} leaves the technician with a button that did nothing.
            if not path:return {'ok':False,'error':self._tr('Папка не выбрана: ничего не создавалось и не читалось.')}
        if name in ('enter_recovery','exit_recovery','restart','backup','copy_panics','panic_pull','resume_ipsw'):
            # The question says what the phone will do, not only that a human agreed: this
            # button takes a customer's phone out of normal mode.
            question=('Поставить телефон в Recovery Mode? Он перезагрузится и выйдет из обычного режима.'
                      if name=='enter_recovery' else 'Подтвердите согласие владельца устройства. Продолжить операцию?')
            if not self._window or not self._window.create_confirmation_dialog('HD Recovery',self._tr(question)):
                return {'ok':False,'error':self._tr('Операция не подтверждена: ничего не запускалось.')}
        def task():
            root=self._paths['engine']
            if name=='diagnostics':result=x.restore_diagnostics(c.read_log(path))
            elif name=='panic':result=x.panic_from_bytes(c.read_bytes(path))
            elif name=='apps':
                c.require(not c.missing_tools(root),self._tr('Список приложений недоступен: в движке нет ideviceinstaller. Соберите движок заново.'))
                result=x.app_inventory(root)
            elif name=='device_info':result=x.device_info(root)
            elif name=='usb':result=x.usb_check()
            elif name in ('enter_recovery','exit_recovery','restart'):
                try:result=x.change_mode(root,name)
                except ValueError as error:
                    # The card's buttons report on the card, so the refusal is kept as the
                    # answer there as well as written to the console. The card says what
                    # happened to the phone; which tool refused belongs in the console with
                    # the rest of the internals, where the technician can go and read it.
                    if name not in ('enter_recovery','exit_recovery'):raise
                    self._write(str(error),'warn')
                    result={'error':self._tr('Телефон не вышел из Recovery. Проверьте кабель и повторите.'
                                             if name=='exit_recovery' else
                                             'Телефон не вошёл в Recovery. Проверьте кабель и повторите.')}
            elif name in ('copy_panics','panic_pull'):
                # panic_pull is the card's one button: our own folder, no dialog in the way.
                try:
                    result=x.copy_panics(root,Path(path)/('HDRecovery-panics-'+time.strftime('%Y%m%d-%H%M%S')) if name=='copy_panics' else None)
                except ValueError as error:
                    # The card names the state (locked, untrusted, DFU, absent) instead of leaving
                    # an empty page, so the message is kept as the answer as well as logged.
                    if name=='copy_panics':raise
                    told=i18n.said(str(error))
                    self._write(str(error),'warn')
                    result={'error':told['text'],'error_key':told['key'],'error_fields':told['fields']}
                    if isinstance(error,c.ModeError):result['mode']=error.mode
                else:
                    # The copy is only half the job: he pressed one button to get the fault and
                    # the fix, so the newest report is analyzed straight away, on the same page.
                    with self._lock:
                        self._panic_files=[str(f) for f in x.panic_reports(result['folder'])]
                        self._panic_index=0
                    if self._panic_files:
                        result['analyzed']=Path(self._panic_files[0]).name
                        result['others']=len(self._panic_files)-1
                        with self._lock:self._panic_list=self._build_panic_list(self._panic_files)
                        with self._lock:self._tools['panic']=x.panic_from_bytes(c.read_bytes(self._panic_files[0]))
            elif name=='panic_archive':
                try:
                    info=x.sysdiagnose_panic(self._paths['sysdiagnose'])
                except ValueError as error:
                    told=i18n.said(str(error))
                    self._write(str(error),'warn')
                    result={'error':told['text'],'error_key':told['key'],'error_fields':told['fields']}
                else:
                    data=info.pop('data')
                    with self._lock:
                        # No local folder to walk here, so the pager is cleared: the archive's
                        # own report is what the page below shows.
                        self._panic_files=[];self._panic_index=0
                        self._tools['panic']=x.panic_from_bytes(data)
                    result=info
            elif name=='backup':result=x.encrypted_backup(root,Path(path)/('HDRecovery-backup-'+time.strftime('%Y%m%d-%H%M%S')))
            elif name=='inventory':
                # Same treatment as the catalogue rows: the size is printed once, by fw_size,
                # so a file cannot read 11.6 GB in one place and 11.6 GB in another by two
                # different roundings.
                result=[{**row,'size_text':fw_size(row.get('size'))} for row in x.firmware_inventory()]
            elif name=='verify_firmware':
                # The row the technician selected is part of the question: a build named on the
                # card is the one the answer must be about, and a file that is a different build
                # is a refusal, not a silent verification of something else.
                result=x.verify_firmware(root,self._paths['ipsw'],build=str((options or {}).get('build') or ''))
            elif name=='resume_ipsw':
                d=c.get_device(root);e=c.analyse(c.read_log(self._paths['log']))
                c.require(e.kind=='confirmed' and e.update and e.ecids==(d.ecid,) and e.build,self._tr('Нужен подтверждённый журнал Update для этого телефона.'))
                path_result=x.resumable_download(d,e.build,self._write)
                with self._lock:self._paths['ipsw']=str(path_result)
                result={'file':str(path_result),'status':'Verified'}
            elif name=='inspect_installer':result=x.inspect_installer(path)
            elif name=='standard_prepare':
                p=x.standard_plan(root,self._paths['ipsw'],self._paths['log'])
                with self._lock:self._standard_plan=p
                result={'device':p.device.name,'build':p.fw.build,'mode':'Standard Update','cryptex_override':False}
            elif name=='catalog':
                # The model comes from device_info under whichever name the mode uses, and the
                # size is printed in the units the rest of the page prints: a raw byte count
                # beside a build id is a number nobody reads at a glance, and the card behind
                # this box already says 10.9 GB for the same file. The bytes stay beside it.
                d=x.device_info(root)
                rows=x.catalog(d.get('product') or d.get('ProductType',''))
                result=[{**row,'size_text':fw_size(row.get('size'))} for row in rows]
            elif name=='history':result=x.session_history()
            elif name=='mode_check':
                # The card asks what the phone is doing right now, so its state line is a
                # reading and not a sentence remembered from the last press.
                result=c.mode_payload(root)
            # The card reads the mode under its own key: the action is called mode_check,
            # the reading it produces is 'mode', and every reader in the window looks for
            # tools.mode. Storing it under the action name left the card reading nothing and
            # the pull button dead, with no error to show for it.
            key='mode' if name=='mode_check' else name
            with self._lock:self._tools[key]=result
            # Reading the phone's mode is not an action the technician took, so it does not
            # write a console line: opening the page twice would otherwise fill the log.
            if name!='mode_check':
                self._write(self._tr('Инструмент: {name} · готово',name=name),'ok')
        with self._lock:
            if self._busy:return {'ok':False}
            self._clear()
            # The mode reading is not discarded while the next one is taken. It is a reading
            # of a phone that has not changed, and dropping it gated the pull button for the
            # length of every re-check - including the one that opening the card starts by
            # itself, which is how a booted phone came to look unread for half a second at a
            # time. A new reading replaces it when it lands, and a phone that left the bus
            # reads as absent, so nothing stale survives a check that actually ran.
            if name!='mode_check':self._tools.pop(name,None)
            if name in ('enter_recovery','exit_recovery','restart'):
                self._device=None
                # The phone leaves the bus and comes back in the new mode, so the next
                # reading is taken at once instead of on the next slow tick.
                self._watch_last_state=0.0
            return self._job('HD Recovery · '+name,task,key=name)
    def iboot(self,line):
        """One line to iBoot over USB, with the phone's own answer kept in the panel."""
        with self._lock:
            if self._busy:return {'ok':False,'error':self._tr('Дождитесь завершения операции.')}
            root=self._paths['engine']
        try:
            result=x.iboot_send(root,line)
        except (ValueError,OSError,subprocess.SubprocessError) as error:
            return {'ok':False,'error':str(error)[:300]}
        # Only a line that actually left the computer is kept as a send. A refusal before
        # sending is answered on the spot and would otherwise look like a command the phone
        # saw and ignored.
        if result.get('outcome') in ('reply','no_reply'):
            with self._lock:
                self._iboot_history.append(result)
                del self._iboot_history[:-40]
                # The phone answered, so whatever stopped the last line is over.
                self._iboot_block=None
        elif result.get('outcome')=='blocked' and result.get('reason') in ('kis_mode','open_failed','tool_missing'):
            # A state we learned only by trying: the panel keeps saying it until the phone
            # answers something, so the header can never contradict the line under it.
            with self._lock:
                self._iboot_block={'reason':result.get('reason'),'mode':result.get('mode')}
        return {'ok':True,'result':result}
    def iboot_clear(self):
        with self._lock:self._iboot_history=[]
        return {'ok':True}
    def iboot_env(self):
        """Read the phone's whole iBoot environment, and the identity it prints beside it.

        One button, one read: the mode, then `irecovery -q` for the identity the bootloader
        answers, then the environment itself. The reading is kept, so the panel and the report
        show the same answer until the next press; a read that did not happen writes its reason
        into the log here, because a card that says "not read" without a line anywhere is the
        silent failure this app keeps fixing.
        """
        with self._lock:
            if self._busy:return {'ok':False,'error':self._tr('Дождитесь завершения операции.')}
            root=self._paths.get('engine') or ''
        mode,_pwnd=c.attached_state(root)
        fields={}
        identity_argv=None
        if mode=='recovery':
            try:
                identity=x.recovery_details(root) or {}
                fields=dict(identity.get('fields') or {})
                identity_argv=identity.get('argv') or None
            except (ValueError,OSError,subprocess.SubprocessError) as error:
                # The environment is still worth asking for without the identity rows: the two
                # reads are separate, and one failing does not cancel the other.
                self._write(str(error)[:200],'warn')
        reading=ibootenv.read(root,mode=mode,identity=fields,identity_argv=identity_argv)
        when=datetime.now()
        document=ibootenv.document(reading,when)
        change={}
        earlier={}
        previous_name=''
        if reading['state']=='ok':
            # A snapshot on every successful read, so the diff needs no second button: this
            # read is compared with the one before it, and the comparison names that file.
            try:
                previous_name,earlier=ibootenv.previous_snapshot(c.DATA,document)
                if earlier:change=ibootenv.diff(document,earlier,previous_name)
                document['diff']=change
                document['snapshot']=ibootenv.save_snapshot(c.DATA,document,when)
            except OSError as error:
                # A folder that cannot be written is not a failed read: the panel still shows
                # what the phone said, and the log says the snapshot is missing.
                self._write(self._tr('Снимок среды не сохранён: {why}',why=str(error)[:200]),'warn')
        # The AP nonce against the previous snapshot for this phone: a fact about two stored
        # readings, with the moment of the earlier one and the file it lives in.
        panel=ibootenv.panel(reading,change,
                             ibootenv.nonce_change(earlier,document,
                                                   str(Path(c.DATA)/'iboot'/ibootenv.snapshot_key(document)/previous_name) if previous_name else ''))
        # The write lock's first stage: the phone in hand must be the phone the snapshot
        # describes. The gate stays switched off in this build, so this only says whether the
        # identity would let it open.
        panel['gate']=ibootenv.gate(document,earlier,_pwnd)
        with self._lock:
            self._iboot_env=reading;self._iboot_env_doc=document
            self._iboot_env_panel=panel
        said=ibootenv.sentence(reading)
        self._write(self._tr(said['key'],**said['fields']),'info' if reading['state']=='ok' else 'warn')
        return {'ok':True,'env':self._iboot_env_panel}
    def iboot_env_export(self):
        """Write this read as one bundle: the JSON document and the text report beside it.

        Both files carry the identity query, the whole environment and the moment it was read,
        so either one can be handed over on its own. Nothing is written to the phone.
        """
        with self._lock:
            document=dict(self._iboot_env_doc or {})
            language=self._language
        if not document:
            return {'ok':False,'error':self._tr('Сначала прочитайте среду: сохранять пока нечего.')}
        folder=Path(c.DATA)/'iboot'/ibootenv.snapshot_key(document)
        stamp=datetime.now().strftime('%Y%m%d-%H%M%S')
        try:
            folder.mkdir(parents=True,exist_ok=True)
            data=folder/('iboot-%s.json'%stamp)
            data.write_text(json.dumps(document,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            text=ibootenv.save_text(folder,document,language,'iboot-%s.txt'%stamp)
        except OSError as error:
            return {'ok':False,'error':self._tr('Отчёт не сохранён: {why}',why=str(error)[:200])}
        self._write(self._tr('Отчёт сохранён: {path}',path=str(folder)))
        return {'ok':True,'json':str(data),'text':text,'folder':str(folder)}
    def iboot_env_open(self,path=''):
        """Open the folder the export went to, when the technician asks for it."""
        target=Path(path or (Path(c.DATA)/'iboot'))
        if os.name!='nt' or not target.exists():return {'ok':False}
        os.startfile(str(target))  # noqa: S606 - the technician pressed the button for this folder
        return {'ok':True}
    def pre_restore_check(self):
        """The file against the phone, before anything is restored.

        One press, two reads and one question: the chosen IPSW's own BuildManifest, the
        identity the attached phone prints in Recovery, and Apple's answer for that build and
        that ECID. Nothing is written to the phone and no restore is started here - the panel
        exists so that a wrong-board file or a closed signing window is seen on this screen
        instead of at the end of a restore.

        A read that could not happen is still a reading: the mode it found, or the field the
        phone did not print, is what the panel shows, and the log carries the same sentence.
        """
        with self._lock:
            if self._busy:return {'ok':False,'error':self._tr('Дождитесь завершения операции.')}
            root=self._paths.get('engine') or ''
            ipsw=self._paths.get('ipsw') or ''
        mode,_pwnd=c.attached_state(root)
        fields={}
        if mode=='recovery':
            try:
                identity=x.recovery_details(root) or {}
                fields=dict(identity.get('fields') or {})
                if not fields and identity.get('message'):
                    self._write(str(identity['message'])[:200],'warn')
            except (ValueError,OSError,subprocess.SubprocessError) as error:
                # The file's side is still worth reading without the phone's, so a failed
                # identity read is written down and the check carries on with what it has.
                self._write(str(error)[:200],'warn')
        reading=prerestore.read(ipsw,fields,mode=mode)
        panel=prerestore.panel(reading)
        with self._lock:self._pre_restore=panel
        said=prerestore.sentence(reading)
        self._write(self._tr(said['key'],**said['fields']),'info' if reading['state']=='ok' else 'warn')
        return {'ok':True,'pre_restore':panel}
    def standard_restore(self,consent,version=None):
        with self._lock:
            if consent is not True or version!=AGREEMENT_VERSION or self._busy or not self._standard_plan:return {'ok':False,'error':self._tr('Обычное обновление: сначала проверка и согласие владельца.')}
            p=self._standard_plan
        if not self._window or not self._window.create_confirmation_dialog('HD Recovery',f'{p.device.name} — iOS {p.fw.version} — Standard Update. '+self._tr('Подтвердите принятие соглашения {version} и согласие владельца на эту операцию. Начать обновление?').format(version=AGREEMENT_VERSION)):return {'ok':False}
        with self._lock:
            if self._busy or self._standard_plan is not p:return {'ok':False}
            self._clear();self._write(self._tr('Обычное обновление · соглашение {version} · {build}',version=AGREEMENT_VERSION,build=p.fw.build))
            return self._job('Standard Update',lambda:self._run_restore(p,x.launch_standard))
    def utility_export(self,name):
        with self._lock:
            if self._busy or name not in self._tools:return {'ok':False}
            result=self._tools[name]
        path=self._dialog('report')
        if not path:return {'ok':False}
        Path(path).write_text(json.dumps({'tool':name,'result':result},ensure_ascii=False,indent=2),encoding='utf-8');return {'ok':True}
    def errors_lookup(self,text):
        """Errors view: read only, so a lookup can never change a restore."""
        with self._lock:
            language=self._language
        return errorcodes.lookup(text,language)
    def iboot_lookup(self,text,model=''):
        """One code typed in, answered by the same tables the log path uses.

        Never one answer when the sources disagree: each reading keeps its source and its
        evidence status, because a repeated DEC is a collision and not a diagnosis.
        """
        # A capture states its own CPID; with an empty model field the page reads the model
        # from the log and says which one it used, so he can correct it rather than trust it.
        derived=''
        if not str(model or '').strip():
            derived=iboot.derive_model(text)
            if derived:model=derived
        answer=iboot.lookup(text,model)
        answer['derived_model']=derived
        model_labels={'filemap':'Карта файлов загрузки','bootstage':'Матрица этапов загрузки'}
        for row in (answer.get('model') or {}).get('readings') or []:
            row['source_label']=self._tr(model_labels.get(row.get('source'),row.get('source') or ''))
        labels={'numeric':'Числовая таблица','master':'Мастер-база','case':'Реальный лог','registry':'Реестр'}
        evidence={'none':'Нет статуса проверки','unverified':'Не проверено по журналам',
                  'registry':'Из реестра','real log':'Подтверждено журналом'}
        for item in answer['readings']:
            item['source_label']=self._tr(labels.get(item['source'],item['source']))
            item['evidence_label']=self._tr(evidence.get(item.get('evidence',''),''))
        answer['settle']=self._tr(answer['settle']) if answer.get('settle') else ''
        return answer

    # -- the boot terminal --------------------------------------------------
    def _boot_payload(self,lines=None,cursor=0):
        """The terminal's state as words the technician reads, in the chosen language."""
        s=self._boot.summary()
        return {'lines':list(lines or []),'cursor':cursor,'path':self._boot_path,
                'watching':self._boot_watch,'error':self._boot_error,
                'mode':self._tr(bootlog.MODES.get(s['mode'],bootlog.MODES['unknown'])),
                'stage':self._tr(bootlog.STAGE_KEYS[s['stage']]) if s['stage'] in bootlog.STAGE_KEYS else '',
                'device':s['device'],'checkpoints':s['checkpoints'],
                # None, not zero: a capture that never printed the counters has no count,
                # and the page says so instead of inventing two zeros.
                'counters':dict(s['counters']) if s.get('counters_seen') else None,
                'counters_seen':bool(s.get('counters_seen')),
                'folded':s.get('folded',0),'watchdogs':s.get('watchdogs',0),
                'failure':s['failure'],'repeats':s['repeats'],
                # The one fault, whatever form it arrived in, and the plain answer when
                # there is none: a healthy capture must say so instead of staying blank.
                'fault':dict(s['fault'],kind=self._tr(bootlog.KIND_KEYS.get((s['fault'] or {}).get('kind',''),'')))
                        if s.get('fault') else None,
                'no_fault':bool(s.get('no_fault')),'stopped_by_user':bool(s.get('stopped_by_user')),
                'waiting':bool(s.get('waiting')),'commands':s.get('commands',0),
                'worth':[{'line':w.get('line',0),'text':w.get('text',''),
                          'kind':self._tr(bootlog.KIND_KEYS.get(w.get('kind',''),''))}
                         for w in s.get('worth_a_look') or []],
                'sensors':[{'name':row.get('name',''),'description':row.get('description',''),
                            'installed':row.get('installed','')} for row in s.get('sensors') or []],
                'missing_sensors':list(s.get('missing_sensors') or []),
                'panic_block':({key:value for key,value in (s.get('iboot_panic') or {}).items()}
                               if s.get('iboot_panic') else None),
                'hidden':[{'label':self._tr(bootlog.NOISE_KEYS[k]),'count':v} for k,v in s['hidden'].items()],
                'hidden_total':s['hidden_total'],'shown':s['shown'],'total':s['total'],
                'empty':bool(s['empty'] and self._boot_path),
                # An unattached terminal is not an empty capture: the DFU note is an
                # answer about a file that was read, so it only appears once one was.
                'notes':[self._tr(k) for k in s['note_keys']] if self._boot_path else [],
                'kinds':{kind:self._tr(key) for kind,key in bootlog.KIND_KEYS.items()},
                'syslog':self._syslog_state(),
                # What the stream itself said, beside the block it read. The reference is
                # data loaded at start: with no dataset installed the page says so and the
                # lookup is inert, and no cause is ever named without it.
                'blocks':self._console_blocks(),
                'lifted':self._stream.summary(),
                'reference':self._reference_state(),
                'source':'port' if self._serial_state in ('connected','closed','error') else 'file',
                'serial':{'ports':serialport.ports(),'adapters':serialport.adapters(),'baud':self._serial_baud,'rates':list(serialport.BAUD_RATES),
                          'seconds':(round(time.monotonic()-self._serial_since,1) if self._serial_since else None),
                          'port':self._serial_port,'state':self._serial_state,'error':self._serial_error,
                          'lines':self._serial_lines,'bytes':self._serial_bytes,
                          'auto':dict(self._serial_auto),'rate_source':self._serial_rate_source,
                          'wrote':getattr(self._serial,'wrote_settings',None),
                          'busy_key':'Порт занят другой программой: закройте её и подключитесь снова.',
                          'missing_key':'Порт не найден. Проверьте кабель и выберите другой порт.',
                          'closed_key':'Порт закрылся: телефон или кабель отключились.'}}
    def _reference_state(self):
        """Whether the panic reference is installed, and how big it is.

        Absent is a state the page shows, not an error: the lookup stays inert and the
        technician is told that no reference is installed rather than shown a guess.
        """
        if not ibootref.available():
            return {'installed':False,'records':0}
        try:
            return {'installed':True,'records':len(ibootref.load().get('records') or [])}
        except (OSError, ValueError):
            return {'installed':False,'records':0}

    def _console_blocks(self):
        """Every block the stream produced, each with what the reference says beside it.

        The code is decimal, the layer is the one the block itself printed, and the
        candidates are returned as they are: nothing is chosen and no address is mapped.
        """
        out=[]
        for row in self._stream.rows():
            item=dict(row)
            if row.get('code_dec') is not None:
                text='\n'.join(row.get('lines') or [])
                layer=ibootref.classify_layer(text)
                found=ibootref.lookup(row['code_dec'],layer=layer)
                item['reference']={'status':found['status'],'layer':layer,
                                   'candidates':found['candidates'],'cases':found['cases'],
                                   'conflict':found['conflict'],'registry_note':found['registry_note']}
            out.append(item)
        return out

    def _syslog_state(self):
        """The log pane's whole account of itself: state, sentence, count, age.

        The count and the age of the last line are always present, because a pane
        with no lines has to be able to say that it has no lines rather than look
        like a healthy silence.
        """
        relay=self._syslog_relay()
        snap=relay.snapshot()
        snap['available']=relay.available()
        return snap

    def capture_hint(self):
        """The one place a capture path can come from without a dialog.

        Purple mode, when it comes, arrives as a third source on this same seam: it
        opens its own port and prints, and the page reads it exactly as it reads a file
        or a COM port today (state['boot']['source'] names which). Nothing on the page
        assumes there are only two sources, so adding the third is a new value here, not
        a rewrite of the console."""
        """The one place a capture path can come from without a dialog.

        Today it is the environment variable and nothing sets it, so the panel opens
        with no file and says so. Anything that later knows where a capture is written
        calls this same seam; nothing else in the app learns about a tool or a port.
        """
        return os.environ.get('HD_RECOVERY_CAPTURE','').strip()

    # -- the UART console ---------------------------------------------------
    def serial_connect(self,port=None,baud=None):
        """Open the console port. Read only: the port is opened, never written to."""
        name=str(port or self._serial_port or '').strip()
        rate=serialport.parse_baud(baud) or self._serial_baud or serialport.BAUD_DEFAULT
        if not name:
            ports=serialport.ports()
            name=ports[0] if ports else ''
        with self._lock:
            self._serial_stop()
            if not name:
                self._serial_state='error'
                self._serial_error=self._tr('Порт не найден. Проверьте кабель и выберите другой порт.')
                return {'ok':False,'error':self._serial_error}
            try:
                port_obj=serialport.Port(name,rate).open()
            except serialport.PortError as error:
                self._serial_state='error';self._serial_port=name;self._serial_error=error.key
                text={'port_busy':'Порт занят другой программой: закройте её и подключитесь снова.',
                      'port_missing':'Порт не найден. Проверьте кабель и выберите другой порт.'}.get(
                          error.key,'Порт не открылся.')
                self._serial_error=self._tr(text)
                return {'ok':False,'error':self._serial_error}
            except OSError as error:
                self._serial_state='error';self._serial_port=name;self._serial_error=str(error)[:160]
                return {'ok':False,'error':self._serial_error}
            self._serial=port_obj;self._serial_port=name;self._serial_baud=rate;self._serial_since=time.monotonic()
            self._serial_lines=port_obj.lines_left;self._serial_bytes=0
            self._serial_state='connected';self._serial_error=''
            self._boot=bootlog.Stream();self._stream=console.Console();self._boot_path='';self._boot_offset=0
            self._boot_codec=codecs.getincrementaldecoder('utf-8')(errors='replace')
            self._serial_thread=threading.Thread(target=self._serial_read,daemon=True)
            self._serial_thread.start()
        return {'ok':True,'boot':self.boot_state(0)}

    def _serial_read(self):
        """Read whatever the phone printed and hand it to the same parser the file uses."""
        while True:
            with self._lock:
                port=self._serial
            if port is None:return
            try:
                data=port.read(4096)
            except serialport.PortClosed:
                with self._lock:
                    self._serial_state='closed'
                    self._serial_error=self._tr('Порт закрылся: телефон или кабель отключились.')
                return
            except serialport.PortError as error:
                with self._lock:
                    self._serial_state='error';self._serial_error=self._tr('Порт закрылся: телефон или кабель отключились.')
                return
            if data:
                with self._lock:
                    self._serial_bytes+=len(data)
                    text=self._boot_codec.decode(data)
                    self._boot.feed(text);self._stream.feed(text)
            time.sleep(0.15)

    def _serial_stop(self):
        thread=self._serial_thread;self._serial_thread=None
        self._serial_since=None
        port=self._serial;self._serial=None
        if port is not None:
            try:port.close()
            except OSError:pass
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=1.0)

    def serial_disconnect(self):
        with self._lock:
            self._serial_stop()
            self._serial_state='off';self._serial_error=''
        return {'ok':True}

    def serial_auto(self):
        """One pass over the rates, because a person pressed the button.

        The pass reopens the port once per rate, and a reopen can drop DTR: this code never
        asserts a modem line, but Windows drops the line when the handle closes, so a cable
        wired DTR to reset can restart the phone during the search. That is why it takes a
        press, why the page says it before it starts, and why the manual rates stay usable.
        """
        with self._lock:
            if self._serial_auto.get('state')=='probing':
                return {'ok':False,'error':self._tr('Поиск скорости уже идёт.')}
            port=str(self._serial_port or '').strip()
            if not port:
                ports=serialport.ports()
                port=ports[0] if ports else ''
            if not port:
                return {'ok':False,'error':self._tr('Нет ни одного COM-порта: искать скорость не на чем.')}
            self._serial_stop()
            self._serial_state='off';self._serial_error=''
            self._serial_stop_flag=threading.Event()
            self._serial_auto={'state':'probing','best':None,'scores':[]}
        threading.Thread(target=self._serial_auto_run,args=(port,),daemon=True).start()
        return {'ok':True}

    def _serial_auto_run(self,port):
        def opener(name,rate):
            return serialport.Port(name,rate).open()
        try:
            result=baudprobe.probe(opener,port,list(serialport.BAUD_RATES),stop=self._serial_stop_flag)
        except Exception as error:  # noqa: BLE001 - the sentence names what stopped it
            with self._lock:
                self._serial_auto={'state':'none','best':None,'scores':[],'error':str(error)[:160]}
            return
        if result.get('cancelled'):
            # A stopped pass leaves the port closed at the manual rate, and says so.
            with self._lock:
                self._serial_auto={'state':'cancelled','best':None,'scores':result['scores']}
            return
        with self._lock:
            self._serial_auto={'state':'found' if result['found'] else 'none',
                               'best':result['best'],'scores':result['scores'],
                               'best_score':result['best_score']}
        if result['found']:
            # Open at the rate that produced readable text, never at a guess.
            self.serial_connect(port,result['best'])
            with self._lock:self._serial_rate_source='auto'

    def serial_auto_cancel(self):
        """Stop the pass after the rate that is being read, and leave the port closed."""
        with self._lock:
            if self._serial_auto.get('state')!='probing':
                return {'ok':False,'error':self._tr('Поиск скорости не идёт.')}
            self._serial_stop_flag.set()
        return {'ok':True}

    def serial_rate(self,rate):
        """The rate he chose by hand. It wins over anything the search decided."""
        value=serialport.parse_baud(rate)
        if not value:
            return {'ok':False,'error':self._tr('Такой скорости нет в списке.')}
        with self._lock:
            self._serial_baud=value;self._serial_rate_source='manual'
        return {'ok':True}

    def serial_save(self):
        """Save the stream exactly as it arrived, with a header that says how it was taken.

        The header is the only line this program adds: the rate, whether a person chose it
        or the search found it, the port, and the byte count. Everything after it is the raw
        stream, because a file that cannot say how it was captured is not evidence.
        """
        with self._lock:
            raw=self._stream.raw() if getattr(self,'_stream',None) is not None else ''
            port=self._serial_port;rate=self._serial_baud;source=self._serial_rate_source
            count=self._serial_bytes
        if not raw.strip():
            return {'ok':False,'error':self._tr('В этой записи нет строк: сохранять нечего.')}
        path=self._dialog('console_text')
        if not path:
            return {'ok':False}
        header=('# HD Recovery console capture\n'
                '# port: %s\n# rate: %s (%s)\n# bytes: %s\n'
                % (port or 'file', rate, 'found by search' if source=='auto' else 'chosen by hand', count))
        Path(path).write_text(header+raw+'\n',encoding='utf-8')
        return {'ok':True,'path':str(path)}

    # -- what the phone says about its own parts ----------------------------
    def _build_panic_list(self, files):
        """Every report in the folder as one row, with identical panics counted."""
        reports = []
        for path in files:
            try:
                reports.append(panicread.read(path))
            except (OSError, ValueError) as error:
                self._write(str(error), 'warn')
        rows = panicread.listing(reports)
        return {'rows': rows, 'count': len(reports), 'folder': str(Path(files[0]).parent) if files else ''}

    def _panic_read(self, text=None, path=None):
        """Read a panic report in whichever format it is in, and say which one.

        Three formats reach this panel: an iBoot panic (the bootloader, before iOS
        exists), an iOS panic (the kernel), and text that is neither. The format is
        decided from the log's own literals; nothing is reshaped to fit a reader.
        """
        raw = Path(path).read_text(encoding='utf-8', errors='replace') if path else (text or '')
        name = Path(path).name if path else ''
        verdict = ibootpanic.read(raw)
        if verdict['format'] == 'iboot':
            return {'state': 'ok', 'format': 'iboot', 'name': name, 'pasted': not path,
                    'iboot': verdict['iboot'], 'note': verdict['note'], 'blob': raw,
                    'fields': {}, 'kexts': [], 'codes': [], 'verdict': None}
        if verdict['format'] == 'neither':
            return {'state': 'ok', 'format': 'neither', 'name': name, 'pasted': not path,
                    'note': verdict['note'], 'blob': raw, 'iboot': None,
                    'fields': {}, 'kexts': [], 'codes': [], 'verdict': None}
        reader = panicread.read(path) if path else panicread.with_summary(panicread.read_text(raw))
        reader['format'] = 'ios'
        return reader

    def panic_refresh(self):
        """Read the phone's crash folder now, and rebuild the list from what came back.

        The list is built from files already on this machine, so it is cheap and safe to
        render on every tick. This is the one call that touches the phone, and it only runs
        when the technician presses the button.
        """
        root = self._paths['engine']
        with self._lock:
            if self._busy:
                return {'ok': False}
        try:
            result = x.copy_panics(root)
        except Exception as error:  # noqa: BLE001 - the card says what the phone answered
            return {'ok': False, 'error': str(error)[:300]}
        files = [str(f) for f in x.panic_reports(result['folder'])]
        listing = self._build_panic_list(files)
        with self._lock:
            self._panic_files = files
            self._panic_list = listing
        return {'ok': True, 'count': listing['count'], 'rows': len(listing['rows']), 'folder': listing['folder']}

    def panic_open(self, name):
        """Open one report from the pulled folder by its file name."""
        for path in self._panic_files:
            if Path(path).name == name:
                reader = self._panic_read(path=path)
                reader['state'] = 'ok'
                with self._lock:
                    self._panic_reader = reader
                return {'ok': True}
        return {'ok': False, 'error': self._tr('Этого отчёта нет в папке. Обновите список.')}

    def panic_save(self):
        """Write the open report's text where the technician chooses."""
        with self._lock:
            reader = self._panic_reader
        if not reader or reader.get('state') != 'ok':
            return {'ok': False, 'error': self._tr('Сначала откройте отчёт.')}
        path = self._dialog('panic_text')
        if not path:
            return {'ok': False}
        Path(path).write_text(reader.get('blob') or '', encoding='utf-8')
        self._record_panic_saved(path, 'raw')
        return {'ok': True, 'path': str(path)}

    def panic_paste(self, text):
        """Read a panic report someone pasted in, exactly the way a file is read.

        The pasted text is the technician's own copy of the log, so it is read by the same
        reader and shown in the same panel as an opened file: one path, one set of fields.
        """
        text = (text or '').strip()
        if not text:
            return {'ok': False, 'error': self._tr('Вставьте текст отчёта.')}
        try:
            reader = self._panic_read(text=text)
        except Exception as error:  # noqa: BLE001 - the message is shown to the technician
            return {'ok': False, 'error': str(error)[:300]}
        reader['state'] = 'ok'
        # The label is the interface's job, not the backend's: a name translated here would
        # stay in the language the app happened to be in when the text was pasted.
        reader['pasted'] = True
        with self._lock:
            self._panic_reader = reader
        return {'ok': True}

    def flash_fix_check(self):
        """Say whether the storage-full repair applies to the log that is selected.

        Read only. The answer comes from the log the technician chose, never from the error
        number alone, and the button that follows it is only offered when this says yes.
        """
        with self._lock:
            path = self._paths.get('log') or ''
        if not path or not Path(path).is_file():
            return {'ok': False, 'reason': 'no_log'}
        try:
            text = Path(path).read_text(encoding='utf-8', errors='replace')
        except OSError as error:
            return {'ok': False, 'reason': 'no_log', 'error': str(error)[:200]}
        result = flashfix.diagnose(text)
        result['ok'] = True
        return result

    def ioregistry_dump(self):
        """Save the phone's IORegistry as one readable file, and say where it went.

        The details page names the entry and key beside every value it reads; this writes the
        same entries as the phone published them, so a technician can follow any value on the
        page to the line it came from instead of taking the page's word for it. It reads the
        phone and writes a file on this computer, and it changes nothing on the device.
        """
        try:
            with self._lock:
                serial = str(((self._device_details or {}).get('fields') or {}).get('serial') or '')
                extra = list(self._ioreg_nodes or [])
            info = x.ioregistry_file(self._paths['engine'], serial, extra)
        except Exception as error:  # noqa: BLE001 - the reason goes to the technician
            return {'ok': False, 'error': str(error)[:300]}
        return dict(info, ok=True)

    def ioregistry_open_folder(self):
        """Open the folder the registry dumps are written to, or say why it could not open."""
        try:
            folder = str(x.ioregistry_folder())
        except Exception as error:  # noqa: BLE001
            return {'ok': False, 'error': str(error)[:200]}
        try:
            if os.name == 'nt':
                os.startfile(folder)  # noqa: S606 - the technician asked for this folder
            else:
                webbrowser.open('file://' + folder)
        except Exception as error:  # noqa: BLE001 - the card says the folder did not open
            return {'ok': False, 'error': str(error)[:200], 'folder': folder}
        return {'ok': True, 'folder': folder}

    def display_record(self):
        """The display identity record: four fields, each with the node and key it came from.

        Read only. Nothing is written to the phone, and no vendor data is held here: a field the
        phone does not publish says so, with the nodes that were tried.
        """
        try:
            return displayrecord.record(self._paths['engine'])
        except Exception as error:  # noqa: BLE001 - the card names the fault instead of emptying
            return {'fields': [], 'nodes': {}, 'payloads': displayrecord.payload_map(),
                    'error': str(error)[:300]}

    def camera_record(self):
        """The camera identity record: serials by position, the phone's flags, read only.

        Nothing is written to the phone and no verdict is made: a flag is printed as the phone
        published it, and a position the phone does not publish says so with the nodes tried.
        """
        try:
            return camerarecord.record(self._paths['engine'])
        except Exception as error:  # noqa: BLE001 - the card names the fault instead of emptying
            return {'fields': [], 'nodes': {}, 'positions': [], 'error': str(error)[:300]}

    def audio_record(self):
        """The audio card: the amplifier node if it answers, and what to do instead for the rest."""
        try:
            return audiorecord.record(self._paths['engine'])
        except Exception as error:  # noqa: BLE001 - the card names the fault instead of emptying
            return {'fields': [], 'nodes': {}, 'error': str(error)[:300]}

    def panic_record(self):
        """The fault analyzer card: what this session can obtain from the PC, row by row.

        Read only, and no verdict: the rows that no computer can answer say why and what to do
        on the device instead.
        """
        with self._lock:
            reader = dict(self._panic_reader) if self._panic_reader else None
            pulled = len(self._panic_files or [])
        if reader:
            reader.pop('raw', None)
        try:
            return panicrecord.record(reader, pulled)
        except Exception as error:  # noqa: BLE001 - the card names the fault instead of emptying
            return {'fields': [], 'report': {}, 'error': str(error)[:300]}

    def battery_record(self):
        """The battery card: twelve rows, each with its number and source, or its absence."""
        try:
            return batteryrecord.record(self._paths['engine'])
        except Exception as error:  # noqa: BLE001 - the card names the fault instead of emptying
            return {'fields': [], 'nodes': {}, 'error': str(error)[:300]}

    def power_watch(self, on=True):
        """Run the live charging readout while a page that shows it is open.

        The read is a spawned tool, so it is not left running for a window nobody is looking at:
        the page turns it on when it opens the device card and off when it leaves.
        """
        on = bool(on)
        with self._lock:
            self._power_watch = on
            alive = bool(self._power_thread and self._power_thread.is_alive())
            if on and not alive:
                self._power_thread = threading.Thread(target=self._power_loop, daemon=True)
                self._power_thread.start()
        return {'ok': True, 'on': on}

    def _power_loop(self):
        """One charging reading every few seconds, and only where it can be read.

        Nothing is read while a job owns the device, while the window has stopped polling, or in
        a mode that has no diagnostics relay. The snapshot keeps the mode and moment it was taken
        in, so a card left on screen through a mode change shows a last-known reading and says
        so, instead of a number that looks current.
        """
        time.sleep(self.POWER_FIRST_SECONDS)
        while True:
            with self._lock:
                if not self._power_watch:
                    return
                mode = (self._watch or {}).get('mode') or ''
                busy = self._busy
                polling = bool(self._watch_last_state) and \
                    (time.time() - self._watch_last_state) <= self.WATCH_IDLE_POLLS
            if not busy and polling and mode == 'booted':
                snapshot = power.read(self._paths['engine'], mode='booted')
                with self._lock:
                    # Written only if the phone is still booted: a reading that started before a
                    # mode change would otherwise land as if it had been taken in the new mode.
                    if ((self._watch or {}).get('mode') or '') == 'booted':
                        self._power = snapshot
            time.sleep(self.POWER_SECONDS)

    def power_read(self):
        """One reading on demand, for the refresh button. Never raises, never guesses a mode."""
        mode = (self._watch or {}).get('mode') or ''
        with self._lock:
            busy = self._busy
            held = dict(self._power) if self._power else None
        if busy or mode != 'booted':
            # Nothing is spawned where the relay does not exist: the card already has the last
            # reading with its moment, and a second attempt would only fail more slowly.
            return held
        snapshot = power.read(self._paths['engine'], mode='booted')
        with self._lock:
            self._power = snapshot
        return snapshot

    def check_parts(self):
        """The check-parts screen: a status per part with the Note that explains it, and the raw strings."""
        root = self._paths['engine']
        try:
            udid = x.normal_id(root)
            history = x.parts.History(c.DATA / 'parts-history.json')
            record = checkparts.record(root, history=history.get(udid))
            # What this phone reports now is stored under the same part names the parts screen
            # uses, so a later visit on this bench has a date to compare against.
            serials = {}
            for row in record['rows']:
                if row['state'] == 'read' and row['part'] in checkparts.MG_KEY:
                    serials[checkparts.MG_KEY[row['part']]] = row['value']
            if serials:
                history.record(udid, serials)
            entry = history.get(udid) or {}
            return {'ok': True, 'rows': record['rows'], 'raw': record['raw'],
                    'seen': entry.get('seen') or ''}
        except Exception as error:  # noqa: BLE001 - the screen names the fault instead of emptying
            return {'ok': False, 'error': str(error)[:300], 'rows': [], 'raw': []}

    def details_page(self):
        """Every field the reference dialog shows, on one page, each with a value or a reason.

        One gather for one screen: the identity from the same lockdown answer the card uses,
        the battery counters from the gauge, the part serials from the nodes the parts page
        already reads. Every source is optional and a source that fails leaves its rows with
        their own reason rather than emptying the page.
        """
        root = self._paths.get('engine') or ''
        with self._lock:
            cached = dict(self._device_details or {})
        # The mode gate, before anything is asked of the phone: in Recovery or DFU there is no
        # lockdown to answer a single row of this page, and asking would spawn ideviceinfo
        # against a phone that cannot answer it. Every row keeps its place and says the mode it
        # needs, which is a different sentence from "the phone did not report this".
        mode = str((self._watch or {}).get('mode') or '')
        if mode and mode != 'booted':
            return details.build(fields={}, mode=mode)
        fields = dict(cached.get('fields') or {})
        udid = cached.get('udid') or ''
        battery = {}
        parts = {}
        nodes = {}
        chip = cached.get('chip') or ''
        try:
            if not fields:
                read = x.device_details(root)
                fields = dict(read.get('fields') or {})
                udid = read.get('udid') or ''
                row = devicetable.by_product(fields.get('product', ''))
                named = (devicetable.chip_name(row.get('chip', '')) if row else None) or {}
                chip = named.get('name', '') or ''
        except Exception as error:  # noqa: BLE001 - the page states the fault per row
            self._write(str(error)[:200], 'warn')
        try:
            answer = gauge.read(root)
            battery = battery_brief(root)
            battery['cycle_source'] = ((answer or {}).get('keys') or {}).get('cycle_count', '')
        except Exception:  # noqa: BLE001 - no battery answer is a state, not a page failure
            battery = {}
        # The entries behind the rows this page used to point at: the NAND's cell width, the
        # Wi-Fi controller, and the component serials the camera, sensor and touch entries
        # publish. Each entry is read once and every row that needs it reads the same answer;
        # a row that read nothing names the entries that were asked.
        try:
            nodes = nodefields.read(root)
        except Exception as error:  # noqa: BLE001 - a probe that fails leaves its rows refused
            nodes = {}
            self._write(str(error)[:200], 'warn')
        # The entries this page actually read, so the registry file it can write carries the
        # camera node that answered on this model rather than a list of names guessed here.
        self._ioreg_nodes = sorted({str((answer or {}).get('source') or '').split('/')[0]
                                    for answer in (nodes or {}).values()} - {''})
        try:
            display = iornodes.display(root)
            parts['display'] = ((display or {}).get('values') or {}).get('panel', '')
        except Exception:  # noqa: BLE001
            pass
        parts['battery'] = battery.get('battery_serial') or ''
        if not parts.get('board'):
            cached_board = ''
            try:
                cached_board = x.lockdown_value(root, 'com.apple.mobile.lockdown_cache', 'MLBSerialNumber')
            except Exception:  # noqa: BLE001
                cached_board = ''
            if re.fullmatch(r'[A-Z0-9]{8,20}', cached_board or ''):
                parts['board'] = cached_board
        # Management, read the same way: three lockdown domains, and a row that says where the
        # answer lives when the phone does not carry it. Detection only - nothing here changes
        # the phone.
        try:
            management = mdm.read(root, udid)
        except Exception as error:  # noqa: BLE001 - a failed read leaves its rows refused
            management = {}
            self._write(str(error)[:200], 'warn')
        # The تليفوني record, so the strip above the groups can show the answer a technician
        # typed beside the management verdict. Same read the card below takes.
        try:
            egypt = self._egypt()
        except Exception as error:  # noqa: BLE001 - a failed record leaves its cell with none
            egypt = {}
            self._write(str(error)[:200], 'warn')
        return details.build(fields=fields, model_name=cached.get('model_name') or devicenames.marketing_name(fields.get('product', '')),
                             chip=chip, battery=battery, parts=parts, udid=udid, nodes=nodes,
                             mdm=management, egypt=egypt)

    def egypt_card(self):
        """The registration card for the phone on the bench.

        It is the same read the details page takes, plus one file on this computer: the
        answer a technician typed, and the IMEIs the phone carried when he typed it. No
        service is asked anything, because there is no service to ask.
        """
        return self._egypt()

    def egypt_set_status(self, status):
        """Store the answer the technician gave, and return the card that shows it."""
        return self._egypt(action=str(status or ''))

    def egypt_acknowledge(self):
        """Accept the IMEI the phone reports now as the number this record is about."""
        return self._egypt(action='acknowledge')

    def bench_card(self):
        """The bench checklist for the phone on the cable, with the answers kept so far."""
        return self._bench()

    def bench_set(self, item, status):
        """Keep the answer the technician pressed on one row, and return the card."""
        return self._bench(action='set:%s:%s' % (str(item or ''), str(status or '')))

    def bench_reset(self):
        """Clear this phone's answers. A record that is wrong is cleared, not edited."""
        return self._bench(action='reset')

    def _bench(self, action=None):
        """The checklist, after an action the technician pressed, or as it stands.

        The chip is what picks the route: A5 to A13 reach Diags, A14 and newer have Apple's
        own suite on the phone. An unread chip chooses neither and the card says so.
        """
        root = self._paths.get('engine') or ''
        with self._lock:
            cached = dict(self._device_details or {})
        fields = dict(cached.get('fields') or {})
        chip = cached.get('chip') or ''
        if not fields:
            try:
                read = x.device_details(root)
                fields = dict(read.get('fields') or {})
                row = devicetable.by_product(fields.get('product', ''))
                named = (devicetable.chip_name(row.get('chip', '')) if row else None) or {}
                chip = named.get('name', '') or ''
            except Exception as error:  # noqa: BLE001 - the card states the fault per row
                self._write(str(error)[:200], 'warn')
        fields['chip'] = chip
        return benchrecord.card(fields=fields, path=c.DATA / benchrecord.FILENAME,
                                action=action)

    def apple_diagnostics(self, serial=''):
        """Apple's own diagnostics session for the phone on the cable, and what was recorded.

        `serial` is what the technician typed or corrected on the page. Empty means the phone on
        the cable is asked, and the card says so when nothing answered.
        """
        return self._apple_diagnostics(serial=serial)

    def apple_diagnostics_set(self, serial, item, status):
        """Keep the answer the technician read on Apple's page for one test."""
        return self._apple_diagnostics(action='set:%s:%s' % (str(item or ''), str(status or '')),
                                       serial=serial)

    def apple_diagnostics_reset(self, serial=''):
        """Clear this phone's answers. A record that is wrong is cleared, not edited."""
        return self._apple_diagnostics(action='reset', serial=serial)

    def nand_identity(self):
        """What the phone on the cable says about its own NAND: vendor, model, firmware, serial.

        Read only, and only from the phone's own IORegistry entry. A field it does not publish
        stays empty on the card, with the keys it does publish kept beside it so the next build
        can ask for the right names instead of guessing them.
        """
        root = self._paths.get('engine') or ''
        try:
            return nandidentity.read(root)
        except Exception as error:  # noqa: BLE001 - a read that failed is a state, not a crash
            # The bare sentence, never one composed around the exception: `_write` turns a
            # catalogue sentence back into its key and its values, so the console reads it in
            # whatever language is on screen. Composing text around it froze the language the
            # error happened to be raised in, and an Arabic sentence then appeared on a Russian
            # page.
            self._write(str(error)[:160], 'warn')
            return {'state': 'failed', 'node': '', 'rows': [], 'missing': [], 'seen': [],
                    'tried': list(nandidentity.NODES),
                    'note': self._tr('Прочитать запись накопителя не удалось.')}

    def panic_rank(self):
        """What the open report is consistent with, ranked against the phone on the bench.

        Read-only and honest about its inputs: the report's own words, the reference row for the
        code, and this phone's free space, battery and iOS version. A report from another phone
        is named as such and the phone's readings are not used as evidence about it.
        """
        with self._lock:
            reader = dict(self._panic_reader or {})
        return panicrank.rank(reader, self._panic_context())

    def _panic_context(self):
        """The phone-side facts the ranking may use, each left empty when it was not read."""
        root = self._paths.get('engine') or ''
        with self._lock:
            fields = dict((self._device_details or {}).get('fields') or {})
        context = {'product': fields.get('product') or '', 'os_version': fields.get('version') or '',
                   'disk_text': '', 'gauge': {}}
        if not fields:
            return context
        try:
            context['disk_text'] = (matrix_readings.read(root) or {}).get('disk') or ''
        except Exception as error:  # noqa: BLE001 - no reading is a state the card can show
            self._write(str(error)[:160], 'warn')
        try:
            context['gauge'] = gauge.read(root) or {}
        except Exception as error:  # noqa: BLE001
            self._write(str(error)[:160], 'warn')
        return context

    def apple_diagnostics_open(self, serial=''):
        """Open Apple's session page inside the program, and record that it was opened.

        The window is the program's own WebView2 window, the same runtime that draws this page,
        so the technician works in one place instead of switching to a browser. When this
        machine has no runtime to draw a second window with, the page goes to the default
        browser and the card says why in one line: the session is Apple's either way, and
        nothing here starts a test or reads Apple's result.
        """
        url = applediag.CONSOLE_URL
        why = ''
        mode = ''
        if runtime_missing():
            why = self._tr('нет Microsoft Edge WebView2 Runtime')
        else:
            try:
                import webview
                webview.create_window('HD Recovery — Apple diagnostics', url, width=1180, height=880)
                mode = 'embedded'
            except Exception as error:  # noqa: BLE001 - a window that will not open is a fallback
                why = str(error)[:120]
                self._write('apple session window: %r' % (error,), 'warn')
        if mode == 'embedded':
            card = self._apple_diagnostics(action='opened', serial=serial)
            return {'ok': True, 'mode': mode, 'url': url, 'card': card,
                    'line': self._tr(applediag.SESSION_EMBEDDED)}
        try:
            opened = webbrowser.open(url)
        except Exception as error:  # noqa: BLE001 - the card says the browser did not open
            return {'ok': False, 'url': url, 'card': self._apple_diagnostics(serial=serial),
                    'error': str(error)[:200]}
        card = self._apple_diagnostics(action='opened', serial=serial) if opened else \
            self._apple_diagnostics(serial=serial)
        return {'ok': bool(opened), 'mode': 'browser', 'why': why, 'url': url, 'card': card,
                'line': self._tr(applediag.SESSION_BROWSER).replace(
                    '{why}', why or self._tr('окно недоступно'))}

    def apple_diagnostics_mode(self, serial=''):
        """The technician's word that diagnostics mode came up: the program cannot see it."""
        return {'ok': True, 'card': self._apple_diagnostics(action='mode', serial=serial)}

    def apple_diagnostics_pdf(self, serial=''):
        """Keep the PDF the technician saved from Apple's page, beside this phone's record."""
        if self._busy:
            return {'ok': False, 'error': self._tr('Дождитесь завершения операции.')}
        path = self._dialog('pdf')
        if not path:
            return {'ok': False, 'error': self._tr('Файл не выбран: ничего не изменилось.')}
        stored = applediag.attach_pdf(Path(self._apple_store()), str(serial or ''), path,
                                      folder=Path(c.DATA) / 'apple-diagnostics' / applediag._safe(serial))
        card = self._apple_diagnostics(serial=serial)
        if not stored:
            return {'ok': False, 'card': card,
                    'error': self._tr('Серийный номер не прочитан: PDF не к чему приложить.')}
        return {'ok': True, 'path': stored, 'card': card}

    def _apple_store(self):
        return Path(c.DATA) / applediag.FILENAME

    def _apple_diagnostics(self, action=None, serial=''):
        """The card, after an action the technician pressed, or as it stands.

        The route is decided by the model Apple ships, not by the chip: an iPhone SE (3rd
        generation) carries the A15 of an iPhone 13 and still takes the browser session.
        """
        root = self._paths.get('engine') or ''
        with self._lock:
            cached = dict(self._device_details or {})
        fields = dict(cached.get('fields') or {})
        if not fields:
            try:
                read = x.device_details(root)
                fields = dict(read.get('fields') or {})
            except Exception as error:  # noqa: BLE001 - the card states the fault per row
                self._write(str(error)[:200], 'warn')
        fields['model'] = devicenames.marketing_name(fields.get('product', '')) or ''
        if str(serial or '').strip():
            fields['serial'] = str(serial).strip()
        return applediag.card(fields=fields, path=c.DATA / applediag.FILENAME, action=action)

    def egypt_open_telephony(self):
        """Open NTRA's «تليفوني» in the default browser. The program never queries it."""
        try:
            opened = webbrowser.open(egyptreg.URL)
        except Exception as error:  # noqa: BLE001 - the card says the browser did not open
            return {'ok': False, 'url': egyptreg.URL, 'error': str(error)[:200]}
        return {'ok': bool(opened), 'url': egyptreg.URL}

    def _egypt(self, action=None):
        """The card, after an action the technician pressed, or as it stands."""
        root = self._paths.get('engine') or ''
        with self._lock:
            cached = dict(self._device_details or {})
        fields = dict(cached.get('fields') or {})
        model = cached.get('model_name') or ''
        if not fields:
            try:
                read = x.device_details(root)
                fields = dict(read.get('fields') or {})
                model = devicenames.marketing_name(fields.get('product', '')) or ''
            except Exception as error:  # noqa: BLE001 - the card states the fault per row
                self._write(str(error)[:200], 'warn')
        return egyptreg.card(fields=fields, model=model, path=c.DATA / egyptreg.FILENAME,
                             action=action)

    def models_list(self):
        """The kit's supported-models list, as the pick-list shows it.

        A tier one row can be chosen; a tier two row is shown and cannot; anything not in the list
        is absent. No file and no rows: the card says the list is not installed.
        """
        try:
            result = models.load_any(c.DATA)
            with self._lock:
                self._models = result
            return result
        except Exception as error:  # noqa: BLE001 - the card names the fault instead of emptying
            return {'ok': False, 'error': str(error)[:300], 'models': []}

    def model_select(self, key):
        """One choice from the list: the row it names, or why it cannot be chosen."""
        try:
            with self._lock:
                result = self._models
            if not result:
                result = models.load_any(c.DATA)
            choice = models.choose(result, str(key or '').strip())
            if choice.get('ok'):
                with self._lock:
                    self._models = result
                    self._model = choice['model']
            return choice
        except Exception as error:  # noqa: BLE001 - the card names the fault instead of emptying
            return {'ok': False, 'error': str(error)[:300]}

    def _schematic_store(self):
        return schematic.Store(c.DATA / 'schematic-points.json')

    def schematic_load(self):
        """The board pane: the user's own schematic and the positions it has for the parts.

        Nothing is drawn here and no position is guessed. A marker appears only where a position was
        clicked on this exact picture (or came from a JSON beside it); a part with no position keeps
        its row and says so.
        """
        try:
            path = self._dialog('schematic')
            if not path:
                return {'ok': False, 'error': 'cancelled'}
            result = schematic.load(path, store=self._schematic_store())
            if result.get('ok'):
                with self._lock:
                    self._schematic = result
            return result
        except Exception as error:  # noqa: BLE001 - the pane names the fault instead of emptying
            return {'ok': False, 'error': str(error)[:300]}

    def schematic_place(self, part, x, y):
        """One click on the picture: the position of one part, stored for the next run.

        A click outside the picture, or a name that has no row, stores nothing and says so.
        """
        try:
            with self._lock:
                current = self._schematic
            if not current or not current.get('ok'):
                return {'ok': False, 'error': 'no-schematic'}
            if part not in schematic.PARTS:
                return {'ok': False, 'error': 'unknown-part'}
            spot = schematic.point(x, y)
            if spot is None:
                return {'ok': False, 'error': 'not-a-point'}
            points = self._schematic_store().put(current['key'], part, spot[0], spot[1])
            if points is None:
                return {'ok': False, 'error': 'not-saved'}
            with self._lock:
                current['points'] = points
                current['source'] = 'clicked'
                self._schematic = current
            return {'ok': True, 'points': points, 'source': 'clicked'}
        except Exception as error:  # noqa: BLE001 - the pane names the fault instead of emptying
            return {'ok': False, 'error': str(error)[:300]}

    def schematic_clear(self):
        """Forget the clicked positions for the loaded picture, so it can be marked again."""
        try:
            with self._lock:
                current = self._schematic
            if not current or not current.get('ok'):
                return {'ok': False, 'error': 'no-schematic'}
            points = self._schematic_store().clear(current['key'])
            if points is None:
                return {'ok': False, 'error': 'not-saved'}
            with self._lock:
                current['points'] = points
                current['source'] = 'clicked'
                self._schematic = current
            return {'ok': True, 'points': points, 'source': 'clicked'}
        except Exception as error:  # noqa: BLE001 - the pane names the fault instead of emptying
            return {'ok': False, 'error': str(error)[:300]}

    def schematic_state(self):
        """The schematic already loaded, so the pane survives a redraw of its page."""
        with self._lock:
            return self._schematic or {'ok': False, 'error': 'none'}

    def storage_record(self):
        """The storage card: the two real numbers, the raw NAND group, and the absences."""
        try:
            return storagerecord.record(self._paths['engine'])
        except Exception as error:  # noqa: BLE001 - the card names the fault instead of emptying
            return {'fields': [], 'nodes': {}, 'error': str(error)[:300]}

    def soc_record(self):
        """The SoC card: identity and build from the device card's own read, and the rest said out loud."""
        try:
            with self._lock:
                fields = dict((self._device_details or {}).get('fields') or {})
            return socrecord.record(fields)
        except Exception as error:  # noqa: BLE001 - the card names the fault instead of emptying
            return {'fields': [], 'nodes': {}, 'error': str(error)[:300]}

    def sensors_record(self):
        """The sensors and buttons card: two presence reads, three honest absences."""
        try:
            return sensorsrecord.record(self._paths['engine'])
        except Exception as error:  # noqa: BLE001 - the card names the fault instead of emptying
            return {'fields': [], 'nodes': {}, 'error': str(error)[:300]}

    def radios_record(self):
        """The radios card: five rows read from the phone, two no PC can measure."""
        try:
            return radiosrecord.record(self._paths['engine'])
        except Exception as error:  # noqa: BLE001 - the card names the fault instead of emptying
            return {'fields': [], 'nodes': {}, 'error': str(error)[:300]}

    def wallpaper_card(self):
        """The connected phone's own wallpaper, or nothing at all.

        Nothing here is said on the card: it either has the picture or it keeps the outline it
        always had. The reason goes to the log, once per change, which is where an explanation
        belongs. The answer is cached per phone so a repaint does not ask the phone again, and
        a phone that is not in normal mode is not asked at all.
        """
        with self._lock:
            root = self._paths['engine']
            cached = self._wallpaper
        if cached and cached.get('state') == 'ok':
            return {'state': 'ok', 'file': cached['file'], 'bytes': cached.get('bytes', 0)}
        try:
            udid = x.normal_id(root)
        except Exception:  # noqa: BLE001 - no phone in normal mode is not a fault to report
            return {'state': 'none'}
        card = wallpaper.card(root, udid, c.DATA)
        reason = card.get('reason') or ''
        with self._lock:
            changed = reason != self._wallpaper_reason
            self._wallpaper_reason = reason
            if card.get('state') == 'ok':
                self._wallpaper = card
        if card.get('state') != 'ok':
            key = wallpaper.REASONS.get(reason)
            if key and changed:
                self._write(key, 'info' if reason in ('no-tool', 'no-device') else 'warn')
            return {'state': 'none'}
        return {'state': 'ok', 'file': card['file'], 'bytes': card.get('bytes', 0)}

    def wallpaper_missing(self, reason=''):
        """The page could not load the picture the card handed it: one line, in the log.

        The card itself stays quiet on purpose, but a technician whose wallpaper never appears
        needs one sentence that says the program tried and the page refused. The page's own
        onerror calls this with the source it was given, so the line names what the browser
        was asked for: 'file:' for the picture on this computer, 'data:' for an inlined one.
        """
        self._write(self._tr('Обои не показаны: страница отказалась загрузить картинку ({reason}).',
                             reason=str(reason or '')[:40]), 'warn')
        return {'ok': True}

    def arduino_ports(self):
        """The COM ports this machine has, and the five models the sketch knows.

        Nothing is opened here: the list is read from Windows, so a port that is in use
        elsewhere still appears and the failure comes when it is opened, with its own reason.
        """
        return {'ports': arduino_a5.ports(), 'models': arduino_a5.models(),
                'boards': picoboard.boards() + picom8.boards(), 'chips': arduino_a5.chips(),
                'chip': arduino_a5.DEFAULT_CHIP, 'baud': arduino_a5.BAUD,
                'picom8': picom8.info()}

    def arduino_start(self, port, model, board='arduino', chip='a5'):
        """Open the port and follow whichever rig is on it: the sketch, or a Pico running usbliter8.

        The chip is checked before anything opens. The sketch pwns A5 only, so a run started for
        A12, A12X, A12Z or A13 on this board would send a model name the sketch matches against
        nothing and print nothing back; it is refused here with the reason, in the chip's own
        sentence, rather than starting a silence. A Pico is left alone: its firmware does its own
        work, and the page's chip line already names the board and image each chip needs.
        """
        port = str(port or '').strip()
        model = str(model or '').strip()
        board = str(board or 'arduino').strip()
        chosen = arduino_a5.chip(chip)
        pico = board != 'arduino'
        with self._lock:
            if board == picom8.BOARD:
                # This rig has no port to open: the firmware is the phone's USB host and the
                # computer only powers it. Starting it means arming the steps and checking the two
                # things the page can check - the chip and the model - not opening anything.
                if not chosen['sketch']:
                    return {'ok': False, 'error': self._tr(
                        'picom8 делает pwn только для A5: checkm8 заканчивается на A11.')}
                if model not in arduino_a5.BY_KEY:
                    return {'ok': False, 'error': self._tr('Выберите модель телефона.')}
                plan = picom8.plan(model)
                self._arduino_stop = False
                self._arduino = {'state': 'armed', 'board': picom8.BOARD, 'port': '',
                                 'model': model, 'chip': chosen['key'], 'steps': [], 'log': [],
                                 'verdict': '', 'sent': '', 'plan': plan}
                return {'ok': True}
            if not port:
                return {'ok': False, 'error': self._tr('Выберите COM-порт.')}
            if pico and board not in picoboard.BY_KEY:
                return {'ok': False, 'error': self._tr('Выберите плату.')}
            if not pico and not chosen['sketch']:
                return {'ok': False, 'error': self._tr(
                    'Этот скетч не делает pwn для {chip}: checkm8 заканчивается на A11. Для этого чипа на этой странице: плата Pico 2 на RP2350 с usbliter8.',
                    chip=chosen['label'])}
            if not pico and model not in arduino_a5.BY_KEY:
                return {'ok': False, 'error': self._tr('Выберите модель телефона.')}
            if self._arduino and self._arduino.get('state') == 'running':
                return {'ok': False, 'error': self._tr('Проверка уже идёт: дождитесь её конца.')}
            self._arduino_stop = False
            self._arduino = {'state': 'running', 'port': port, 'model': model,
                             'chip': chosen['key'], 'steps': [],
                             'log': [], 'verdict': '', 'sent': ''}
        import threading
        if pico:
            self._arduino['board'] = board
            threading.Thread(target=self._pico_worker, args=(port, board), daemon=True).start()
        else:
            threading.Thread(target=self._arduino_worker, args=(port, model), daemon=True).start()
        return {'ok': True}

    def _pico_worker(self, port, board):
        """Follow a Pico running usbliter8. Nothing is written to that board."""
        def emit(kind, payload):
            with self._lock:
                if not self._arduino:
                    return
                if kind == 'step':
                    self._arduino['steps'].append(payload)
                elif kind == 'line':
                    log = self._arduino['log']
                    log.append(payload.get('text', ''))
                    if len(log) > 400:
                        del log[:100]
        try:
            result = picoboard.run(port, board, on_event=emit,
                                   should_stop=lambda: bool(self._arduino_stop))
        except Exception as error:  # noqa: BLE001 - the page shows the sentence, not a trace
            result = {'ok': False, 'verdict': 'error', 'error': str(error)[:300],
                      'steps': [], 'details': []}
        with self._lock:
            if self._arduino:
                self._arduino['state'] = 'done' if result.get('ok') else 'failed'
                self._arduino['verdict'] = result.get('verdict', '')
                self._arduino['details'] = result.get('details') or []
                self._arduino['pico'] = True

    def _arduino_worker(self, port, model):
        def emit(kind, payload):
            with self._lock:
                if not self._arduino:
                    return
                if kind == 'step':
                    self._arduino['steps'].append(payload)
                elif kind == 'line':
                    log = self._arduino['log']
                    log.append(payload.get('text', ''))
                    if len(log) > 400:
                        del log[:100]
                elif kind == 'sent':
                    self._arduino['sent'] = payload.get('bytes', '')
        result = arduino_a5.run(port, model, on_event=emit,
                                should_stop=lambda: self._arduino_stop)
        with self._lock:
            if not self._arduino:
                return
            self._arduino.update({'state': 'done' if result.get('ok') else 'failed',
                                  'verdict': result.get('verdict', ''),
                                  'steps': result.get('steps') or [],
                                  'details': result.get('details') or [],
                                  'cpid': result.get('cpid', '')})

    def arduino_state(self):
        with self._lock:
            if not self._arduino:
                return {'state': 'idle', 'steps': [], 'log': [], 'verdict': ''}
            return {**self._arduino, 'steps': list(self._arduino['steps']),
                    'log': list(self._arduino['log'])}

    def arduino_cancel(self):
        """Ask the run to stop. The port is closed by the worker, not here.

        An armed picom8 run has nothing running: stopping it just clears the steps, because the
        board works on its own once it is flashed.
        """
        with self._lock:
            self._arduino_stop = True
            if self._arduino and self._arduino.get('state') == 'armed':
                self._arduino = None
        return {'ok': True}

    # ---- Purple mode: the upload this program drives, and the pwn it never runs ----

    def purple_state(self):
        """The page's whole state: the folder, the boards, the phone and the run.

        A board with no image in the folder is a row with a sentence, not a missing row: the
        absence is what the technician needs to see. With no folder chosen there are no rows
        at all, because a table of boards that all say "no image" would read as a fault.
        """
        with self._lock:
            folder = self._purple['folder']
            scan = self._purple['scan'] or {}
            run = dict(self._purple['run']) if self._purple['run'] else None
            if run:
                run['steps'] = [dict(step) for step in run.get('steps') or []]
            device = dict(self._purple['device']) if self._purple['device'] else None
            row = self._purple_board(self._purple['selected'])
            return {'folder': folder, 'files': scan.get('files', 0),
                    'payloads': len(scan.get('payloads') or {}),
                    'unmatched': list(scan.get('unmatched') or []),
                    'boards': self._purple_rows(), 'selected': self._purple['selected'],
                    'device': device, 'run': run,
                    'ipsw': dict(self._purple['ipsw_info']) if self._purple['ipsw_info'] else None,
                    'ipsw_path': self._purple['ipsw'],
                    'fallback': bool(self._purple.get('fallback', True)),
                    'devices': purple.devices(self._purple_rows()),
                    'exit': (dict(self._purple['exit'], steps=[dict(step) for step in self._purple['exit'].get('steps') or []])
                             if self._purple.get('exit') else None),
                    'manual': self._purple_manual(),
                    'record': self._purple_record(),
                    'generation': self._purple_generation_cached(
                        row, (self._purple_choice_cached(row) or {}).get('path') or self._purple['ipsw']),
                    'ipsw_choice': self._purple_choice_cached(row)}

    def _purple_rows(self):
        with self._lock:
            folder = self._purple['folder']
            scan = self._purple['scan']
            device = dict(self._purple['device']) if self._purple['device'] else {}
            selected = self._purple['selected']
        if not folder:
            return []
        rows = purple.table(folder, scan, allow_fallback=bool(self._purple.get('fallback', True)))
        board = str(device.get('board') or '').lower() if device.get('ok') else ''
        for row in rows:
            token = str(row.get('token') or '').lower()
            row['selected'] = row['board'] == selected
            row['connected'] = bool(board) and (board == row['board'] or (token and board.startswith(token)))
            row['chip_text'] = ' · '.join(part for part in (row.get('chip_name'), row.get('chip')) if part)
            row['stage1'] = ''
            row['stage2'] = ''
            files = row.get('files') or {}
            info = self._purple.get('ipsw_info') or {}
            covered = set((info.get('members') or {}).keys()) if info.get('ok') and info.get('board') == row['board'] else set()
            if row['selected']:
                if 'ibss' in covered and not files.get('ibss'):
                    row['stage1'] = 'ipsw'
                if 'stage2' in covered and not files.get('stage2'):
                    row['stage2'] = 'ipsw'
            if row.get('diag_why'):
                row['status_fields'] = {'source': row['diag_from'],
                                        'why': self._tr(purple.WHY_TEXT.get(row['diag_why'], row['diag_why']))}
            missing = (row.get('status_fields') or {}).get('missing', '')
            if row['selected'] and (row['stage1'] or row['stage2']) and files.get('diag'):
                from_ipsw = [label for label, kind in (('iBSS', 'ibss'), ('iBEC', 'stage2'))
                             if row[kind if kind == 'stage2' else 'stage1'] == 'ipsw']
                row['status_key'] = 'В папке нет: {missing}. Из IPSW будут взяты: {from}.'
                row['status_fields'] = {'missing': missing, 'from': ', '.join(from_ipsw)}
        return rows

    def _purple_board(self, key=None):
        key = str(key or '').lower()
        for row in self._purple_rows():
            if row['board'] == key:
                return row
        return None

    def _purple_check_ipsw(self, board):
        """Ask the chosen IPSW for this board's iBSS and keep the answer, so the page can say it."""
        with self._lock:
            path = self._purple['ipsw']
        if not path:
            with self._lock:
                self._purple['ipsw_info'] = None
            return None
        found = purple.ipsw_images(path, board)
        info = {'path': path, 'board': str(board or '').lower(), **{key: value for key, value in found.items() if key != 'path'}}
        with self._lock:
            self._purple['ipsw_info'] = info
        return info

    def _purple_ipsws_path(self):
        return c.DATA / 'purple-ipsws.json'

    def _purple_ipsws(self):
        """The IPSWs this program has been pointed at. A borrowed diag needs the oldest of them."""
        try:
            data = json.loads(self._purple_ipsws_path().read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return []
        return [str(item) for item in data if isinstance(item, str)] if isinstance(data, list) else []

    def _purple_ipsws_add(self, path):
        paths = self._purple_ipsws()
        if path and str(path) not in paths:
            paths.append(str(path))
        try:
            self._purple_ipsws_path().parent.mkdir(parents=True, exist_ok=True)
            self._purple_ipsws_path().write_text(json.dumps(paths, ensure_ascii=False, indent=1),
                                                 encoding='utf-8')
        except OSError:
            pass

    def purple_ipsw(self):
        """Pick the IPSW stage 1 comes from when the folder has none for this board."""
        with self._lock:
            if self._busy:
                return {'ok': False, 'error': self._tr('Дождитесь завершения операции.')}
        path = self._dialog('ipsw')
        if not path:
            return {'ok': False}
        with self._lock:
            self._purple['ipsw'] = path
            board = self._purple['selected']
        info = self._purple_check_ipsw(board)
        if not info or not info.get('ok'):
            return {'ok': False, 'reason': (info or {}).get('reason', 'not-an-ipsw')}
        self._purple_ipsws_add(path)
        return {'ok': True, 'version': info.get('version', ''), 'build': info.get('build', '')}

    def purple_open(self):
        """The page was opened: read the folder he used last, once, and no phone is touched."""
        with self._lock:
            if self._purple['folder'] or self._busy:
                return {'ok': True}
        saved = load_preferences().get('purple_folder')
        if not saved:
            return {'ok': True}
        scan = purple.scan(saved)
        if not scan.get('ok'):
            return {'ok': False, 'reason': 'no-folder'}
        with self._lock:
            self._purple['folder'] = scan['folder']
            self._purple['scan'] = scan
            rows = purple.table(scan['folder'], scan)
            complete = [row for row in rows if row['complete']]
            self._purple['selected'] = complete[0]['board'] if complete else ''
        return {'ok': True}

    def purple_folder(self):
        """Pick the folder the images live in. Nothing is copied out of it or into it."""
        with self._lock:
            if self._busy:
                return {'ok': False, 'error': self._tr('Дождитесь завершения операции.')}
        path = self._dialog('purplefolder')
        if not path:
            return {'ok': False}
        scan = purple.scan(path)
        if not scan.get('ok'):
            return {'ok': False, 'error': self._tr('Выбранная папка не читается.')}
        with self._lock:
            self._purple['folder'] = scan['folder']
            self._purple['scan'] = scan
            self._purple['run'] = None
            device = self._purple.get('device') or {}
            board = str(device.get('board') or '').lower() if device.get('ok') else ''
            rows = purple.table(scan['folder'], scan)
            chosen = ''
            for row in rows:
                token = str(row.get('token') or '').lower()
                if board and (board == row['board'] or (token and board.startswith(token))):
                    chosen = row['board']
                    break
            if not chosen:
                complete = [row for row in rows if row['complete']]
                chosen = complete[0]['board'] if complete else ''
            self._purple['selected'] = chosen
        try:
            save_preferences({'purple_folder': scan['folder']})
        except OSError:
            pass
        return {'ok': True, 'folder': scan['folder'], 'files': scan['files'],
                'boards': len(rows)}

    def _purple_record_path(self):
        return c.DATA / 'purple-bootargs.json'

    def _purple_record(self):
        """What this program wrote into NVRAM, kept on disk so a later run can undo it.

        irecovery cannot read boot-args back, so the record is the only way exit knows whether
        it may clear them. A record for another ECID is not this phone's and is not used.
        """
        try:
            data = json.loads(self._purple_record_path().read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {'set': False, 'ecid': '', 'board': ''}
        if not isinstance(data, dict):
            return {'set': False, 'ecid': '', 'board': ''}
        return {'set': bool(data.get('ecid')), 'ecid': str(data.get('ecid') or ''),
                'board': str(data.get('board') or ''), 'at': str(data.get('at') or '')}

    def _purple_record_write(self, ecid, board):
        try:
            path = self._purple_record_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({'ecid': str(ecid or ''), 'board': str(board or ''),
                                        'at': datetime.now(timezone.utc).isoformat()}),
                            encoding='utf-8')
        except OSError:
            pass

    def _purple_record_clear(self):
        try:
            self._purple_record_path().unlink()
        except OSError:
            pass

    def _purple_manual(self):
        with self._lock:
            row = self._purple_board(self._purple['selected'])
        return purple.manual_exit(row['board'], row.get('chip', '')) if row else ''

    def purple_exit(self):
        """Out of purple mode: clear what this program set, restore auto-boot, reboot, and say
        what the phone answered. It reads the phone rather than trusting the last run."""
        with self._lock:
            if self._busy:
                return {'ok': False, 'error': self._tr('Дождитесь завершения операции.')}
            if self._purple.get('exit') and self._purple['exit'].get('state') == 'running':
                return {'ok': False, 'error': self._tr('Выход уже идёт: дождитесь его конца.')}
            row = self._purple_board(self._purple['selected'])
            self._purple['exit'] = {'state': 'running', 'steps': [], 'reason': '',
                                    'acknowledged': False, 'manual': ''}
        threading.Thread(target=self._purple_exit_worker, args=(row,), daemon=True).start()
        return {'ok': True}

    def _purple_exit_worker(self, row):
        root = self._paths['engine']

        def emit(kind, data):
            if kind != 'step':
                return
            with self._lock:
                state = self._purple.get('exit')
                if not state:
                    return
                for entry in state['steps']:
                    if entry.get('key') == data.get('key'):
                        entry.update(data)
                        return
                state['steps'].append(dict(data))

        reading = purple.read_device(root)
        with self._lock:
            self._purple['device'] = reading
            if row is None and reading.get('ok'):
                row = self._purple_board(str(reading.get('board') or '').lower())
        manual = purple.manual_exit(row['board'], row.get('chip', '')) if row else ''
        made = purple.exit_plan(reading, self._purple_record(), row)
        if not made['ok']:
            with self._lock:
                state = self._purple.get('exit')
                if state:
                    state.update({'state': 'failed', 'reason': made['reason'], 'manual': manual})
            return
        result = purple.exit_run(root, made['steps'], emit)
        if result.get('ok') and made.get('same_phone'):
            self._purple_record_clear()
        with self._lock:
            state = self._purple.get('exit')
            if state:
                state.update({'state': 'done' if result.get('ok') else 'failed',
                              'reason': result.get('reason', ''),
                              'acknowledged': bool(result.get('acknowledged')),
                              'manual': manual})

    def purple_rescan(self):
        """Read the chosen folder again, for files he added after he chose it."""
        with self._lock:
            if self._busy:
                return {'ok': False, 'error': self._tr('Дождитесь завершения операции.')}
            folder = self._purple['folder']
        if not folder:
            return {'ok': False, 'error': self._tr('Папка не выбрана')}
        scan = purple.scan(folder)
        if not scan.get('ok'):
            return {'ok': False, 'error': self._tr('Выбранная папка не читается.')}
        with self._lock:
            self._purple['scan'] = scan
            rows = purple.table(scan['folder'], scan)
            chosen = self._purple['selected']
            if not any(row['board'] == chosen and row['complete'] for row in rows):
                complete = [row for row in rows if row['complete']]
                self._purple['selected'] = complete[0]['board'] if complete else ''
        return {'ok': True, 'files': scan['files']}

    def purple_read(self):
        """Read the phone in DFU and select the row it reports, when the table has one."""
        with self._lock:
            if self._busy:
                return {'ok': False, 'error': self._tr('Дождитесь завершения операции.')}
            root = self._paths['engine']
        reading = purple.read_device(root)
        with self._lock:
            self._purple['device'] = reading
            if reading.get('ok') and reading.get('board'):
                board = str(reading['board']).lower()
                for row in self._purple_rows():
                    token = str(row.get('token') or '').lower()
                    if board == row['board'] or (token and board.startswith(token)):
                        self._purple['selected'] = row['board']
                        self._purple_check_ipsw(row['board'])
                        break
        return {'ok': bool(reading.get('ok')), 'reason': reading.get('reason', ''),
                'device': reading}

    def purple_set_fallback(self, enabled):
        """Allow or refuse the borrowed diag. Off means the program refuses instead of lending."""
        with self._lock:
            self._purple['fallback'] = bool(enabled)
        return {'ok': True, 'fallback': bool(enabled)}

    def purple_pick_device(self, key):
        """Choose a device by the name a technician uses, and select the board it stands for.

        A device whose board this build's table does not carry is refused with that reason: the
        picker lists it so the answer is "not supported", not a name that quietly does nothing.
        When the phone in DFU is one of the device's boards, that board is the one selected.
        """
        key = str(key or '')
        with self._lock:
            if self._busy:
                return {'ok': False, 'error': self._tr('Дождитесь завершения операции.')}
            rows = self._purple_rows()
            devices = purple.devices(rows)
            device = next((entry for entry in devices if entry['key'] == key), None)
            if not device:
                return {'ok': False, 'error': self._tr('Выберите устройство')}
            if not device['supported']:
                return {'ok': False, 'reason': 'unsupported', 'device': device['name']}
            board = device['board']
            reading = self._purple.get('device') or {}
            if reading.get('ok'):
                seen = str(reading.get('board') or '').lower()
                for name in device['boards']:
                    token = ''
                    for row in rows:
                        if row['board'] == name:
                            token = str(row.get('token') or '').lower()
                    if seen == name or (token and seen.startswith(token)):
                        board = name
                        break
            if not any(row['board'] == board for row in rows):
                return {'ok': False, 'reason': 'unsupported', 'device': device['name']}
            self._purple['selected'] = board
        self._purple_check_ipsw(board)
        return {'ok': True, 'board': board}

    def purple_select(self, key):
        key = str(key or '').lower()
        with self._lock:
            if self._busy:
                return {'ok': False, 'error': self._tr('Дождитесь завершения операции.')}
            if not any(row['board'] == key for row in self._purple_rows()):
                return {'ok': False, 'error': self._tr('Выберите плату в списке.')}
            self._purple['selected'] = key
        self._purple_check_ipsw(key)
        return {'ok': True}

    def purple_start(self, allow_bootargs=True):
        """Start the upload for the selected board, after the refusals that need no USB write.

        The refusals are decided here as well as in the worker, because a button that starts
        and then fails one second later is a worse answer than a button that says why now.
        """
        with self._lock:
            if self._busy:
                return {'ok': False, 'error': self._tr('Дождитесь завершения операции.')}
            if self._purple['run'] and self._purple['run'].get('state') == 'running':
                return {'ok': False, 'error': self._tr('Загрузка уже идёт: дождитесь её конца.')}
            row = self._purple_board(self._purple['selected'])
            if not row:
                return {'ok': False, 'error': self._tr('Выберите плату в списке.')}
            if row.get('kind') == 'raw':
                return {'ok': False, 'error': self._tr('Этот набор грузится через usbliter8ctl, а это приложение его не запускает.')}
            ipsw = self._purple['ipsw']
            self._purple_stop = False
        borrowed_why = ((row.get('files') or {}).get('diag') or {}).get('borrowed_from')
        choice = None
        if borrowed_why:
            # His rule: a borrowed diag comes from an old factory build, so stage 1 and stage 2
            # come from the oldest IPSW available for this board rather than from the folder.
            choice = purple.oldest_ipsw(row['board'], self._purple_ipsws())
            if choice.get('ok'):
                ipsw = choice['path']
            self._write(self._tr(
                'Diag для {board} взят у {source}. Stage 1 и stage 2 — из самого старого IPSW '
                'для этой платы: iOS {version} ({build}).',
                board=row['board'], source=borrowed_why,
                version=choice.get('version', '—') if choice.get('ok') else '—',
                build=choice.get('build', '—') if choice.get('ok') else '—'),
                'warn' if not choice.get('ok') else 'info')
            if not choice.get('ok'):
                self._write(self._tr('IPSW для этой платы нет: stage 1 и stage 2 берутся из папки, '
                                     'поколения не выровнены.'), 'warn')
            else:
                gap = purple.generation_gap(
                    purple.image_generation(((row.get('files') or {}).get('diag') or {}).get('path', '')),
                    purple.ipsw_stage1_generation(choice['path'], row['board']))
                if not gap.get('known'):
                    self._write(self._tr('Поколения не измерены: в одном из образов нет даты.'), 'warn')
                elif gap.get('far'):
                    self._write(self._tr('Поколения далеко друг от друга: между diag и iBSS {years} лет. '
                                         'DeviceTree может не подойти.', years=gap['years']), 'warn')
        # Stage 1 is decided before the thread starts, so a folder without iBSS and an IPSW
        # without this board are answers the page shows at once, not a failed run.
        stage = purple.stage_images(row, ipsw, c.DATA / 'purple',
                                    prefer_ipsw=bool(borrowed_why and choice and choice.get('ok')))
        if not stage['ok']:
            with self._lock:
                self._purple['run'] = {'state': 'failed', 'reason': stage['reason'],
                                       'steps': [], 'board': row['board'],
                                       'detail': {'board': stage.get('board', '')}}
            return {'ok': True, 'stage': stage}
        borrowed = ((row.get('files') or {}).get('diag') or {}).get('borrowed_from')
        if borrowed:
            # Written to the log before the first byte is sent, so a later failure can be read
            # back against the image that was actually borrowed.
            self._write(self._tr('Diag для {board} взят у {source}: {why}.',
                                 board=row['board'], source=borrowed,
                                 why=self._tr(purple.WHY_TEXT.get(
                                     ((row.get('files') or {}).get('diag') or {}).get('borrowed_why', ''),
                                     'та же плата'))), 'warn')
        with self._lock:
            self._purple['run'] = {'state': 'running', 'steps': [], 'reason': '',
                                   'board': row['board'], 'bootargs': bool(allow_bootargs),
                                   'stage': stage.get('source') or {},
                                   'borrowed': borrowed or '',
                                   'ipsw_choice': choice if (choice or {}).get('ok') else None,
                                   'generation': self._purple_generation(row, ipsw, stage)}
        threading.Thread(target=self._purple_worker, args=(row, bool(allow_bootargs), stage),
                         daemon=True).start()
        return {'ok': True, 'stage': stage.get('source')}

    def _purple_generation_cached(self, row, ipsw):
        """Reading an IPSW costs a zip open, and the page polls: one answer is kept per pair."""
        key = '%s|%s' % (row.get('board', '') if row else '', ipsw or '')
        cache = self._purple.get('gen_cache') or {}
        if key in cache:
            return cache[key]
        value = self._purple_generation(row, ipsw) if row else None
        with self._lock:
            self._purple['gen_cache'] = {key: value}
        return value

    def _purple_choice_cached(self, row):
        """Which IPSW a borrowed diag would use, stated before the run as well as during it."""
        if not row or not ((row.get('files') or {}).get('diag') or {}).get('borrowed_from'):
            return None
        paths = tuple(self._purple_ipsws())
        key = 'choice|%s|%s' % (row.get('board', ''), '|'.join(paths))
        cache = self._purple.get('choice_cache') or {}
        if key in cache:
            return cache[key]
        found = purple.oldest_ipsw(row.get('board', ''), list(paths))
        value = found if found.get('ok') else None
        with self._lock:
            self._purple['choice_cache'] = {key: value}
        return value

    def _purple_generation(self, row, ipsw, stage=None):
        """The borrowed diag's build beside the stage 1 that will boot it, and the distance.

        Both numbers are read from the payloads themselves. A payload with no date cannot be
        measured, and the pair is still shown so a hang can be read back against the builds.
        """
        diag = ((row.get('files') or {}).get('diag') or {})
        if not diag.get('borrowed_from'):
            return None
        left = diag.get('generation') or purple.image_generation(diag.get('path', ''))
        right = {}
        if ipsw:
            right = purple.ipsw_stage1_generation(ipsw, row.get('board', ''))
        if not right.get('ok'):
            right = purple.image_generation((((stage or {}).get('files') or {}).get('ibss') or {}).get('path', ''))
        return {'diag': left, 'stage1': right, 'gap': purple.generation_gap(left, right)}

    def _purple_worker(self, row, allow_bootargs, stage):
        root = self._paths['engine']
        wrote = []

        def emit(kind, data):
            if kind != 'step':
                return
            if data.get('key') == 'bootargs' and data.get('state') == 'ok':
                wrote.append(True)
            with self._lock:
                run = self._purple.get('run')
                if not run:
                    return
                for entry in run['steps']:
                    if entry.get('key') == data.get('key'):
                        entry.update(data)
                        return
                run['steps'].append(dict(data))

        reading = purple.read_device(root)
        with self._lock:
            self._purple['device'] = reading
        made = purple.plan(row, reading, allow_bootargs, files=(stage or {}).get('files'))
        if not made['ok']:
            with self._lock:
                run = self._purple.get('run')
                if run:
                    run.update({'state': 'failed', 'reason': made['reason'],
                                'detail': {key: value for key, value in made.items()
                                           if key not in ('ok', 'steps')}})
            return
        for step in made['steps']:
            if step.get('key') == 'ibss':
                step['source'] = (stage or {}).get('source') or {}
        result = purple.run(root, made['steps'], emit, should_stop=lambda: self._purple_stop)
        if wrote:
            self._purple_record_write(reading.get('ecid', ''), row['board'])
        with self._lock:
            run = self._purple.get('run')
            if run:
                reason = result.get('reason', '')
                state = 'cancelled' if reason == 'cancelled' else ('done' if result.get('ok') else 'failed')
                run.update({'state': state, 'reason': reason})

    def purple_cancel(self):
        """Ask the run to stop between steps. A step already sending finishes or times out."""
        with self._lock:
            self._purple_stop = True
        return {'ok': True}

    def diagnostics_start(self):
        """Run the device checks once, in the background, reporting each as it finishes.

        The page shows one row per check and each row fills in when its own check returns, so
        a check that cannot run says so at its own place instead of being hidden behind a bar.
        """
        with self._lock:
            if self._busy:
                return {'ok': False, 'error': self._tr('Идёт операция: дождитесь её завершения.')}
            self._diagnostics = {'state': 'running', 'checks': [], 'total': len(diagnostics.CHECKS)}
        import threading
        threading.Thread(target=self._diagnostics_worker, daemon=True).start()
        return {'ok': True}

    def _diagnostics_worker(self):
        with self._lock:
            details = dict(self._device_details or {})
            fields = dict(details.get('fields') or {})
            panics = list(self._panic_list or [])
        # The reads the rows rest on: single IORegistry entries for the panel and the camera
        # modules, and the battery's own counters. Each one answers for itself, so a phone that
        # does not publish one node still fills the rows the others cover.
        nodes_answer = {}
        for name, reader in (('display', iornodes.display), ('cameras', iornodes.cameras)):
            try:
                nodes_answer[name] = reader(self._paths.get('engine'))
            except Exception as e:  # noqa: BLE001 - no device or no engine is a state, not a crash
                nodes_answer[name] = {'state': 'failed', 'reason': str(e), 'values': {}}
        try:
            gauge_answer = gauge.read(self._paths.get('engine'))
        except Exception as e:  # noqa: BLE001
            gauge_answer = {'state': 'empty', 'reason': str(e), 'values': {}}
        try:
            for row in diagnostics.run_all(fields, panics, nodes_answer, gauge_answer):
                with self._lock:
                    if not self._diagnostics:
                        return
                    self._diagnostics['checks'].append(row)
        finally:
            with self._lock:
                if self._diagnostics:
                    self._diagnostics['state'] = 'done'

    # --- the update that installs itself -------------------------------------------------
    # The verification is the feature: selfupdate refuses before anything is downloaded, and
    # the app never replaces its own running exe. It stages, and the swap happens after exit.

    # Every refusal has a sentence, and the sentence is a catalogue key so the page reads it
    # in the technician's language. The exception text travels beside it as the detail.
    UPDATE_REASONS = {
        'nothing_to_install': 'Сначала проверьте обновления: подтверждённого нового выпуска нет.',
        'no_release': 'Номер выпуска не передан, скачивать нечего.',
        'not_verified': 'Выпуск не прошёл проверку подписи, поэтому файл не скачивался.',
        'no_asset_in_sums': 'В подписанном списке контрольных сумм нет установщика.',
        'download_offline': "Скачивание не дошло до сервера: соединение не открылось или оборвалось. Точная ошибка в строке ниже. Проверьте интернет, прокси или VPN и нажмите кнопку ещё раз: загрузка продолжится с того места, где остановилась.",
        'download_timeout': "Сервер не ответил вовремя, и загрузка остановилась по тайм-ауту. Нажмите кнопку ещё раз: она продолжится с того места, где остановилась.",
        'download_tls': "Соединение не прошло проверку TLS. Так бывает при подмене сертификата, антивирусе с проверкой трафика или прокси. Нажмите кнопку ещё раз или скачайте установщик со страницы релиза.",
        'download_http': "Сервер ответил ошибкой на запрос файла. Код ответа в строке ниже: 404 значит, что файла или выпуска нет, 403 — что доступ закрыт.",
        'download_incomplete': "Файл пришёл не целиком. Нажмите кнопку ещё раз: загрузка продолжится с полученного места.",
        'download_too_large': "Сервер прислал файл больше, чем выпуск может весить. Загрузка остановлена, ничего не записано.",
        'download_disk': "Файл не записался на диск: проверьте свободное место и права на папку обновления. Точная ошибка в строке ниже.",
        'download_failed': 'Скачивание прервалось. Нажмите кнопку ещё раз: загрузка продолжится с того места, где оборвалась. Если так и не выйдет, установщик можно скачать со страницы релиза.',
        'digest_mismatch': 'Скачанный файл не совпал с контрольной суммой из подписанного списка, поэтому он удалён и установлен не будет.',
        'stage_failed': 'Не удалось записать файл обновления на диск.',
        'busy': 'Скачивание обновления уже идёт.',
        'not_staged': 'Подготовленного обновления нет: сначала скачайте и проверьте его.',
        'spawn_failed': 'Не удалось запустить установщик.',
    }

    def _update_describe(self, result):
        """The result the page shows: the code, its sentence, and the exception behind it."""
        reason = str(result.get('reason') or '')
        described = dict(result)
        if described.get('ok'):
            described['reason_key'] = ''
            described['reason_fields'] = {}
            return described
        described['reason_key'] = self.UPDATE_REASONS.get(reason, 'Обновление не установлено: {why}')
        described['reason_fields'] = {'why': reason} if reason not in self.UPDATE_REASONS else {}
        return described

    def update_stage(self):
        """Start the verified download and stage it. Nothing is installed here.

        The download runs on its own thread: the page keeps polling state() and draws the bar
        from update_progress, and it keeps its buttons while the bytes arrive. The result stays
        in update_result until the next attempt, so a failure is still on the page afterwards.
        """
        with self._lock:
            if self._update_running:
                return self._update_describe({'ok': False, 'reason': 'busy', 'detail': ''})
            check = dict(self._tools.get('updates') or {})
            tag = check.get('latest') if check.get('newer') and check.get('verified') else None
            if not tag:
                result = self._update_describe({'ok': False, 'reason': 'nothing_to_install', 'detail': ''})
                self._update_result = result
                self._update_progress = {'phase': 'idle', 'state': 'failed', 'done': 0, 'total': None,
                                         'resumed_from': 0, 'reason': 'nothing_to_install', 'detail': ''}
                return dict(result)
            self._update_running = True
            self._update_result = None
            self._update_progress = {'phase': 'sums', 'state': 'running', 'done': 0, 'total': None,
                                     'resumed_from': 0, 'tag': tag}
        self._update_thread = threading.Thread(target=self._update_worker, args=(tag,), daemon=True)
        self._update_thread.start()
        return {'ok': True, 'started': True, 'tag': tag}

    def _update_worker(self, tag):
        """The download itself, off the page's thread. Its only output is state."""
        def progress(info):
            with self._lock:
                self._update_progress = {**info, 'tag': tag, 'state': 'running'}
        try:
            result = selfupdate.stage(c.DATA, tag, progress=progress)
        except Exception as error:  # noqa: BLE001 - a crash here is still a refusal with a reason
            result = {'ok': False, 'reason': 'stage_failed', 'detail': str(error)[:200]}
        described = self._update_describe(result)
        with self._lock:
            self._update_running = False
            self._update_result = described
            if result.get('ok'):
                size = int(result.get('size') or 0)
                self._update_progress = {'phase': 'done', 'state': 'ok', 'done': size, 'total': size,
                                         'resumed_from': int(result.get('resumed_from') or 0),
                                         'tag': result.get('tag') or tag}
            else:
                before = dict(self._update_progress or {})
                self._update_progress = {'phase': before.get('phase', 'download'), 'state': 'failed',
                                         'done': int(before.get('done') or 0),
                                         'total': before.get('total'),
                                         'resumed_from': int(before.get('resumed_from') or 0),
                                         'tag': before.get('tag') or tag,
                                         'reason': described.get('reason', ''),
                                         'detail': described.get('detail', '')}
        if result.get('ok'):
            self._write(self._tr('Обновление {tag}: проверено и подготовлено.', tag=tag), 'ok')
            return
        key = described['reason_key']
        self._write(self._tr(key, **described['reason_fields']), 'warn',
                    key=key if not described['reason_fields'] else None)
        detail = str(described.get('detail') or '')
        if detail and detail != self._tr(key, **described['reason_fields']):
            # The exception text, verbatim and on its own line: a code the technician cannot
            # look up is what made the last failure unreadable.
            self._write(detail, 'warn')

    def update_pending(self):
        """The staged update the page may offer, or nothing."""
        return selfupdate.pending(c.DATA) or {}

    def update_install(self):
        """Start the verified installer after this process exits, then close the window."""
        data = selfupdate.pending(c.DATA)
        if not data:
            return {'ok': False, 'reason': 'not_staged',
                    'detail': self._tr('Подготовленного обновления нет: сначала скачайте и проверьте его.')}
        result = selfupdate.launch(data['path'])
        if result.get('ok'):
            window = self._window
            if window:
                threading.Timer(1.5, lambda: window.destroy()).start()
        return result

    def update_cancel(self):
        """Forget the staged copy. The installed version is untouched."""
        return selfupdate.clear_pending(c.DATA)

    # --- the reports this program saved -------------------------------------------------

    def _panic_saved_path(self):
        return c.DATA / 'panic-saved.json'

    def panic_saved(self):
        """The report files this program wrote, newest first."""
        try:
            data = json.loads(self._panic_saved_path().read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return []
        return [item for item in data if isinstance(item, dict) and item.get('path')]

    def _record_panic_saved(self, path, kind):
        items = self.panic_saved()
        items = [item for item in items if item.get('path') != str(path)]
        items.append({'path': str(path), 'kind': kind,
                      'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})
        try:
            c.DATA.mkdir(parents=True, exist_ok=True)
            self._panic_saved_path().write_text(json.dumps(items[-50:], ensure_ascii=False, indent=1),
                                                encoding='utf-8')
        except OSError:
            pass

    def panic_clear(self):
        """Delete the report files this program saved, after one confirmation.

        Only files this program wrote are touched, and nothing on the phone: the phone's own
        reports were only ever read.
        """
        saved = self.panic_saved()
        if not saved:
            return {'ok': True, 'removed': 0, 'kept': 0, 'paths': []}
        if self._window and not self._window.create_confirmation_dialog(
                'HD Recovery',
                self._tr('Удалить {n} сохранённых отчётов с этого компьютера? С телефона ничего не удаляется.', n=len(saved))):
            return {'ok': False}
        removed, kept = [], []
        for item in saved:
            path = Path(item['path'])
            try:
                if path.is_file():
                    path.unlink()
                    removed.append(str(path))
                else:
                    kept.append(str(path))
            except OSError:
                kept.append(str(path))
        try:
            if kept:
                self._panic_saved_path().write_text(json.dumps(kept, ensure_ascii=False, indent=1), encoding='utf-8')
            else:
                self._panic_saved_path().unlink(missing_ok=True)
        except OSError:
            pass
        return {'ok': True, 'removed': len(removed), 'kept': len(kept), 'paths': removed}

    def flash_fix_status(self):
        """Whether the storage repair may be offered at all, and why not when it may not.

        Two things have to be true and neither of them is a dialog: the log has to show the
        failure this path exists for, and a verified plan has to be in place so the restore
        the button starts is the same restore the rest of the app runs.
        """
        check = self.flash_fix_check()
        with self._lock:
            plan_ready = bool(self._plan and not self._busy)
        out = dict(check)
        out['plan_ready'] = plan_ready
        out['applicable'] = bool(check.get('write_allowed') and plan_ready)
        return out

    def _service_watch(self):
        if getattr(self, '_watch_services', None) is None:
            self._watch_services = servicewatch.Watch()
        return self._watch_services

    def service_watch_start(self):
        """Watch the phone's own system log while another program runs its test.

        Read only, and deliberately not exclusive: the log relay is a separate service, so a
        tool like 3uTools can run its own session at the same time. What this records is the
        device's side of the conversation, which is what we can honestly see from here.
        """
        watch = self._service_watch()
        return watch.start(self._paths.get('engine'))

    def service_watch_stop(self):
        return self._service_watch().stop()

    def service_watch_state(self):
        return self._service_watch().status()

    def _usb_watcher(self):
        if getattr(self,'_usb_watch',None) is None:
            self._usb_watch=usbtimeline.Watcher(self._usb,self._usb_read)
        return self._usb_watch

    def _usb_read(self):
        """One look at the bus, through the reader the device card uses.

        Not a second detector: this is core.attached_reading, the same call the card's mode
        row is built from, and the timeline parses its text with devicestate. Two readers
        would be two answers to one question, and the panel sits beside the card.

        A phone in Normal mode prints nothing through irecovery, so its CPID and ECID are read
        from the same normal-mode reader the card fills its own identity rows from. That is one
        more spawn per connection, and the row prints how long the reading took when it is slow
        enough to matter.
        """
        root=self._paths.get('engine') or ''
        reading=c.attached_reading(root,self.WATCH_PROBE_TIMEOUT)
        if reading.get('mode')=='booted':
            reading['identity']=self._usb_identity(root)
        return reading

    def _usb_identity(self,root):
        """CPID and ECID as the normal-mode reader answers them, or nothing.

        A phone that is locked, or that has not trusted this computer, answers nothing here:
        the timeline then says the values were not read, which is the truth about that moment
        rather than a number borrowed from an earlier reading.
        """
        try:
            fields=x.device_details(root)['fields']
        except Exception:  # noqa: BLE001 - a locked phone is a reading of none, not a crash
            return {}
        return {'cpid':fields.get('chip_id') or '','ecid':fields.get('ecid') or ''}

    def _usb_panel(self):
        watch=getattr(self,'_usb_watch',None)
        return self._usb.panel(source=(watch.source() if watch else 'none'),
                               reason=(watch.reason() if watch else ''))

    def usb_timeline_start(self):
        """Start writing down what the USB line does, and say which clock stamps the times.

        The bus notification is the source when Windows gives it. Without it the app's own
        probe is, and the panel says so, because a time taken by a probe that runs every few
        seconds is not the moment the bus moved.
        """
        status=self._usb_watcher().start()
        return {'ok':True,'running':status['running'],'source':status['source'],
                'reason':status['reason']}

    def usb_timeline_stop(self):
        status=self._usb_watcher().stop()
        return {'ok':True,'running':status['running'],'source':status['source'],
                'reason':status['reason']}

    def usb_timeline_clear(self):
        self._usb.clear()
        return {'ok':True}

    def usb_timeline_export(self):
        """Write the timeline to a file, with the clock its times were taken on."""
        events=self._usb.snapshot()
        if not events:
            return {'ok':False,'error':'Записанных событий нет.'}
        folder=Path(c.DATA)/'usb-timeline'
        try:
            folder.mkdir(parents=True,exist_ok=True)
            path=folder/('usb-%s.txt'%time.strftime('%Y%m%d-%H%M%S'))
            path.write_text(usbtimeline.text(events,t=self._tr),encoding='utf-8')
        except OSError as error:
            return {'ok':False,'error':self._tr('Не удалось сохранить хронологию: {why}',why=str(error)[:200])}
        return {'ok':True,'path':str(path)}

    def mid_lookup(self, query):
        """One MID or part name, answered from the table the app carries.

        Read only, no file open and no Excel: the rows are in mids.json, and the answer says
        which workbook they came from. A MID the table does not hold says so.
        """
        try:
            return mids.lookup(query)
        except Exception as error:  # noqa: BLE001 - the screen says what went wrong
            return {'kind': 'failed', 'error': str(error)[:300]}

    def nand_lookup(self, text):
        """Read a NAND part number and say the capacity, or say why it cannot be said.

        Read only and offline: the rules and the table rows are in the build, and the code the
        technician types stays on this computer. Nothing here touches the phone.
        """
        try:
            return nand.lookup(text)
        except Exception as error:  # noqa: BLE001 - the reason goes to the technician
            return {'status': 'unknown', 'capacity_gb': None, 'input': text or '',
                    'reason': self._tr('Чтение кода остановилось на ошибке: {error}',
                                       error=str(error)[:200])}

    def nand_suggest(self, text, limit=8):
        """The part numbers that match what has been typed so far, for the field's own list.

        Read only and offline like the lookup: the record is the one that ships with the
        program and the code stays on this computer. An entry is offered because the record
        holds it, with the capacity and the package, so two similar part numbers can be told
        apart before either is read.
        """
        if not nand.available():
            return {'status': 'unavailable', 'items': [],
                    'reason': nand.MISSING_DATA, 'missing_path': str(nand.DATA)}
        return {'status': 'ok', 'items': nand.suggest(text, limit)}

    def _root(self):
        """The engine folder the device tools run from: what a device read is asked against.

        syscfg_read and the pairing card both called this and nothing defined it, so both raised
        AttributeError before they reached the phone - from 1.23.24, where the normal-mode read
        first shipped, and on the pairing card since 1.23.38. It returns the same folder every
        other device read in this file already uses.
        """
        return str(self._paths.get('engine') or '')

    def syscfg_read(self):
        """The SysCfg keys this program can read in normal mode, from the card's own call.

        Normal mode on a trusted, unlocked phone gives lockdown's read-only properties, and six
        of the twenty keys are among them. Nothing here writes, and the fourteen the mode does
        not expose are reported as out of reach rather than as a failure of this phone.
        """
        root = self._root()
        if not root:
            return {'status': 'error', 'reason': self._tr('Телефон не подключён')}
        try:
            details = x.device_details(root)
        except x.DeviceReadError as error:
            return {'status': 'error', 'reason': str(error)}
        except Exception as error:
            return {'status': 'error', 'reason': str(error)}
        fields = details.get('fields') or {}
        try:
            mlb = x.lockdown_value(root, 'com.apple.mobile.lockdown_cache', 'MLBSerialNumber') or ''
        except Exception:
            mlb = ''
        # The lockdown property behind each SysCfg key. A key whose property the phone did not
        # report is missing, not empty: the page draws nothing there.
        mapping = (('SrNm', fields.get('serial') or ''),
                   ('MLB#', mlb or ''),
                   ('Mod#', fields.get('model_number') or ''),
                   ('Regn', fields.get('region') or ''),
                   ('WMac', fields.get('wifi') or ''),
                   ('BMac', fields.get('bluetooth') or ''))
        values = {key: value for key, value in mapping if str(value).strip()}
        every = [row['key'] for row in (syscfgmap.payload().get('keys') or [])]
        return {'status': 'ok', 'mode': 'normal', 'udid': details.get('udid') or '',
                'values': values,
                'missing': [key for key in every if key not in values],
                'unreachable': [key for key in every if key not in dict(mapping)]}

    def syscfg_save(self, text):
        """Save the whole answer as the backup. The same file a write will need, taken first."""
        body = (text or '').strip()
        if not body:
            return {'ok': False, 'error': self._tr('Сначала прочитайте SysCfg с телефона.')}
        path = self._dialog('syscfg_text')
        if not path:
            return {'ok': False}
        Path(path).write_text(body + '\n', encoding='utf-8')
        return {'ok': True, 'path': str(path)}

    def syscfg_map(self):
        """His SysCfg component map: the twenty keys, read-only and offline.

        A reference page, not a reader: no value is printed beside a key because this program
        has not read one, and the workbook's own boundary - one device, not generalised - is
        carried with the data so the page can say it.
        """
        return syscfgmap.payload()

    # The pairing surface keeps one console, one backup and the last device it read, so the card
    # can be redrawn without opening the port again or asking the phone twice.
    _unbind_state = {'console': None, 'port': '', 'backup': None, 'serial': '', 'model': ''}

    def _unbind_bench(self):
        return unbind.Bench(c.DATA / 'bench' / 'syscfg.json')

    def syscfg_pairing(self):
        """The component-pairing surface: every key, its code, what is paired, and what is not proven.

        The read is the normal-mode read this page already had, six keys over lockdown, and the
        other fourteen are reported as out of reach in this mode rather than as an empty cell.
        Every read is stored in his own set, keyed by the serial, so the codes accumulate on this
        machine and never leave it. The write control is offered only where a code for that model
        is already in the set: a value this program cannot point at is a value it will not write.
        """
        state = self._unbind_state
        read = self.syscfg_read()
        if read.get('status') != 'ok':
            return read
        root = self._root()
        try:
            details = x.device_details(root)
        except Exception:
            details = {'fields': {}}
        fields = details.get('fields') or {}
        serial = str(read.get('serial') or fields.get('serial') or '').strip()
        model = str(fields.get('product') or '').strip()
        bench = self._unbind_bench()
        if serial:
            bench.remember(serial, model, read.get('values') or {})
        state['serial'] = serial
        state['model'] = model
        rows = unbind.rows(read.get('values') or {}, 'normal', read.get('unreachable') or [])
        data = bench.data()
        for row in rows:
            row['candidates'] = (unbind.candidates(data, model, row['key'], row['code'])
                                 if row['writable'] else [])
        stats = bench.stats()
        backup = state.get('backup') or None
        return {'status': 'ok', 'serial': serial, 'model': model, 'udid': read.get('udid') or '',
                'mode': 'normal', 'rows': rows, 'bench': stats,
                'tested': bool(model) and model in (stats.get('tested') or []),
                'console': {'open': state.get('console') is not None,
                            'port': state.get('port') or ''},
                'backup': ({k: v for k, v in backup.items() if k != 'values'} if backup else None)}

    def syscfg_ports(self):
        """The serial ports a pairing console could open, with the bridge's name where there is one.

        A port list, not a recommendation: the console is the one the Diags image brings up, and
        a port that carries no bridge is still listed because the cable may be an Apple one.
        """
        rows = []
        for port in serialport.ports():
            try:
                info = serialport.port_info(port) or {}
            except Exception:
                info = {}
            vendor = str(info.get('vendor') or '')
            rows.append({'port': port, 'label': (port + ' · ' + vendor) if vendor else port})
        return {'rows': rows, 'default': rows[0]['port'] if rows else ''}

    def syscfg_console(self, port=''):
        """Open or close the console the pairing page drives, at 9600 on the port he picks.

        This is the only writer in the program and it exists only while this card holds it
        open. The port is the console the Diags image brings up; the pairing page says so, and
        a phone that is not in that state simply answers nothing.
        """
        state = self._unbind_state
        if not port:
            if state.get('console') is not None:
                try:
                    state['console'].close()
                except Exception:
                    pass
            state['console'] = None
            state['port'] = ''
            return {'status': 'ok', 'open': False, 'port': ''}
        if state.get('console') is not None:
            try:
                state['console'].close()
            except Exception:
                pass
            state['console'] = None
        try:
            console = unbind.Console(port).open()
        except serialport.PortError as error:
            return {'status': 'error', 'reason': error.key, 'port': port}
        except Exception:
            return {'status': 'error', 'reason': 'port_failed', 'port': port}
        state['console'] = console
        state['port'] = port
        return {'status': 'ok', 'open': True, 'port': port}

    def syscfg_backup(self):
        """Take the whole SysCfg region through the console and keep it beside the device record.

        The file is saved as it arrived and the read is repeated to prove it; a backup that
        changed between the two reads is not verified, and a write is refused without one.
        """
        state = self._unbind_state
        if state.get('console') is None:
            return {'state': 'refused', 'reason': 'no-channel'}
        record = unbind.backup(state['console'], state.get('serial') or '',
                               c.DATA / 'bench' / 'syscfg')
        if record.get('state') in ('verified', 'unverified'):
            state['backup'] = record
        return {k: v for k, v in record.items() if k != 'values'}

    def syscfg_write(self, key, value, typed_serial=''):
        """Write one component's code, then read it back and report what the console holds.

        The serial he types is compared with the serial the phone reported: the confirmation
        the card shows names a serial and a component, and a mismatch means the dialog and the
        write disagree. Nothing here retries, and nothing reports a success it did not read back.
        """
        state = self._unbind_state
        serial = str(state.get('serial') or '').strip()
        if not serial or str(typed_serial or '').strip().lower() != serial.lower():
            return {'state': 'refused', 'reason': 'not-confirmed', 'key': key, 'serial': serial}
        result = unbind.write(state.get('console'), serial, key, value, state.get('backup'),
                              {'serial': serial, 'key': key, 'value': value})
        if result.get('state') in ('written', 'unchanged'):
            self._unbind_bench().record_write(result, state.get('model') or '')
        return result

    def syscfg_bench(self):
        """His own set: how many devices and models it holds, and which models a read-back proved."""
        return {'status': 'ok', 'bench': self._unbind_bench().stats()}

    def nand_packages(self):
        """His IPhone_Disk workbook, grouped by package: the four buttons on the NAND page.

        Read only and offline, from the table generated out of the workbook he sent. A
        package string belongs to its base (BGA110-S5E is a BGA110 row), and the rows that
        belong to none of the four buttons are counted rather than dropped.
        """
        return nandpackages.payload()

    def nand_matrix(self):
        """The NAND_Query table: every chip his sheet holds, per model family.

        Read only and offline like the lookup above. The page asks for it once, the first
        time the NAND page opens, because the table is 454 rows and most starts never open
        that page. A copy that did not ship answers with the file it looked for, so the
        page can say that instead of drawing an empty table.
        """
        return nandmatrix.payload()

    def panic_export(self, text):
        """Save the customer-facing report the interface composed.

        The text comes from the interface because that is where the sentences live in every
        language; this side only asks where to put it and writes it. It is a plain text file
        the technician can hand over or print.
        """
        body = (text or '').strip()
        if not body:
            return {'ok': False, 'error': self._tr('Сначала откройте отчёт.')}
        path = self._dialog('panic_text')
        if not path:
            return {'ok': False}
        Path(path).write_text(body + '\n', encoding='utf-8')
        self._record_panic_saved(path, 'report')
        return {'ok': True, 'path': str(path)}

    def parts_read(self):
        """Read the part serials, compare them with what this machine saw before.

        Read only. The archive is one local file, keyed by UDID; nothing about a part is
        sent anywhere, and no verdict of original or replaced is made or implied.
        """
        root=self._paths['engine']
        try:
            udid,result=x.part_serials(root)
        except Exception as exc:  # noqa: BLE001 - the page shows the sentence, not a trace
            return {'ok':False,'error':str(exc)[:300]}
        rows=x.parts.rows(result['values'])
        history=x.parts.History(c.DATA/'parts-history.json')
        if result['state']=='reported':
            saved=history.record(udid,result['values'])
            compare,first,seen=saved['compare'],saved['first_visit'],saved['entry'].get('seen','')
        else:
            entry=history.get(udid)
            compare,first,seen={},False,entry.get('seen','')
        return {'ok':True,'state':result['state'],'reason':result['reason'],'udid':udid,
                'rows':rows,'compare':compare,'first_visit':first,'seen':seen}

    # -- the phone's own system log -----------------------------------------
    def _syslog_relay(self):
        """One relay per engine folder. Created on first use, not at start-up."""
        root=str(self._paths.get('engine') or '')
        if self._syslog is None or str(getattr(self._syslog,'_root',''))!=root:
            self._syslog=syslogrelay.Relay(root)
        return self._syslog

    def usb_host(self):
        """What Windows itself says about the USB link, before any tool opens the phone.

        One query, read-only: the device tree the host built, the problem code it put on each
        node, and any property it answers about the link. A number the host does not answer is
        named as not read, never filled in.
        """
        return usbhost.read()

    def syslog_start(self):
        """Ask a booted, paired phone for its log. Read only: nothing is written to it."""
        return self._syslog_relay().start()

    def syslog_stop(self):
        return self._syslog_relay().stop()

    def _boot_open(self,path):
        """A fresh stream on a capture, from its first byte."""
        p=Path(path)
        try:
            with p.open('rb') as handle:head=handle.read(4096)
        except OSError as error:return self._tr('Файл консоли недоступен: {detail}',detail=str(error)[:120])
        # A serial tool writes plain text; a saved file from Windows may be UTF-16.
        encoding='utf-16' if head.startswith((b'\xff\xfe',b'\xfe\xff')) or head.count(b'\x00')>100 else 'utf-8'
        with self._lock:
            self._boot=bootlog.Stream();self._stream=console.Console();self._boot_path=str(p);self._boot_offset=0
            self._boot_codec=codecs.getincrementaldecoder(encoding)(errors='replace')
            self._boot_error='';self._boot_watch=True
        return ''
    def _boot_read(self):
        """Take whatever the capture has written since the last look. Never blocks on more."""
        path=self._boot_path
        if not path or not self._boot_watch:return
        try:size=os.path.getsize(path)
        except OSError as error:
            with self._lock:self._boot_error=self._tr('Файл консоли недоступен: {detail}',detail=str(error)[:120])
            return
        with self._lock:
            if size<self._boot_offset:
                # The capture was restarted or truncated: read it from the top again.
                self._boot=bootlog.Stream();self._stream=console.Console();self._boot_offset=0
            if size<=self._boot_offset:return
            try:
                with open(path,'rb') as handle:
                    handle.seek(self._boot_offset);data=handle.read(1024*1024)
            except OSError as error:
                self._boot_error=self._tr('Файл консоли недоступен: {detail}',detail=str(error)[:120]);return
            self._boot_offset+=len(data);self._boot_error=''
            text=self._boot_codec.decode(data)
            self._boot.feed(text);self._stream.feed(text)
    def boot_attach(self,path=None):
        """Follow the phone's console: the file the adapter or capture tool writes to."""
        if not path:
            path=self.capture_hint() or self._dialog('capture')
            if not path:return {'ok':False}
        error=self._boot_open(path)
        if error:return {'ok':False,'error':error}
        return {'ok':True,'boot':self.boot_state(0)}
    def boot_state(self,after=0):
        """The console lines past the caller's cursor. Read only: nothing is sent to the phone."""
        with self._lock:
            self._boot_read()
            report=self._boot.report(after)
            return self._boot_payload(report['lines'],report['cursor'])
    def boot_clear(self):
        """Empty the view. The capture keeps its content and the cursor moves to its end."""
        with self._lock:
            self._boot=bootlog.Stream();self._stream=console.Console()
            try:self._boot_offset=os.path.getsize(self._boot_path) if self._boot_path else 0
            except OSError:self._boot_offset=0
        return {'ok':True}
    def boot_watch(self,enabled):
        with self._lock:self._boot_watch=bool(enabled)
        return {'ok':True,'watching':self._boot_watch}

    def log_walk(self,text):
        """Log check view: read only, so a pasted log can never change a restore."""
        with self._lock:
            language=self._language
        return logcheck.walk(text,language)
    def backup_accounts(self,path,password=None):
        """Accounts and contacts out of a local backup. Read only."""
        with self._lock:
            if self._busy:return {'ok':False,'error':self._tr('Дождитесь завершения операции.')}
        try:
            result=backupdata.collect(path,password or None)
        except ValueError as error:
            return {'ok':False,'error':self._tr(str(error))}
        except OSError as error:
            return {'ok':False,'error':self._tr('Не удалось открыть папку копии: {detail}',detail=str(error)[:120])}
        self._write(self._tr('Локальная копия: аккаунтов {accounts}, контактов {contacts}',accounts=result['counts'].get('accounts',0),contacts=result['counts'].get('contacts',0)),'ok')
        with self._lock:self._tools['accounts']=result;self._accounts=result
        try:
            c.DATA.mkdir(parents=True,exist_ok=True)
            target=c.DATA/('accounts-contacts-'+time.strftime('%Y%m%d-%H%M%S')+'.json')
            target.write_text(backupdata.to_json(result),encoding='utf-8')
            result['saved']=str(target)
        except OSError:
            pass
        return {'ok':True,'result':result}

    def backup_types(self):
        """The data types the reader offers, labelled in the interface language."""
        return [{'key':item['key'],'label':self._tr(item['label'])} for item in backupdata_types.labelled()]
    def _wanted_types(self,types):
        """The chosen types, in the order the reader offers them; no choice means all of them."""
        known=backupdata_types.keys()
        if types is None:return known
        chosen=[key for key in types if key in known] if isinstance(types,(list,tuple)) else []
        return [key for key in known if key in chosen]
    def _open_backup(self,path,password):
        """Open a local backup for reading. A locked one is an answer the technician can act on."""
        if not path:return {'error':self._tr('Сначала выберите папку копии')}
        try:
            backup=backupdata.Backup(path)
        except ValueError as error:
            return {'error':self._tr(str(error))}
        except OSError as error:
            return {'error':self._tr('Не удалось открыть папку копии: {detail}',detail=str(error)[:120])}
        if not backup.encrypted:return {'backup':backup}
        if password and backup.unlock(password):return {'backup':backup}
        folder=str(backup.folder);device=dict(backup.device);backup.close()
        note='Пароль копии не подошёл.' if password else 'Копия зашифрована. Нужен пароль копии, чтобы прочитать данные.'
        return {'locked':{'locked':True,'encrypted':True,'folder':folder,'device':device,'types':[],'items':0,'bytes':0,'notes':[note]}}
    def backup_survey(self,path,password=None,types=None):
        """What the chosen types would give, before anything is written. Read only."""
        with self._lock:
            if self._busy:return {'ok':False,'error':self._tr('Дождитесь завершения операции.')}
        wanted=self._wanted_types(types)
        if not wanted:return {'ok':False,'error':self._tr('Выберите хотя бы один тип данных')}
        opened=self._open_backup(path,password)
        if opened.get('error'):return {'ok':False,'error':opened['error']}
        if 'locked' in opened:
            with self._lock:self._backup_survey=opened['locked']
            return {'ok':True,'result':opened['locked']}
        backup=opened['backup']
        try:
            report=backupdata_types.survey(backup,wanted)
            result={'locked':False,'encrypted':backup.encrypted,'folder':str(backup.folder),'device':dict(backup.device),'types':report,
                    'items':sum(item['items'] for item in report),'bytes':sum(item['bytes'] for item in report)}
        except ValueError as error:
            return {'ok':False,'error':self._tr(str(error))}
        finally:
            backup.close()
        with self._lock:self._backup_survey=result
        self._write(self._tr('Оценка копии: элементов {items}',items=result['items']),'ok')
        return {'ok':True,'result':result}
    def _export_step(self,index,total,done,count):
        """Progress across the chosen types, so a long export shows where it stands."""
        with self._lock:self._progress=int(100*(index+(done/count if count else 0))/max(total,1))
    def backup_export(self,path,password=None,types=None):
        """Export the chosen types, one folder each, inside one job folder. Read only."""
        with self._lock:
            if self._busy:return {'ok':False,'error':self._tr('Дождитесь завершения операции.')}
        wanted=self._wanted_types(types)
        if not wanted:return {'ok':False,'error':self._tr('Выберите хотя бы один тип данных')}
        opened=self._open_backup(path,password)
        if opened.get('error'):return {'ok':False,'error':opened['error']}
        if 'locked' in opened:
            with self._lock:self._backup_export=opened['locked']
            return {'ok':True,'result':opened['locked']}
        backup=opened['backup']
        try:
            c.DATA.mkdir(parents=True,exist_ok=True)
            folder=c.DATA/('backup-'+time.strftime('%Y%m%d-%H%M%S'))
            folder.mkdir(parents=True,exist_ok=True)
        except OSError as error:
            backup.close()
            return {'ok':False,'error':self._tr('Не удалось создать папку экспорта: {detail}',detail=str(error)[:120])}
        total=len(wanted)
        def work():
            results=[]
            try:
                for index,key in enumerate(wanted):
                    self._set_stage('Экспорт: {name}',name=self._tr(backupdata_types.LABELS[key]))
                    results.append(backupdata_types.export_type(backup,key,folder,progress=lambda done,count,name:self._export_step(index,total,done,count)))
                    with self._lock:
                        self._progress=int(100*(index+1)/total)
                        self._backup_export={'locked':False,'running':True,'folder':str(folder),'types':list(results),
                                             'items':sum(item['items'] for item in results),'bytes':sum(item['bytes'] for item in results)}
            except Exception as error:
                with self._lock:
                    self._write(str(error)[:200],'warn');self._stage_key='Требуется проверка';self._stage_fields={};self._stage=self._tr('Требуется проверка')
                    if self._backup_export is not None:self._backup_export={**self._backup_export,'error':str(error)[:200]}
            finally:
                backup.close()
                with self._lock:
                    if self._backup_export is not None:self._backup_export={**self._backup_export,'running':False}
                    self._busy=False;self._progress=None
                    written=(self._backup_export or {}).get('items',0)
                    self._stage_key='Экспорт завершён: элементов {items}';self._stage_fields={'items':written}
                    self._stage=self._tr(self._stage_key,**self._stage_fields)
                self._write(self._stage,'ok')
        with self._lock:
            self._busy=True;self._progress=0;self._stage_key='Экспорт из локальной копии';self._stage_fields={}
            self._stage=self._tr(self._stage_key)
            self._backup_export={'locked':False,'running':True,'folder':str(folder),'types':[],'items':0,'bytes':0}
        threading.Thread(target=work,daemon=True).start()
        return {'ok':True}
    def _phone_engine(self):
        """The engine folder, or the sentence that says why it cannot be used."""
        return self._paths['engine']

    def files_list(self, path='/'):
        """One folder on the phone, read only.

        The phone is asked for a listing and nothing else: devicefiles builds the command
        list and can only emit `ls` and `get`, so this call has no way to change the device.
        """
        with self._lock:
            if self._busy:
                return {'ok': False, 'error': self._tr('Дождитесь завершения операции.')}
        root = self._phone_engine()
        folder = (path or '/').strip() or '/'
        try:
            udid = x.normal_id(root)
            rows = devicefiles.listdir(root, udid, folder)
        except ValueError as error:
            return {'ok': False, 'error': self._tr(str(error))}
        except Exception as error:  # noqa: BLE001 - the card reports what the phone answered
            return {'ok': False, 'error': str(error)[:300]}
        self._write(self._tr('Файлы телефона: {n} в папке {path}', n=len(rows), path=folder), 'ok')
        return {'ok': True, 'path': folder, 'rows': rows, 'available': devicefiles.available(root),
                'limit': devicefiles.MAX_ENTRIES}

    def files_pull(self, paths):
        """Copy the chosen files off the phone into a fresh folder of our own."""
        with self._lock:
            if self._busy:
                return {'ok': False, 'error': self._tr('Дождитесь завершения операции.')}
        chosen = [str(p) for p in (paths or []) if str(p).strip()]
        if not chosen:
            return {'ok': False, 'error': self._tr('Отметьте хотя бы один файл.')}
        root = self._phone_engine()
        try:
            c.DATA.mkdir(parents=True, exist_ok=True)
            folder = c.DATA / 'phonefiles' / time.strftime('%Y%m%d-%H%M%S')
            number = 1
            while folder.exists():
                number += 1
                folder = c.DATA / 'phonefiles' / (time.strftime('%Y%m%d-%H%M%S') + '-' + str(number))
            udid = x.normal_id(root)
            result = devicefiles.pull(root, udid, chosen, folder)
        except ValueError as error:
            return {'ok': False, 'error': self._tr(str(error))}
        except Exception as error:  # noqa: BLE001
            return {'ok': False, 'error': str(error)[:300]}
        self._write(self._tr('Скопировано файлов: {n}', n=result['count']), 'ok')
        return {'ok': True, 'result': result}

    def crashlogs_pull(self):
        """Copy every report the phone keeps, then say what arrived."""
        with self._lock:
            if self._busy:
                return {'ok': False, 'error': self._tr('Дождитесь завершения операции.')}
        try:
            result = crashlogs.pull(self._phone_engine())
        except ValueError as error:
            return {'ok': False, 'error': self._tr(str(error))}
        except Exception as error:  # noqa: BLE001
            return {'ok': False, 'error': str(error)[:300]}
        with self._lock:
            self._crashlog = result
        self._write(self._tr('Журналы скопированы: {n}', n=result['count']), 'ok')
        return {'ok': True, 'result': result, 'instruction': crashlogs.sysdiagnose_instruction()}

    def crashlogs_open(self):
        """Open the panic report inside the newest sysdiagnose that was pulled."""
        with self._lock:
            pulled = dict(self._crashlog or {})
        item = crashlogs.newest(pulled.get('items') or [], 'sysdiagnose')
        if not item:
            return {'ok': False, 'error': self._tr('В скопированных журналах нет архива sysdiagnose.')}
        try:
            inside = crashlogs.open_sysdiagnose(item)
        except ValueError as error:
            return {'ok': False, 'error': self._tr(str(error))}
        target = c.DATA / 'logs' / (item['name'] + '.panic')
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(inside['data'])
        reader = self._panic_read(path=target)
        reader['state'] = 'ok'
        with self._lock:
            self._panic_reader = reader
        return {'ok': True, 'archive': item['name'], 'member': inside['member'],
                'folder': inside['folder'], 'others': inside['others']}

    def backup_files(self, path, password=None, query=''):
        """List the files inside a local backup. Read only, encrypted backups need the password."""
        with self._lock:
            if self._busy:
                return {'ok': False, 'error': self._tr('Дождитесь завершения операции.')}
        try:
            backup = backupfiles.open_backup(path, password)
        except ValueError as error:
            return {'ok': False, 'error': self._tr(str(error))}
        try:
            rows = backupfiles.rows(backup, query=query or '')
            domains = backupfiles.domains(backup)
            device = dict(backup.device)
            encrypted = backup.encrypted
        except (ValueError, OSError) as error:
            return {'ok': False, 'error': self._tr(str(error))}
        finally:
            backup.close()
        self._write(self._tr('Файлов в копии: {n}', n=len(rows)), 'ok')
        return {'ok': True, 'rows': rows, 'domains': domains, 'device': device,
                'encrypted': encrypted, 'limit': backupfiles.MAX_LIST}

    def backup_extract(self, path, password=None, query=''):
        """Write the matching files out of a local backup under domain/relativePath."""
        with self._lock:
            if self._busy:
                return {'ok': False, 'error': self._tr('Дождитесь завершения операции.')}
        try:
            backup = backupfiles.open_backup(path, password)
        except ValueError as error:
            return {'ok': False, 'error': self._tr(str(error))}
        try:
            c.DATA.mkdir(parents=True, exist_ok=True)
            folder = c.DATA / ('backup-files-' + time.strftime('%Y%m%d-%H%M%S'))
            number = 1
            while folder.exists():
                number += 1
                folder = c.DATA / ('backup-files-' + time.strftime('%Y%m%d-%H%M%S') + '-' + str(number))
            result = backupfiles.extract(backup, folder, query=query or '')
        except ValueError as error:
            return {'ok': False, 'error': self._tr(str(error))}
        except Exception as error:  # noqa: BLE001
            return {'ok': False, 'error': str(error)[:300]}
        finally:
            backup.close()
        self._write(self._tr('Выгружено файлов: {n}', n=result['count']), 'ok')
        return {'ok': True, 'result': result}

    def console_clear(self):
        with self._lock:self._console=[]
        return {'ok':True}
    def _console_handlers(self):
        """One handler per console command, each one a call into the window's own methods."""
        def current_status():
            s=self.state();return {'stage':s['stage'],'busy':s['busy'],'device':s['device'],'signing':s['signing'],'ready':s['ready']}
        return {'help':lambda *a,**k:commands.help_entries(),
                  'status':lambda *a,**k:current_status(),
                  'device':lambda *a,**k:(self._detect(),self.state()['device'])[1],
                  'log':lambda path,*a,**k:logcheck.walk(c.read_log(path),self._language),
                  'errors':lambda *a,**k:self.errors_lookup(' '.join(a)),
                  'plan':lambda *a,**k:self.action('check'),
                  'signing':lambda *a,**k:self.state()['signing'],
                  'backup':lambda folder,*a,**k:self.utility('backup',folder),
                  'accounts':lambda folder,*a,**k:self.backup_accounts(folder,k.get('password')),
                  'restore':lambda *a,**k:(self.restore(True,AGREEMENT_VERSION) if k.get('confirm')
                                           else {'ok':False,'error':self._tr('Нужно подтверждение: --confirm.')})}
    def console(self,line):
        """Console view: the same methods the buttons call, typed."""
        answer=commands.run(line,self._console_handlers(),self._tr)
        with self._lock:
            self._console.append({'line':answer.get('line',''),'ok':bool(answer.get('ok')),'answer':json.loads(json.dumps(answer.get('result'),default=str)) if answer.get('ok') else None,'error':answer.get('error') or ''})
            self._console=self._console[-200:]
        return answer
    def open_release_page(self):
        with self._lock:
            if self._busy:return {'ok':False}
            result=self._tools.get('updates',{})
        tag=result.get('latest')
        try:
            repo=json.loads((c.BASE/'release_config.json').read_text(encoding='utf-8')).get('github_repository','')
        except (OSError,ValueError,AttributeError):repo=''
        if not isinstance(repo,str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100}',repo):repo=c.OFFICIAL_REPO
        url='https://github.com/'+repo+'/releases'
        if isinstance(tag,str) and re.fullmatch(r'v?(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})',tag):url+='/tag/'+tag
        try:
            if webbrowser.open(url):return {'ok':True}
        except (OSError,webbrowser.Error):pass
        return {'ok':False,'error':self._tr('Не удалось открыть браузер.')}
    # How often the watcher asks the engine what is attached. The probe itself can take
    # seconds on a machine with no phone, so a slow answer simply means the next tick is
    # late: the loop never starts a second probe on top of a running one.
    WATCH_SECONDS=2.5      # a phone appearing must still feel instant
    WATCH_MAX_SECONDS=10   # a machine with nothing plugged in must not pay for that
    WATCH_PROBE_TIMEOUT=4  # hard stop per probe: command() kills the child on expiry
    WATCH_IDLE_POLLS=6     # no state() for this many seconds means the window is hidden
    # A phone in DFU is being watched for resets, and a reset is the whole question: at the
    # idle 2.5 s cadence a phone dropping every three seconds can look like a phone that sat
    # still. One probe a second is what makes the difference visible, and it stops the moment
    # the phone leaves DFU or the window stops polling.
    WATCH_DFU_SECONDS=1.0
    POWER_SECONDS=5.0     # one charging reading every few seconds while its card is on screen
    # The first read waits a moment: the identity read has just taken the same numbers, and a
    # second read a fraction of a second later would only spawn the same tools twice.
    POWER_FIRST_SECONDS=2.0
    DETAILS_RETRY_SECONDS=10  # a failed identity read is retried this often, never cached

    def _watch_loop(self):
        misses=0
        while not self._watch_stop:
            delay=min(self.WATCH_SECONDS*(2**misses),self.WATCH_MAX_SECONDS)
            with self._lock:
                mode=(self._watch or {}).get('mode') or ''
            if mode in dfutimer.DFU_MODES:
                delay=self.WATCH_DFU_SECONDS
            time.sleep(delay)
            try:reading=self._watch_tick()
            except Exception:continue
            # Nothing answered: wait longer next time. Anything answered: back to instant.
            misses=0 if (reading or {}).get('mode') not in ('absent','noengine') else misses+1

    def _note_mode(self,reading):
        """Write down a mode the phone was seen in, once per change.

        The time is when this program saw it, not when the phone changed: the probe runs every
        few seconds and cannot know the instant in between. That is why the card says so instead
        of presenting the time as the phone's own.
        """
        mode=(reading or {}).get('mode') or ''
        if not mode:return
        mark=(mode,(reading or {}).get('pwnd') or '')
        with self._lock:
            if mark==self._mode_last:return
            self._mode_last=mark
            self._mode_history.append({'at':datetime.now().isoformat(timespec='seconds'),
                                       'mode':mode,'pwnd':mark[1]})
            del self._mode_history[:-60]
            # A result about the move into Recovery is about the phone that was here a moment
            # ago. Kept, it sat under the button row next to the exit button and read as the
            # answer to a press nobody made; the note must name the action that just ran.
            if mode in ('recovery','dfu','portdfu','wtf'):
                self._tools.pop('enter_recovery',None)
        # The same reading feeds the timeline. While the bus notification runs it owns the
        # connect and disconnect times and this only names the mode; without it, this is
        # also where the presence events come from, and the panel says so.
        self._usb.note_probe(mode,mark[1])

    def _watch_tick(self):
        """One reading of the device line. Never spawns anything without a prepared engine."""
        with self._lock:
            if self._busy:return
            root=self._paths['engine']
            # The window polls state() about once a second while it is visible. A gap
            # longer than a few seconds means it is hidden or minimised, and a probe is a
            # spawned process: no reader, no probe.
            if self._watch_last_state and time.time()-self._watch_last_state>self.WATCH_IDLE_POLLS:
                # The window is not polling, so no probe runs. That is deliberate - a probe is a
                # spawned process - but the page must not look live while recording has stopped:
                # the card says when it stopped, and the first poll after the page is back resumes.
                with self._lock:self._watch_paused=True
                return None
        if not self._engine_ready:
            # "Ready" is a property of the engine, not a record of someone having pressed
            # Prepare: this program was reading a phone through an engine it called unchecked,
            # and the steps card said so over a working tool. One spawn, on this thread, until
            # it passes; a build that does not pass stays unchecked, which is the honest answer.
            try:
                c.check_engine(root)
            except (ValueError, OSError, subprocess.SubprocessError):
                pass
            else:
                with self._lock:self._engine_ready=True
        if not (Path(root)/'deps/bin/irecovery.exe').is_file():
            # No engine, no reading. Reporting "nothing on the bus" here would blame the
            # cable for a program that has not looked, which is the mistake this replaces.
            reading={'mode':'noengine','pwnd':''}
        else:
            mode,pwnd=c.attached_state(root,self.WATCH_PROBE_TIMEOUT)
            reading={'mode':mode,'pwnd':pwnd}
        with self._lock:
            self._watch=reading; self._watch_at=datetime.now().isoformat(timespec='seconds'); self._watch_paused=False
        self._note_mode(reading)
        self._note_dfu(reading)
        self._read_details(root,reading['mode'])
        return reading

    def _note_dfu(self,reading):
        """One sample into the stability timer.

        Only the watcher writes this state, and it writes one sample per probe it actually made:
        a tick that returned before probing leaves the timer untouched, so the gap shows up as
        unwatched time instead of as a phone that stayed.
        """
        with self._lock:
            self._dfu=dfutimer.note(self._dfu,time.time(),(reading or {}).get('mode') or '')

    def diagnostics_matrix_view(self):
        """The approved capability matrix, filled with the rows this run can honestly read.

        The rows come from reads this program already has: the device card's lockdown identity,
        the battery gauge, and one query each for the disk-usage and battery domains. Nothing is
        invented for a row whose source did not answer: it stays unread and says so, and the rows
        the matrix marks as unmeasurable from a PC say that in the matrix's own words.
        """
        raw = ''
        try:
            raw, _pwnd = c.attached_state(self._paths['engine'], self.WATCH_PROBE_TIMEOUT)
        except Exception:  # noqa: BLE001 - no reading is a state, not a crash
            raw = ''
        mode = diagnostics_matrix.mode_class(raw)
        readings = {}
        if raw == 'booted':
            with self._lock:
                fields = dict((self._device_details or {}).get('fields') or {})
            domains = matrix_readings.read(self._paths['engine'])
            try:
                answer = gauge.read(self._paths['engine'])
            except Exception:  # noqa: BLE001 - a silent gauge is a state, and the rows say so
                answer = {}
            readings = matrix_readings.build(fields, domains.get('disk', ''), domains.get('battery', ''), answer)
        return diagnostics_matrix.view(mode, readings=readings, mode_label=raw)

    def report_build(self):
        """Write this phone's session folder and the report document beside it.

        The sections are filled from what this run actually holds. A section with nothing
        behind it is written as not-read, which is what the report prints: it is never an empty
        box and never left out. The document is written here; printing it is `report_print`.
        """
        when = datetime.now()
        details = dict(self._device_details or {})
        fields = dict(details.get('fields') or {})
        # A phone in Recovery has no lockdown answer, and the section that reads the bootloader
        # is the one place its identity exists. Without this the report for the phone this page
        # is for would carry a dash where the serial goes.
        recovery = dict((self._recovery_details or {}).get('fields') or {})
        device = {'model': details.get('model_name') or (self._recovery_details or {}).get('name') or '',
                  'product': fields.get('product') or recovery.get('PRODUCT') or '',
                  'serial': fields.get('serial') or recovery.get('SRNM') or '',
                  'ProductType': fields.get('product') or recovery.get('PRODUCT') or '',
                  'SerialNumber': fields.get('serial') or recovery.get('SRNM') or '',
                  'BuildVersion': fields.get('build') or '', 'build': fields.get('build') or ''}
        artifacts = {}
        if details.get('state') in ('complete', 'partial'):
            rows = [(label, details.get('fields', {}).get(key) or '')
                    for label, key in (('الطراز', 'product'), ('السيريال', 'serial'),
                                       ('iOS', 'version'), ('البناء', 'build'))]
            artifacts['device'] = session.artifact(
                'read', source='lockdown', rows=rows, note=details.get('message') or '',
                device={'product': device['ProductType'], 'serial': device['SerialNumber'],
                        'build': device['BuildVersion']})
        env = dict(self._iboot_env or {})
        if env.get('state') in ('ok', 'empty'):
            # The identity the bootloader printed, then every variable it listed. The section is
            # the panel's own content: a technician hands this page to the customer, so it
            # carries the phone's words and no table of our own.
            identity = [(row['key'], row['value']) for row in env.get('identity') or []]
            variables = [(item['name'], item['value']) for item in env.get('variables') or []]
            given = dict(identity)
            artifacts['env'] = session.artifact(
                'read', source='irecovery -q · %s' % (env.get('command') or 'getenv'),
                rows=identity + variables,
                device={'cpid': given.get('CPID', ''), 'serial': given.get('SRNM', '')})
        elif env:
            artifacts['env'] = session.artifact(
                'not-read', note=report.ENV_WHY.get(env.get('reason') or '', ''))
        panic = dict(self._panic_reader or {})
        if panic.get('rows') or panic.get('summary'):
            # What the log itself says about the phone it came from: a panic .ips carries a
            # product and a build, and no serial and no ECID, so those are the two compared.
            artifacts['panic'] = session.artifact(
                'read', source=panic.get('source') or '',
                rows=[tuple(r) for r in panic.get('rows') or []],
                device={'product': panic.get('product') or '', 'build': panic.get('build') or ''})
        log = self._paths.get('log') or ''
        if log and Path(log).is_file():
            try:
                lines = Path(log).read_text(encoding='utf-8', errors='replace').splitlines()
            except OSError:
                lines = []
            if lines:
                artifacts['flash'] = session.artifact('read', source=Path(log).name, lines=lines)
        folder = Path(c.DATA) / 'sessions' / session.new_id(when)
        data = session.create(folder, device, artifacts, when)
        path = report.save(data, folder)
        return {'ok': True, 'path': path, 'file': data['file'], 'session': data['id'],
                'folder': str(folder), 'sections': {name: rec['state'] for name, rec in data['artifacts'].items()}}

    def report_print(self, path=''):
        """Hand the written document to the WebView2 the app already runs, to print as a PDF.

        Nothing is printed by a library of ours: the window is the engine that turns it into a
        PDF, and the file name is the approved one, so the technician only chooses where the
        folder goes. Not exercised on Windows from here.
        """
        import webview
        path = path or (str(Path(self._report_path)) if getattr(self, '_report_path', '') else '')
        if not path or not Path(path).is_file():
            return {'ok': False, 'error': 'Отчёт ещё не собран: сначала соберите его на странице устройства.'}
        self._report_path = path
        window = webview.create_window('HD Recovery — تقرير', Path(path).as_uri(), width=980, height=1180)
        webview.start(lambda: window.evaluate_js('window.print()'), private_mode=False)
        return {'ok': True, 'path': path}

    def forensics_snapshot(self, operator='', case='', confirmed=False):
        """Stage one on this phone: a read-only snapshot, its manifest and its report.

        The ownership confirmation is the gate the module itself enforces; this method only
        carries the technician's answer to it, and refuses before anything is read when the
        answer is missing. Nothing here writes to the phone: the module refuses every engine
        call outside its read-only table, so a page cannot ask for one.
        """
        name = str(operator or '').strip()
        if not name:
            return {'ok': False, 'error': self._tr('Укажите имя оператора: без него снимок не подписан.')}
        if not confirmed:
            return {'ok': False, 'error': self._tr('Подтвердите владение устройством: без этого снимок не начнётся.')}
        record = forensics.confirm_ownership(
            forensics.Operator(name=name, case=str(case or '').strip()))
        folder = Path(c.DATA) / 'forensics' / datetime.now().strftime('%Y%m%d-%H%M%S')
        language = 'ar' if self._language == 'ar' else 'en'
        root = self._paths.get('engine') or ''
        with self._lock:
            previous = self._forensics
            self._forensics = {'state': 'running', 'operator': name, 'case': str(case or '')}

        def run():
            try:
                result = forensics.snapshot(root, folder, record, language=language)
                payload = {'state': 'done', 'status': result['status'],
                           'reason': result['status_reason'] or '',
                           'report': result['report'], 'folder': str(folder),
                           'manifest': result['manifest'],
                           'manifest_sha256': result['manifest_sha256'],
                           'artifacts': result['artifacts'], 'operator': name,
                           'case': str(case or ''),
                           'when': datetime.now().isoformat(timespec='seconds'),
                           'sections': [{'key': s.key, 'state': s.state}
                                        for s in result['evidence'].order()]}
            except Exception as error:  # noqa: BLE001 - the page prints what stopped it
                payload = {'state': 'failed', 'error': str(error)[:300]}
            with self._lock:
                self._forensics = payload

        started = self._job('Снимок для экспертизы', run)
        if not started.get('ok'):
            # The run never started (something else is busy): the last finished snapshot is
            # still the last snapshot, so it stays on the page instead of being cleared.
            with self._lock:
                self._forensics = previous
            return started
        return {'ok': True}

    def forensics_open(self, path=''):
        """Open the snapshot's report. The document is a file on this machine, nothing else."""
        path = path or ((self._forensics or {}).get('report') or '')
        if not path or not Path(path).is_file():
            return {'ok': False, 'error': self._tr('Отчёта пока нет: сделайте снимок.')}
        try:
            if os.name == 'nt':
                os.startfile(path)  # noqa: S606 - the technician asked for this document
                return {'ok': True, 'path': path}
            webbrowser.open(Path(path).as_uri())
            return {'ok': True, 'path': path}
        except OSError as error:
            return {'ok': False, 'error': str(error)[:200]}

    def ramdisk_state(self):
        """What the phone says about itself, and what each chip family can do. Reads only.

        Nothing here boots anything or sends anything to the phone: the state is whatever the
        bootloader printed, and a value the phone did not print comes back as unknown.
        """
        root = self._paths['engine']
        if not (Path(root) / 'deps/bin/irecovery.exe').is_file():
            state = devicestate.from_reading('noengine')
        else:
            try:
                mode, pwnd = c.attached_state(root, self.WATCH_PROBE_TIMEOUT)
                details = {}
                if mode in ('recovery', 'wtf', 'dfu', 'portdfu'):
                    details = x.recovery_details(root) or {}
                if details.get('state') == 'failed':
                    # A read that failed is not a phone that said nothing. Dropping the
                    # reason left eight rows of "unknown" over a fault the card could name.
                    state = devicestate.read('', error=str(details.get('message') or '')[:300])
                else:
                    state = devicestate.from_reading(mode, pwnd, details.get('fields') or {},
                                                     pid=details.get('pid') or x.usb_pid())
            except Exception as error:  # noqa: BLE001 - the card names the fault
                state = devicestate.read('', error=str(error)[:300])
        # The two modes side by side, when both reads named this phone: the recovery card shows
        # the ECID irecovery printed and the one the Normal-mode read printed, each with its
        # source, so a masked bit and a swapped board cannot be confused for one another.
        booted=getattr(self,'_booted_identity',{}) or {}
        if state.get('ecid'):
            state['ecid_source']='irecovery'
            if booted.get('ecid') and str(booted.get('serial') or '')==str(state.get('serial') or ''):
                state['booted_ecid']=str(booted.get('ecid'))
                state['booted_ecid_source']='ideviceinfo'
        # The identifier is in the payload, so the model name beside it is a lookup, not a
        # reading: the same table the header uses, asked here so the row cannot say unknown over
        # an identifier the card has already printed.
        product = str((details.get('fields') or {}).get('PRODUCT') or details.get('product') or '')
        if not state.get('product'):
            state['product'] = devicenames.marketing_name(product) or product
        return {'capabilities': ramdisk.capabilities(), 'state': state,
                'rows': devicestate.rows(state), 'section': ramdisk.section(state),
                'note': str(state.get('pwned_note') or '')}

    def ramdisk_extract(self):
        """Take the restore image out of the IPSW the technician chose on the firmware page."""
        path = self._paths.get('ipsw') or ''
        if not path:
            return {'ok': False, 'reason': 'no-ipsw',
                    'message': 'Файл IPSW не выбран: выберите его на странице прошивки.'}
        return ramdisk.extract(path, Path(path).parent / 'ramdisk')

    def _read_details(self,root,mode):
        """Read the phone's identity once per phone and mode, never on every tick.

        The read is a spawned process, so it only happens when the phone or the mode it is in
        has changed, and never while a job owns the device.
        """
        if mode in ('recovery','wtf','dfu','portdfu'):
            # Recovery and DFU answer through libirecovery, not through lockdown: the phone
            # is not booted, so nothing that needs iOS is available here, and the card says
            # which rows those are instead of dropping them.
            with self._lock:
                if self._busy:return
                if self._details_for==(str(root),mode):return
            try:
                details=x.recovery_details(root)
            except Exception as error:  # noqa: BLE001 - the card names the fault
                details={'state':'failed','message':str(error)[:300],'fields':{}}
            # Every identity reading carries the mode it was read in and the moment it was
            # read. Without that stamp a page cannot tell a value read now from a value read
            # in another mode a minute ago, and prints the second as if it were the first.
            details=dict(details); details['mode']=mode
            details['at']=datetime.now().isoformat(timespec='seconds')
            # The bootrom's own ECID and serial, kept so the Normal-mode read of the same phone
            # can be checked against them: the two modes have been seen to print one bit apart.
            self._recovery_identity={'serial':str((details.get('fields') or {}).get('SRNM') or ''),
                                     'ecid':str((details.get('fields') or {}).get('ECID') or '')}
            with self._lock:
                self._recovery_details=details;self._device_details=None
                self._details_for=(str(root),mode)
            return
        if mode!='booted':
            with self._lock:
                if self._details_for is not None:self._details_for=None;self._device_details=None;self._recovery_details=None
            return
        with self._lock:
            if self._busy:return
            if self._details_for==(str(root),mode):return
            # A failure is not cached as an answer. A phone that was locked or had not
            # trusted this computer a minute ago will answer once it is unlocked, and the
            # card has to pick that up on its own; the delay only stops a spawn every tick.
            if time.time()<self._details_retry_at:return
        try:
            details=x.device_details(root)
            fields=details['fields']
            row=devicetable.by_product(fields.get('product',''))
            # chip_name() answers with the name, its source and whether the source confirms it;
            # the card shows the name. Assigning the dictionary itself printed "[object Object]"
            # in the chip row, which is what a technician saw on 1.16.0.
            named=(devicetable.chip_name(row.get('chip','')) if row else None) or {}
            chip=named.get('name','') or ''
            # The cycle count is not a field the engine reports at all, so it can never be
            # filled: counting it as a field the phone withheld made every read look partial.
            # The cellular rows are optional by hardware: a single-SIM phone has no second IMEI
            # and a phone with no SIM has no ICCID, so their absence is not a partial read.
            reportable={key:value for key,value in fields.items()
                        if key not in ('cycles','storage_reclaimable','battery_serial')
                        +tuple(x.OPTIONAL_KEYS)}
            filled=sum(1 for value in reportable.values() if value)
            # The battery's own counters, read here so the card shows them: the cycle count and
            # the capacity ratio are what the card called "not available in this mode" before.
            battery=battery_brief(self._paths.get('engine'))
            fields['cycles']='' if battery.get('cycle_count') is None else str(battery['cycle_count'])
            # The battery's serial comes from the same battery read, not from the identity
            # answer: it is the entry's own Serial string. It is carried in the fields so the
            # record can compare it like the board's and the modem's.
            fields['battery_serial']=battery.get('battery_serial') or ''
            # The gauge's counters and the charger's profile ride in the same fields dictionary, so
            # the record compares them across visits the way it compares the serials: a cycle count
            # that moved and a capacity that fell are what a second visit is for. The three live
            # numbers go too, stored with the moment they were taken and never compared.
            _adapter=battery.get('adapter') or {}
            for _name,_value in (('cycle_count',battery.get('cycle_count')),
                                 ('design_capacity',battery.get('design_capacity')),
                                 ('full_charge_capacity',battery.get('full_charge_capacity')),
                                 ('voltage_mv',battery.get('voltage')),
                                 ('current_ma',battery.get('amperage')),
                                 ('temperature_c',battery.get('temperature_celsius')),
                                 ('adapter_watts',_adapter.get('watts')),
                                 ('adapter_family',_adapter.get('family'))):
                fields[_name]='' if _value is None else str(_value)
            card={'state':'ok' if filled==len(reportable) else 'partial','message':'','fields':fields,
                  'mode':mode,'at':datetime.now().isoformat(timespec='seconds'),
                  'udid':details['udid'],'model_name':devicenames.marketing_name(fields.get('product','')),'chip':chip,
                  'battery':battery}
        except Exception as error:  # noqa: BLE001 - see below
            # Anything at all, not only the errors the read is expected to raise: a fault
            # after the mode was read used to escape here, die in the watcher's own catch,
            # and leave the card empty with no line anywhere saying why. The card now names
            # the fault instead, and the console keeps the text for a report.
            with self._lock:
                code=getattr(error,'code','')
                message=str(error)[:300] or type(error).__name__
                if not code:
                    message=self._tr('Не удалось прочитать данные телефона: {error}',error=message)
                self._details_retry_at=time.time()+self.DETAILS_RETRY_SECONDS
                previous=self._device_details if isinstance(self._device_details,dict) else None
                kept=(previous or {}).get('fields') or {}
                if kept:
                    # A reading that succeeded once is not wiped by a later failure: it stays on
                    # screen and is marked stale, with the reason, so a technician sees the last
                    # known state instead of a card full of dashes.
                    self._device_details={**previous,'stale':True,'stale_message':message}
                else:
                    self._device_details={'state':'untrusted' if code in ('untrusted','locked') else 'unavailable','message':message,'fields':{}}
                self._write(message,'warn')
            return
        with self._lock:
            self._recovery_details=None
            # Only now is the read recorded as done: a fault while the card was being built
            # used to leave the phone marked as already read, so it was never read again.
            self._device_details=card
            # The charging card shows the same numbers this read just took, with the mode and the
            # moment on them; reading them again a second later would spawn the same tools twice.
            self._power=battery
            self._details_for=(str(root),mode)
            self._details_retry_at=0.0
        # What this phone looked like, kept in one local file so that the next time it comes in
        # there is something to compare it with. A fault in the record is logged and never costs
        # the technician the reading he asked for. The bootrom's ECID goes with it when the
        # Recovery read named the same serial, so the record keeps the chip's own value.
        self._booted_identity={'serial':str(fields.get('serial') or ''),
                               'ecid':str(fields.get('ecid') or '')}
        self._record_read(card['fields'], confirmed_ecid=self._confirmed_ecid(fields.get('serial')),
                          mode=mode)

    def _confirmed_ecid(self, serial):
        """The bootrom's ECID for this serial, when a Recovery read printed both.

        Only for the same serial: an ECID from another phone is not evidence about this one, and
        the bootrom's value is worth keeping precisely because it is not iOS's.
        """
        recovery=getattr(self,'_recovery_identity',{}) or {}
        if not serial or str(recovery.get('serial') or '')!=str(serial):
            return ''
        return str(recovery.get('ecid') or '')

    def _record_read(self, fields, confirmed_ecid='', mode=''):
        """Put one reading into the local record. Never raises: the card is what he came for."""
        try:
            return devicerecord.remember(fields, source='ideviceinfo',
                                         confirmed_ecid=confirmed_ecid or '', mode=mode)
        except devicerecord.RecordError as error:
            self._write(str(error), 'warn')
        except Exception as error:  # noqa: BLE001 - the record is a convenience, not the job
            self._write(self._tr('Запись устройства не сохранена: {error}', error=str(error)[:200]), 'warn')
        return None

    def device_record_check(self):
        """Read the phone again and compare it with the record, storing this read as it goes.

        The read is the same one the details page makes, so the record can never hold a value
        the page would not show: one answer from the phone, two uses of it.
        """
        with self._lock:
            if self._busy:
                return {'ok': False, 'error': self._tr('Дождитесь завершения операции.')}
        # Same gate as the page: the record is a comparison of Normal-mode readings, so a phone
        # in Recovery or DFU is told so instead of being read and found empty.
        mode = str((self._watch or {}).get('mode') or '')
        if mode and mode != 'booted':
            return {'ok': False, 'mode': mode,
                    'error': self._tr('Недоступно в текущем режиме: записи сравниваются только '
                                      'на загруженном телефоне.')}
        root = self._paths['engine']
        try:
            details = x.device_details(root)
        except ValueError as error:
            return {'ok': False, 'error': self._tr(str(error))}
        except Exception as error:  # noqa: BLE001 - the card names whatever the phone answered
            return {'ok': False, 'error': str(error)[:300]}
        try:
            result = devicerecord.remember(details['fields'], source='ideviceinfo',
                                           confirmed_ecid=self._confirmed_ecid(
                                               details['fields'].get('serial')), mode=mode)
        except devicerecord.RecordError as error:
            return {'ok': False, 'error': self._tr(str(error))}
        self._write(result['sentence'], 'ok')
        return {'ok': True, 'result': result}

    def device_record_snapshots(self, serial=''):
        """The readings the record kept for one phone, newest first."""
        try:
            return {'ok': True, 'result': devicerecord.snapshots(serial)}
        except devicerecord.RecordError as error:
            return {'ok': False, 'error': self._tr(str(error))}

    def device_record_compare(self, serial='', first='', second=''):
        """Two snapshots of one phone, compared by the record's own engine.

        The times are the ones the page prints. With none named the last two readings are
        compared, which is what a second visit asks for.
        """
        try:
            result = devicerecord.compare_snapshots(serial, first or '', second or '')
        except devicerecord.RecordError as error:
            return {'ok': False, 'error': self._tr(str(error))}
        if result.get('ok'):
            self._write(result['sentence'], 'ok')
        return {'ok': True, 'result': result}

    def device_record_list(self, query=''):
        """Every device in the record, narrowed by one search string."""
        try:
            return {'ok': True, 'result': devicerecord.listing(query=query or '')}
        except devicerecord.RecordError as error:
            return {'ok': False, 'error': self._tr(str(error))}

    def device_record_forget(self, serial):
        """Remove one device from the record."""
        try:
            result = devicerecord.forget(serial)
        except devicerecord.RecordError as error:
            return {'ok': False, 'error': self._tr(str(error))}
        if result['removed']:
            self._write(self._tr('Запись {serial} удалена.', serial=result['serial']), 'ok')
        return {'ok': True, 'result': result}

    def device_record_clear(self):
        """Delete the record file. The page asks twice; this method does not ask at all."""
        try:
            result = devicerecord.clear()
        except devicerecord.RecordError as error:
            return {'ok': False, 'error': self._tr(str(error))}
        if result['count'] is None:
            self._write(self._tr('Записи удалены.'), 'ok')
        else:
            self._write(self._tr('Записи удалены: {n}.', n=result['count']), 'ok')
        return {'ok': True, 'result': result}

    def _closing(self):
        # The bus watcher holds a hidden window and a thread: it goes when the window does,
        # not when the process is torn down around it.
        watch=getattr(self,'_usb_watch',None)
        if watch:
            try:watch.stop()
            except Exception:pass
        with self._lock:return not self._busy

def main():
    import webview
    # The language the technician chose, before anything can speak to him: the boxes below are
    # shown before Studio() exists, and until it is built the catalogue still answers in its
    # source language.
    speak_early_language()
    # Prevent simultaneous operations in two instances on the same Windows session.
    mutex=None;kernel=None
    if os.name=='nt':
        import ctypes
        from ctypes import wintypes
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.CreateMutexW.argtypes=[ctypes.c_void_p,wintypes.BOOL,wintypes.LPCWSTR]
        kernel.CreateMutexW.restype=wintypes.HANDLE
        kernel.CloseHandle.argtypes=[wintypes.HANDLE]
        mutex=kernel.CreateMutexW(None,False,'HDRecovery.2026')
        if not mutex:raise OSError(ctypes.get_last_error(),'Cannot create application mutex')
        if ctypes.get_last_error()==183:
            kernel.CloseHandle(mutex)
            ctypes.windll.user32.MessageBoxW(None,i18n.t('HD Recovery уже запущен.'),'HD Recovery',0x40)
            return
    if runtime_missing():
        _refuse_without_runtime()
        return
    _log_pywebview()
    try:
        api=Studio(); url=_page_url(ui_html(),api._language)
        w=webview.create_window('HD Recovery',url=url,js_api=api,width=1400,height=900,min_size=(1050,720),background_color='#edf6ff')
        api._window=w;w.events.closing+=api._closing
        loaded=threading.Event();w.events.loaded+=lambda *_: loaded.set()
        api.check_updates()
        # The updater installs an exe and leaves the payload as it was, so a tool this build can
        # use would never arrive on a machine that updates that way. The engine brings itself up
        # to date here, once, without a dialog and without touching a folder he chose.
        api.engine_self_check()
        webview.start(func=_watch_first_paint,args=(loaded,),gui='edgechromium' if os.name=='nt' else None,debug=False)
    finally:
        if mutex:kernel.CloseHandle(mutex)
if __name__=='__main__':
    try:
        if len(sys.argv)==3 and sys.argv[1]=='--self-test':
            from selftest import run_selftest
            sys.exit(run_selftest(Path(sys.argv[2])))
        main()
    except Exception:
        c.DATA.mkdir(parents=True,exist_ok=True);(c.DATA/'startup-error.txt').write_text(traceback.format_exc(),encoding='utf-8');raise
