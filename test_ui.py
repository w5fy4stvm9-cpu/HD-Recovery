"""Chromium integration test of real JS/Python bridge behavior; no USB or writes."""
if __name__ != '__main__':
    # A browser test that runs on import; CI runs it as `python test_ui.py`. Keep it out of unittest discovery.
    import unittest
    raise unittest.SkipTest('run directly: python test_ui.py')
from pathlib import Path
from playwright.sync_api import sync_playwright
from app import Studio, ui_html
from test_backupdata import build_backup
from test_backup_types import add_rows, make_sms, make_calls
import json as _json
from extensions import panic_analysis
import egyptreg
import os
import tempfile
_tmp=tempfile.TemporaryDirectory()
import core as c

def pick_language(p, code):
    """One button, then the list: the top bar no longer carries seven segments.

    The render that applies a language also closes the menu, so the next open can land
    on a menu that is shutting. Wait for the choice to take effect before returning, and
    give the open a couple of tries rather than assuming the click found it closed."""
    item=p.locator('#lang-menu [data-lang=' + code + ']')
    for _ in range(6):
        if p.locator('#lang-menu').is_hidden():
            p.locator('#lang-button').click()
        try:
            # A bounded click: the menu can close between the visibility check and the
            # click when a render lands, and the default 30 s wait turns that into a hang.
            item.click(timeout=2000)
            p.wait_for_function("document.documentElement.lang.toLowerCase().startsWith("+repr(code)+")",timeout=5000)
            return
        except Exception:
            p.wait_for_timeout(200)
    raise SystemExit('test_ui: the language menu would not stay open for ' + code)

c.DATA=Path(_tmp.name)

_CAT=_json.loads((c.BASE/'translations.json').read_text(encoding='utf-8'))
_LANGS=[entry['code'] for entry in _CAT['languages']]
def tr(source, lang):
    """The catalogue's own copy. A test that freezes a wording starts lying the day the wording improves."""
    value=_CAT['strings'][source].get(lang)
    return value or source
def agreement_text(lang):
    f=c.BASE/('agreement.txt' if lang=='ru' else 'agreement.'+lang+'.txt')
    return ' '.join(f.read_text(encoding='utf-8-sig').split())
def browser_path():
    """An installed Chrome when there is one; otherwise None, and Playwright uses its own."""
    for path in [os.environ.get('CHROMIUM'),'/usr/bin/chromium','/usr/bin/chromium-browser','/usr/bin/google-chrome','/opt/google/chrome/chrome']:
        if path and Path(path).exists(): return path
    return None

s=Studio()
with sync_playwright() as pw:
    launch={'headless':True,'args':['--no-sandbox']}
    found=browser_path()
    if found: launch['executable_path']=found
    try:
        browser=pw.chromium.launch(**launch)
    except Exception as exc:
        raise SystemExit('test_ui: could not start Chromium. Run: python -m playwright install chromium\n'+str(exc).splitlines()[0])
    # The shipped CSP forbids eval. Playwright evaluates every string expression with eval, so the
    # harness context bypasses CSP; the policy itself is checked below on a context that does not.
    import re as _re
    _csp=_re.search(r'Content-Security-Policy"\s+content="([^"]*)"',ui_html()).group(1)
    assert "'unsafe-eval'" not in _csp, 'the page must not need unsafe-eval'
    assert "connect-src 'none'" in _csp and "default-src 'none'" in _csp, _csp
    # The device card hands the page a file name in the folder the page itself is opened from,
    # and the page loads it as an image. 1.24.2 shipped `img-src data:` alone, so the policy
    # refused every wallpaper, the card drew a broken placeholder and no test could see it: every
    # browser test here bypasses the CSP, and the strict context below never asks for a picture.
    _img = _re.search(r"img-src([^;]*);", _csp)
    assert _img and 'file:' in _img.group(1), 'the card sets a file name, so the policy must allow file: images: ' + _csp
    _strict=browser.new_context(viewport={'width':1400,'height':900}).new_page(); _violations=[]
    _strict.on('console',lambda m:_violations.append(m.text) if 'Content Security Policy' in m.text else None)
    _strict.on('pageerror',lambda e:_violations.append(str(e)) if 'Content Security Policy' in str(e) else None)
    _strict.set_content(ui_html()); _strict.wait_for_timeout(800)
    assert not _violations, 'CSP violations while the page loads: '+repr(_violations[:3])
    _strict.context.close()
    p=browser.new_context(viewport={'width':1400,'height':900},bypass_csp=True).new_page(); errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
    # The real bridge is the Studio object itself (js_api=api), so the stub mirrors it rather
    # than a hand-written list that goes stale the moment a page is added.
    bridge=[n for n in dir(s) if not n.startswith('_') and callable(getattr(s,n))]
    methods={n:getattr(s,n) for n in bridge}
    p.expose_function('bridge',lambda m,a:methods[m](*a))
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:Object.fromEntries("+__import__('json').dumps(bridge)+".map(k=>[k,(...a)=>window.bridge(k,a)]))}; window.dispatchEvent(new Event('pywebviewready'))")
    # With no prepared engine the device line names the engine, not the cable, so the idle
    # text is one of two honest sentences and never a claim about USB on its own.
    p.wait_for_function("['Not connected','Engine not prepared'].includes(document.querySelector('[data-val=device]').textContent.trim())")
    assert p.locator('[data-action=demo]').count()==0
    assert p.locator('[data-restore]').first.is_disabled()
    for key in ['device','firmware','logs','recovery','settings','diagnostics','panic','errors','boot','console','apps','backup','history','updates','standard','dashboard', 'records']:
        p.locator('[data-page='+key+']').click(); assert p.locator('[data-view='+key+']').is_visible()
    # Every page carries the mark its own danger justifies, and the mark is drawn:
    # a red square for the pages that erase, an amber triangle for the ones that
    # change the phone, nothing for the ones that only read.
    expected_risk={'recovery':'wipe','dashboard':'wipe','console':'change','device':'change',
                   'standard':'change','syscfg':'change','purple':'change'}
    # Every button in the menu, in the order the menu shows them: a page that enters or leaves
    # Recovery, restarts the phone or writes to it carries its mark, and a page that only reads
    # carries none. Walking the menu instead of a list typed here is what keeps the two in step.
    for key in p.evaluate("()=>[...document.querySelectorAll('.side [data-page]')].map(b=>b.dataset.page)"):
        want=expected_risk.get(key,'read')
        got=p.evaluate("(k)=>{const n=document.querySelector('.nav[data-page='+k+']');const cs=getComputedStyle(n,'::before');"
                       "return {risk:n.dataset.risk, drawn:cs.content!=='none'&&cs.content!=='normal', shape:'polygon'===cs.clipPath.slice(0,7)?'triangle':(cs.borderRadius==='1px'?'square':'other')}}", key)
        assert got['risk']==want, (key, got['risk'], want)
        if want=='read':
            assert not got['drawn'], (key, 'a read-only page must render no risk mark')
        else:
            assert got['drawn'], (key, 'a page that can change or erase the phone must show its mark')
            assert got['shape']==('square' if want=='wipe' else 'triangle'), (key, got['shape'])
    # Errors view: a pasted log line is answered, and the restore stays gated by the plan only.
    p.locator('[data-page=errors]').click()
    p.fill('#error-input','error 4013 while writing filesystem, then error -9800')
    p.locator('[data-errors-check]').click(); p.wait_for_selector('.error-card')
    assert p.locator('.error-card').count()==2
    assert '4013' in p.locator('[data-errors-result]').inner_text()
    assert p.locator('.error-card').first.locator('.error-domain').count()>=3
    p.fill('#error-input','9999'); p.locator('[data-errors-check]').click()
    p.wait_for_function("document.querySelector('[data-errors-result]').textContent.includes('9999')")
    assert p.locator('[data-restore]').first.is_disabled(), 'a lookup must not unlock a restore'
    # NAND view: the field answers from the first characters, and a picked row is read.
    # 1.21.0 shipped without the table this page reads, so the page is also the proof that the
    # file is in the bundle: with no record, the list would stay empty and the read would say so.
    p.locator('[data-page=nand]').click(); assert p.locator('[data-view=nand]').is_visible()
    p.fill('#nand-input','K5A4RB6')
    p.wait_for_function("()=>[...document.querySelectorAll('[data-nand-suggest] .nand-option-code')].some(e=>e.textContent==='K5A4RB6302CA12304')",timeout=5000)
    first=p.locator('[data-nand-suggest] .nand-option').first
    assert 'GB' in first.inner_text() and 'BGA315' in first.inner_text(), first.inner_text()
    p.keyboard.press('ArrowDown'); p.keyboard.press('Enter')
    p.wait_for_selector('[data-nand-result] .nand-row',timeout=5000)
    picked=p.locator('[data-nand-result] .nand-row').first.inner_text()
    assert 'K5A4RB6302CA12304' in picked and '256 GB' in picked, picked
    assert p.locator('[data-nand-suggest] .nand-option').count()==0, 'the list closes on a pick'
    # The old way still works: the whole number, then the button.
    p.fill('#nand-input','K5A4CG1685'); p.locator('[data-nand-read]').click()
    p.wait_for_function("document.querySelector('[data-nand-result] .nand-row').textContent.includes('K5A4CG1685')",timeout=5000)
    typed=p.locator('[data-nand-result] .nand-row').first.inner_text()
    assert '256 GB' in typed, typed
    # The NAND_Query matrix: his own table, inside the page, with its key under it. It is
    # asked for once, the first time the NAND page opens, and drawn from the file the build
    # ships; a copy without that file says which file it looked for instead of drawing an
    # empty table, which would read as "no chip fits anything".
    p.wait_for_function("document.querySelectorAll('[data-nm-table] tbody tr').length>400",timeout=15000)
    assert p.locator('[data-nm-table] tbody tr').count()==454, 'every row his sheet holds'
    assert p.locator('[data-nm-table] thead th').count()==20, 'six chip columns and the fourteen phone/iPad families'
    assert p.locator('[data-nm-table] tbody .nm-cell').count()==970, 'the cells his sheet fills'
    cell=''.join(p.locator('[data-nm-table] tbody .nm-cell').first.inner_text().split())
    assert cell in ('R✓F✓','R✓F✗','R✗F✗'), cell
    assert '454' in p.locator('[data-nm-count]').inner_text()
    # A part number narrows the table to the rows that carry it, and the count says how many.
    p.fill('#nm-search','H23Q'); p.wait_for_timeout(400)
    narrowed=p.evaluate("()=>[...document.querySelectorAll('[data-nm-table] tbody tr')].filter(r=>!r.hidden).length")
    assert 0<narrowed<454, narrowed
    assert str(narrowed) in p.locator('[data-nm-count]').inner_text()
    # One of the filters the page offers, then the reset that puts every row back.
    p.fill('#nm-search',''); p.locator('[data-nm-filter=type]').select_option('S6E'); p.wait_for_timeout(300)
    types=set(p.evaluate("()=>[...document.querySelectorAll('[data-nm-table] tbody tr')].filter(r=>!r.hidden).map(r=>r.children[3].textContent.trim())"))
    assert types=={'S6E'}, types
    p.locator('[data-nm-reset]').click(); p.wait_for_timeout(300)
    assert p.evaluate("()=>[...document.querySelectorAll('[data-nm-table] tbody tr')].filter(r=>!r.hidden).length")==454
    # "Only rows with matrix data" is exactly that: a row that would arrive with every cell
    # empty is not offered as a row with a matrix.
    p.locator('[data-nm-only]').check(); p.wait_for_timeout(300)
    assert p.evaluate("()=>[...document.querySelectorAll('[data-nm-table] tbody tr')].filter(r=>!r.hidden&&!r.querySelector('.nm-cell')).length")==0
    assert p.evaluate("()=>[...document.querySelectorAll('[data-nm-table] tbody tr')].filter(r=>!r.hidden).length")>100
    p.locator('[data-nm-only]').uncheck(); p.wait_for_timeout(300)
    # The Mac families are the same table's other group, one checkbox away.
    p.locator('[data-nm-mac]').check(); p.wait_for_timeout(600)
    assert p.locator('[data-nm-table] thead th').count()==25
    p.locator('[data-nm-mac]').uncheck(); p.wait_for_timeout(600)
    assert p.locator('[data-nm-table] thead th').count()==20
    # The key under the table names both marks and the empty cell.
    legend=p.locator('[data-nm-legend]').inner_text()
    assert 'R ✓' in legend and 'F ✓' in legend and tr('неизвестно','en') in legend, legend
    # Log check view: a pasted log is walked in order, and the restore stays gated by the plan only.
    p.locator('[data-page=logs]').click()
    assert p.locator('[data-view=logs]').is_visible()
    p.fill('#log-input','ProductType: iPhone12,1\nProduct BuildVersion: 21C62\nProduct Version: 17.2\nCheckpoint started id: 0x680 (read_new_os_build_version)\nCheckpoint FAILURE id: 0x6A6 result=100: [0]D(failed to install splat)\nCheckpoint FAILURE id: 0x648 result=0: [0]D(failed to install splat)\nCongratulations! Flashing completed successfully!\n')
    p.locator('[data-log-check]').click(); p.wait_for_selector('.log-row')
    assert p.locator('.log-row').count()>=3
    log_text=p.locator('[data-log-result]').inner_text()
    assert '0x06A6' in log_text and '21C62' in log_text
    assert p.locator('.stop-card').count()==1
    assert p.locator('.stop-card').inner_text().count('0x06A6')>=1
    assert p.locator('[data-restore]').first.is_disabled(), 'a log check must not unlock a restore'
    # the stop point hands its error over to the Errors view
    p.locator('.stop-card button').first.click(); p.wait_for_selector('.error-card')
    assert p.locator('[data-view=errors]').is_visible() and p.locator('.error-card').count()>=1
    p.locator('[data-page=logs]').click(); p.locator('[data-log-clear]').click()
    assert p.locator('.log-row').count()==0
    # The phone's own restore record: the previous exit status and its panic log, and
    # "not reported" when the log carries no record at all. It has to appear even in a
    # log with no checkpoint lines, which is the log of a phone that will not boot.
    p.fill('#log-input','21:35:12.500    <Info> Previous restore exit status: 0\n21:35:12.502    <Info> Panic log is available:\npanic(cpu 0 caller 0xfffffff0273d4a10): "userspace watchdog timeout"\nDebugger message: panic\n21:35:13.000    <Info> TSS: Requesting SHSH\n')
    p.locator('[data-log-check]').click(); p.wait_for_selector('[data-log-result] .debug-card')
    card=p.locator('[data-log-result] .debug-card').inner_text()
    assert tr('Предыдущий выход восстановления','en') in card and tr('Журнал паники с телефона','en') in card
    assert 'Debugger message: panic' in p.locator('.debug-log').inner_text()
    assert 'TSS: Requesting SHSH' not in p.locator('.debug-log').inner_text(), 'the record ends where the next engine line starts'
    assert tr('Не сообщено','en') not in card
    p.fill('#log-input','Product BuildVersion: 21C62\n')
    p.locator('[data-log-check]').click()
    p.wait_for_function("document.querySelector('[data-log-result] .debug-card')")
    assert p.locator('[data-log-result] .debug-card').inner_text().count(tr('Не сообщено','en'))==2
    assert tr('В журнале нет строк шагов','en') in p.locator('[data-log-result]').inner_text()
    p.locator('[data-log-clear]').click()
    p.locator('[data-log-check]').click(); p.wait_for_function("document.querySelector('[data-log-result]').textContent.includes('The log is empty')")
    # Console view: the app's verbs, typed, and a refused word answers instead of running.
    p.locator('[data-page=console]').click()
    assert p.locator('[data-view=console]').is_visible()
    p.fill('#console-input','help');p.locator('[data-console-run]').click()
    p.wait_for_selector('.console-entry')
    assert 'accounts' in p.locator('[data-console-out]').inner_text()
    p.fill('#console-input','errors 4013');p.locator('[data-console-run]').click()
    p.wait_for_function("document.querySelector('[data-console-out]').textContent.includes('4013')")
    p.fill('#console-input','nonsense');p.locator('[data-console-run]').click()
    p.wait_for_selector('.console-entry.bad')
    assert p.locator('.console-entry').count()==3
    assert p.locator('[data-restore]').first.is_disabled(), 'a console command must not unlock a restore'
    p.locator('[data-console-clear]').click();p.wait_for_function("document.querySelectorAll('.console-entry').length===0")
    # Accounts and contacts: read out of a local backup the way the button reads them.
    backup=build_backup(Path(_tmp.name)/'backup', encrypted=False)
    add_rows(backup,'HomeDomain','Library/SMS/sms.db',[('sms.db',make_sms)])
    add_rows(backup,'HomeDomain','Library/CallHistoryDB/CallHistory.storedata',[('CallHistory.storedata',make_calls)])
    p.evaluate("window.__backup="+repr(str(backup)))
    p.evaluate("window.pywebview.api.state=async()=>({...await window.bridge('state',[0]),paths:{...(await window.bridge('state',[0])).paths,backup:window.__backup},busy:false})")
    p.locator('[data-page=backup]').click()
    p.wait_for_function("document.querySelector('[data-path=backup]').textContent===window.__backup")
    p.locator('[data-accounts-read]').click()
    p.wait_for_selector('.account-row')
    accounts=p.locator('[data-accounts-result]').inner_text()
    assert 'owner@gmail.com' in accounts and 'Ahmed Hassan' in accounts
    assert p.locator('.contact-row').count()==3
    assert '+20 100 000 0001' in p.locator('.contact-row').first.inner_text()
    assert p.locator('[data-restore]').first.is_disabled(), 'reading a backup must not unlock a restore'
    # Panic sensor panel: a sensor-array code is mapped for the series, an iBoot number is not.
    sensor_payload=panic_analysis(_json.dumps({'product':'iPhone18,1','panicString':'SMC PANIC - ASSERTION FAILED: SMC BSC failure sensor array : 0x0 0x600000'}))
    p.locator('[data-page=panic]').click()
    p.evaluate("(payload)=>{const prev=window.pywebview.api.state;window.pywebview.api.state=async()=>{const s=await prev();return {...s,tools:{...s.tools,panic:payload},busy:false}}}",sensor_payload)
    p.wait_for_selector('[data-panic-result] .sensor-card')
    panel=p.locator('[data-panic-result]').inner_text()
    assert 'Tail flex cable' in panel and '0x600000' in panel and '17 Series' in panel, panel
    assert 'High' in panel
    iboot_payload=panic_analysis(_json.dumps({'product':'iPhone18,1','panicString':'iBoot Panic :190'}))
    p.evaluate("(payload)=>{const prev=window.pywebview.api.state;window.pywebview.api.state=async()=>{const s=await prev();return {...s,tools:{...s.tools,panic:payload},busy:false}}}",iboot_payload)
    p.wait_for_function("document.querySelector('[data-panic-result]').textContent.includes('190')")
    assert p.locator('[data-panic-result] .sensor-card').count()==0, 'an iBoot number must not render a sensor card'
    assert 'iBoot panic number' in p.locator('[data-panic-result]').inner_text()
    # The expanded reader: one checkbox per type, the size and count before anything is written,
    # then one folder per type inside a single job folder.
    p.locator('[data-page=backup]').click()
    p.wait_for_selector('[data-backup-types] input[data-type=sms]')
    assert p.locator('[data-backup-types] input').count()==9, p.locator('[data-backup-types] input').count()
    assert p.locator('[data-backup-types] input:checked').count()==9
    for key in ('accounts','contacts','photos','whatsapp','safari','notes','calendar'):
        p.uncheck('[data-backup-types] input[data-type='+key+']')
    p.locator('[data-backup-estimate]').click()
    p.wait_for_selector('[data-backup-estimate-result] .type-row')
    assert p.locator('[data-backup-estimate-result] .type-row').count()==2
    estimate=p.locator('[data-backup-estimate-result]').inner_text()
    assert 'SMS and iMessage' in estimate and 'Call history' in estimate, estimate
    assert 'Items' in estimate and 'Size' in estimate and 'ready to export' in estimate, estimate
    assert 'only an estimate' in estimate
    assert list(Path(_tmp.name).glob('backup-*'))==[], 'an estimate must not write a job folder'
    p.locator('[data-backup-export]').click()
    p.wait_for_function("document.querySelector('[data-backup-export-result]').textContent.includes('Export folder')")
    exported=p.locator('[data-backup-export-result]').inner_text()
    assert 'Exported' in exported and 'Call history' in exported, exported
    assert list(Path(_tmp.name).glob('backup-*/sms/sms.json')) and list(Path(_tmp.name).glob('backup-*/calls/calls.json'))
    assert p.locator('[data-restore]').first.is_disabled(), 'exporting a backup must not unlock a restore'
    # Boot terminal: a real capture reads as lines, the counted noise stays out of the
    # view, and a line written to the file after the attach appears on its own.
    capture=Path(_tmp.name)/'capture.log'
    capture.write_text((c.BASE/'tests'/'boot_corpus'/'restore-iphone11-ramdisk.log').read_text(encoding='utf-8'),encoding='utf-8')
    p.locator('[data-page=boot]').click()
    assert p.locator('[data-view=boot]').is_visible()
    # The copy button finishes the job: the card for the newest report, how many others
    # are in the folder, and a way back to the one before.
    p.evaluate("window.pywebview.api.state=async()=>{const s=await window.bridge('state',[0]);"
               "return {...s,tools:{...s.tools,copy_panics:{folder:'/tmp/panics',panic_files:3,analyzed:'panic-full-2.ips',others:2}},busy:false}}")
    p.locator('[data-page=panic]').click(); p.wait_for_timeout(700)
    copy_line=p.locator('[data-panic-copy]').inner_text()
    assert 'panic-full-2.ips' in copy_line and 'more in the folder' in copy_line, copy_line
    assert p.locator('[data-panic-copy] button').count()==1
    p.locator('[data-page=boot]').click()
    p.evaluate("window.pywebview.api.browse=async()=>window.bridge('boot_attach',["+repr(str(capture))+"]);"
               "window.pywebview.api.boot_state=(a)=>window.bridge('boot_state',[a]);"
               "window.pywebview.api.boot_clear=()=>window.bridge('boot_clear',[]);"
               "window.pywebview.api.boot_watch=(v)=>window.bridge('boot_watch',[v])")
    p.locator('[data-browse=capture]').click()
    # The page and the Restore-page panel are two mounts of one renderer, so every
    # assertion names the mount it means.
    p.wait_for_selector('[data-view=boot] .boot-line')
    assert p.locator('[data-view=boot] .boot-line').count()>500, p.locator('[data-view=boot] .boot-line').count()
    term=p.locator('[data-view=boot] [data-boot-out]').inner_text()
    assert 'restore-step-ids' not in term, 'a counted noise line reached the view'
    assert 'CHECKPOINT FAILURE' in term, term[-300:]
    facts=p.locator('[data-view=boot] [data-boot-summary]').inner_text()
    assert '552' in facts, facts
    # A capture that never printed the counters must say so, not print two zeros.
    assert 'no failure counters' in facts, facts
    # The counts reconcile: what is shown, what was held back and what was folded add up
    # to the whole capture, so a technician never has to wonder where lines went.
    assert 'Held back: 943' in facts and 'Folded repeats: 2' in facts, facts
    assert 'Lines in the capture: 1845' in facts, facts
    # The one line a technician reads first names the failure, and its code.
    verdict=p.locator('[data-view=boot] [data-boot-verdict]').inner_text()
    assert '0x0634' in verdict, verdict
    with capture.open('a',encoding='utf-8') as handle:
        handle.write('Entering recovery mode, starting command prompt\n')
    p.wait_for_function("document.querySelector('[data-view=boot] [data-boot-out]').textContent.includes('Entering recovery mode, starting command prompt')",timeout=8000)
    p.locator('[data-boot-clear]').click()
    p.wait_for_function("document.querySelectorAll('[data-view=boot] .boot-line').length===0")
    # His two real inputs: an iBoot panic with a stacktrace, and a sensor listing.
    real=Path(_tmp.name)/'real.log'
    real.write_text('\n'.join([
        '3a2af965d49e02c:168\t<drivers/als_eprom/als_gen_eeprom/als_gen_eeprom.c:168>',
        '',
        'iBoot Panic :: d6d8d53d72d7850a:245',
        'Board: d42lap:0xf',
        'Chip: 8030:0x11',
        'Build: RELEASE:mBoot-18000.162.10',
        'UUID: 4C4A5036-1CC5-3986-B310-81F0DA8B1D7E',
        '<drivers/apple/iic/iic.c:245>',
        'Stacktrace:',
        '---> 0x000000019c0a9850',
        '',
        'Name: accel',
        'Description: Bosch BMI282AA Accelerometer (Kobol)',
        'Installed: yes',
        'Name: compass',
        'Description: ALPS HSCDTD620A-2SA Magnetometer',
        'Installed: no',
        'OK',
    ]),encoding='utf-8')
    p.evaluate("window.pywebview.api.browse=async()=>window.bridge('boot_attach',["+repr(str(real))+"]);")
    p.locator('[data-browse=capture]').click()
    p.wait_for_function("document.querySelector('[data-view=boot] [data-boot-verdict]').textContent.includes('als_gen_eeprom')",timeout=8000)
    verdict=p.locator('[data-view=boot] [data-boot-verdict]').inner_text()
    # Both frames he arrowed are named: the driver the trace ends in, and the panic site.
    assert 'als_gen_eeprom.c:168' in verdict and 'iic.c:245' in verdict, verdict
    assert 'd6d8d53d72d7850a' in verdict, verdict
    facts=p.locator('[data-view=boot] [data-boot-summary]').inner_text()
    assert 'no failure counters' in facts, facts
    panic=p.locator('[data-boot-panic]').inner_text()
    for needle in ('d42lap','8030','mBoot-18000.162.10','4C4A5036','als_gen_eeprom.c:168','iic.c:245'):
        assert needle in panic, (needle, panic)
    # The sensor listing is a table with a state per sensor, and the missing one is a finding.
    table=p.locator('[data-boot-sensors] table')
    assert table.count()==1
    assert p.locator('[data-boot-sensors] tr[data-missing="1"]').count()==1
    assert 'compass' in p.locator('[data-boot-sensors]').inner_text()
    assert 'compass' in verdict, verdict
    # Search, filter and jump work on the rendered lines.
    p.fill('#boot-search','iic.c')
    p.wait_for_timeout(200)
    narrowed=p.evaluate("document.querySelectorAll('[data-view=boot] .boot-line:not([data-hide])').length")
    assert 0<narrowed<8, narrowed
    p.fill('#boot-search','')
    p.locator('[data-boot-filter=fault]').click(); p.wait_for_timeout(200)
    kinds=set(p.evaluate("[...document.querySelectorAll('[data-view=boot] .boot-line:not([data-hide])')].map(r=>r.dataset.kind)"))
    assert kinds and kinds<={'error','panic','panic_block','watchdog','counter','checkpoint'}, kinds
    p.locator('[data-boot-filter=all]').click()
    p.locator('[data-boot-jump]').click(); p.wait_for_timeout(200)
    assert p.locator('[data-view=boot] .boot-line[data-flash="1"]').count()==1
    # The Restore page carries the same panel, and it says plainly what it is reading.
    p.locator('[data-page=recovery]').click()
    dock=p.locator('[data-boot-dock]')
    assert dock.is_visible()
    assert dock.locator('.boot-line').count()>0
    dock.locator('.boot-dock-body [data-boot-dock-toggle]').click(); p.wait_for_timeout(200)
    assert dock.get_attribute('data-dock-open')=='0'
    assert dock.locator('.boot-dock-body').is_hidden()
    dock.locator('.boot-dock-tab').click(); p.wait_for_timeout(200)
    assert dock.get_attribute('data-dock-open')=='1'
    p.locator('[data-page=boot]').click()
    assert p.locator('[data-restore]').first.is_disabled(), 'the terminal must not unlock a restore'
    # Arabic: the panel pins its own direction, so a Latin console line stays in order.
    pick_language(p, 'ar')
    p.wait_for_function("document.documentElement.dir==='rtl'")
    p.locator('[data-page=boot]').click(); p.wait_for_timeout(400)
    direction=p.evaluate("(()=>{const c=document.querySelector('[data-view=boot] [data-boot-out]');return c?getComputedStyle(c).direction:null})()")
    assert direction=='ltr', direction
    pick_language(p, 'en')
    p.wait_for_function("document.documentElement.dir==='ltr'")
    # Arabic: every run of digits and Latin identifiers must sit in its own LTR isolation,
    # or the bidi algorithm reorders a phone number and the technician reads it wrong.
    p.evaluate("window.__bidiLeaks=(sel)=>{const root=document.querySelector(sel);if(!root)return ['no such element: '+sel];const bad=[];const w=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);"
               "while(w.nextNode()){const n=w.currentNode;if(!/[0-9]/.test(n.textContent))continue;const el=n.parentElement;if(!el)continue;"
               "if(el.closest('bdi[dir=ltr],[dir=ltr],pre,.console-out,.log,.utility-result,script,style'))continue;"
               "if(/[0-9]/.test(n.textContent)||/[A-Za-z]{2,}[^A-Za-z]{1,3}[A-Za-z]{2,}/.test(n.textContent))bad.push(n.textContent.trim().slice(0,50))}return bad}")
    p.evaluate("window.__scriptLeaks=(sel,lang)=>{const root=document.querySelector(sel);if(!root)return ['no such element'];"
               "const ranges={ru:/[\\u4e00-\\u9fff\\u0600-\\u06ff]/,en:/[\\u0400-\\u04ff\\u4e00-\\u9fff\\u0600-\\u06ff]/,"
               "zh:/[\\u0400-\\u04ff\\u0600-\\u06ff]/,ar:/[\\u0400-\\u04ff\\u4e00-\\u9fff]/,es:/[\\u0400-\\u04ff\\u4e00-\\u9fff\\u0600-\\u06ff]/,pt:/[\\u0400-\\u04ff\\u4e00-\\u9fff\\u0600-\\u06ff]/,vi:/[\\u0400-\\u04ff\\u4e00-\\u9fff\\u0600-\\u06ff]/};"
               "const re=ranges[lang];if(!re)return ['no range'];const bad=[];const w=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);"
               "while(w.nextNode()){const text=w.currentNode.textContent;const m=text.match(re);if(m)bad.push(text.trim().slice(0,50))}return bad}")
    pick_language(p, 'ar')
    p.wait_for_function("document.documentElement.dir==='rtl'")
    # The matrix in Arabic: the headings and the key are the catalogue's, a count stays its
    # own run, and no Latin cell reorders the table.
    p.locator('[data-page=nand]').click()
    p.wait_for_function("document.querySelectorAll('[data-nm-table] tbody tr').length>400",timeout=15000)
    matrix=p.locator('[data-nand-matrix]').inner_text()
    assert tr('читает и форматирует','ar') in matrix and tr('несовместимо','ar') in matrix, matrix[-400:]
    assert tr('Обозначения','ar') in matrix, matrix[-400:]
    leaks=p.evaluate("window.__bidiLeaks('[data-nand-matrix]')")
    assert leaks==[], leaks
    if os.environ.get('NAND_MATRIX_SHOT'):
        p.fill('#nm-search','H23Q'); p.wait_for_timeout(500)
        p.locator('[data-nand-matrix]').screenshot(path=os.environ['NAND_MATRIX_SHOT'])
        p.fill('#nm-search',''); p.wait_for_timeout(400)
    p.locator('[data-page=backup]').click()
    p.wait_for_selector('.contact-row')
    leaks=p.evaluate("window.__bidiLeaks('[data-accounts-result]')")
    assert leaks==[], leaks
    leaks=p.evaluate("window.__bidiLeaks('[data-backup-estimate-result]')")
    assert leaks==[], leaks
    leaks=p.evaluate("window.__bidiLeaks('[data-backup-export-result]')")
    assert leaks==[], leaks
    p.evaluate("(payload)=>{const prev=window.pywebview.api.state;window.pywebview.api.state=async()=>{const s=await prev();return {...s,tools:{...s.tools,panic:payload},busy:false}}}",sensor_payload)
    p.locator('[data-page=panic]').click()
    p.wait_for_selector('[data-panic-result] .sensor-card')
    leaks=p.evaluate("window.__bidiLeaks('[data-panic-result]')")
    # The mode read has to reach the card: the action stores its reading under tools.mode,
    # the pill names the mode, and the pull button is never a dead control that says
    # nothing. A booted phone is the only kind this card is for, so it is the case tested.
    # A theme is only done when no text sits on its own colour. This walks every visible
    # text node on the three pages a technician lives on, in every theme, and compares the
    # computed colour with the surface behind it. A gradient background counts as a surface
    # of its own, so it is skipped rather than reported as a false positive.
    p.evaluate("window.__contrastScan=(sel)=>{const root=document.querySelector(sel)||document.body;"
               "const parse=c=>{const m=c.match(/rgba?\\(([^)]+)\\)/);if(!m)return null;const v=m[1].split(',').map(Number);return {r:v[0],g:v[1],b:v[2],a:v.length>3?v[3]:1}};"
               "const lum=c=>{const f=x=>{x/=255;return x<=0.03928?x/12.92:Math.pow((x+0.055)/1.055,2.4)};return 0.2126*f(c.r)+0.7152*f(c.g)+0.0722*f(c.b)};"
               "const eff=el=>{let n=el;while(n){const cs=getComputedStyle(n);if(cs.backgroundImage&&cs.backgroundImage!=='none')return null;const bg=parse(cs.backgroundColor);if(bg&&bg.a>0.5)return bg;n=n.parentElement}return {r:255,g:255,b:255,a:1}};"
               "const bad=[];const w=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);"
               "while(w.nextNode()){const t=w.currentNode.textContent.trim();if(!t)continue;const el=w.currentNode.parentElement;if(!el)continue;"
               "const cs=getComputedStyle(el);if(cs.visibility==='hidden'||cs.display==='none')continue;const r=el.getBoundingClientRect();if(!r.width||!r.height)continue;"
               "const fg=parse(cs.color);const bg=eff(el);if(!fg||!bg)continue;const a=lum(fg),b=lum(bg);const ratio=(Math.max(a,b)+0.05)/(Math.min(a,b)+0.05);"
               "if(ratio<1.6)bad.push(t.slice(0,40)+' :: '+ratio.toFixed(2))}return bad}")
    for _theme in ('dark', 'light', 'violet'):
        p.evaluate("t=>{document.documentElement.dataset.theme=t}", _theme)
        for _page in ('dashboard', 'panic', 'logs'):
            p.locator('[data-page=%s]' % _page).click(); p.wait_for_timeout(350)
            _bad = p.evaluate("window.__contrastScan('[data-view=%s]')" % _page)
            assert _bad == [], (_theme, _page, _bad)
    p.evaluate("document.documentElement.dataset.theme='dark'")
    p.locator('[data-page=dashboard]').click()
    pick_language(p, 'en')
    import tempfile as _tf
    from unittest.mock import patch as _patch
    import core as _c
    _eng = _tf.TemporaryDirectory()
    _bin = Path(_eng.name) / 'deps' / 'bin'; _bin.mkdir(parents=True)
    (_bin / 'irecovery.exe').write_bytes(b'')
    def _fake(args, env=None, timeout=None):
        a = [str(x) for x in args]
        if a and a[0].endswith('irecovery.exe'): return 1, 'ERROR: Unable to find device'
        if a and a[0].endswith('idevice_id.exe'): return 0, 'aabbccdd' * 5
        return 1, ''
    with _patch.object(_c, 'command', _fake):
        s._paths['engine'] = _eng.name
        s._tools.pop('mode', None)
        p.locator('[data-page=panic]').click()
        p.locator('[data-utility=mode_check]').first.click()
        p.wait_for_function("document.querySelector('[data-pull-pill]').textContent.trim()===" + repr(tr('Режим Normal', 'en')), timeout=10000)
        # Two attributes, two meanings: disabled follows a call in flight, aria-disabled says
        # whether the app will act on the press at all. The wait above clears with the first,
        # and the mode that clears the second lands in a later render, so the assertion reads
        # whatever that frame left behind. Wait for the page to say the press is live, then
        # assert it: the markup starts the button at aria-disabled="true", so "live" is always
        # the word false and never an absent attribute.
        # Decided and read in one evaluate: the attribute is written by every render, and a
        # render can land between a wait and a later read. The page has to be idle (aria-busy
        # is its own statement that a call is in flight) and the button live at the same
        # moment, and the value that decided is the value asserted, so a re-gate afterwards
        # fails the run with both values instead of hiding behind a fresh read.
        live = p.evaluate("""()=>new Promise(resolve=>{
          const started=performance.now();
          (function look(){
            const b=document.querySelector('[data-utility=panic_pull]');
            const busy=document.body.getAttribute('aria-busy')==='true';
            const value=b?b.getAttribute('aria-disabled'):null;
            if(b&&!busy&&value==='false')return resolve({ok:true,value:value,busy:busy});
            if(performance.now()-started>10000)return resolve({ok:false,value:value,busy:busy});
            setTimeout(look,25)})()})""")
        assert live['ok'], ('a booted phone must leave the pull button live; the page said '
                            'aria-disabled=%r with aria-busy=%r' % (live['value'], live['busy']))
        assert 'mode_check' not in s._tools, 'the reading must land under tools.mode, not under the action name'
        s._paths['engine'] = ''
        s._tools.pop('mode', None)
    _eng.cleanup()

    assert leaks==[], leaks
    for lang in _LANGS:
        pick_language(p, lang)
        p.wait_for_function("document.documentElement.lang.startsWith("+repr(lang)+")")
        p.wait_for_timeout(300)
        leaks=p.evaluate("window.__scriptLeaks('[data-view=panic]',"+repr(lang)+")")
        assert leaks==[], (lang, leaks)
        if lang=='ru':
            sidebar=p.locator('.side').inner_text()
            # The menu is read in groups now, so the words a Russian technician sees are the six
            # group labels and the two page names that stay in English on purpose.
            for token in (tr(k,'ru') for k in ('Подключение и определение','Восстановление и прошивка',
                                               'Диагностика','Данные и копии','Дополнительно','Программа',
                                               'Smart Diagnostics','Panic Analyzer')):
                assert token in sidebar, (token, sidebar)
            tall=p.locator('[data-page=recovery]').bounding_box()['height']
            short=p.locator('[data-page=settings]').bounding_box()['height']
            assert abs(tall-short)<=2, (tall, short)
        if lang=='ar':
            head=p.locator('[data-panic-result] .sensor-head').first.inner_text()
            assert head.startswith('0x600000'), head
            p.locator('[data-page=apps]').click();p.wait_for_timeout(300)
            card=p.evaluate("(()=>{const c=[...document.querySelectorAll('.console')].filter(x=>x.getBoundingClientRect().height>0)[0];return c?{dir:getComputedStyle(c).direction,text:c.textContent.trim()}:null})()")
            assert card and card['dir']=='ltr', card
            assert card['text'].startswith('HD Recovery'), card
            p.locator('[data-page=panic]').click()
    pick_language(p, 'ar')
    p.wait_for_function("document.documentElement.dir==='rtl'")
    photos=tr('Фото и видео','ar')
    p.wait_for_function("document.querySelector('[data-backup-types]').textContent.includes("+repr(photos)+")")
    assert photos in p.locator('[data-backup-types]').inner_text()
    assert '+20 100 000 0001' in p.locator('.contact-row').first.inner_text()
    p.locator('[data-page=logs]').click()
    p.fill('#log-input','Product BuildVersion: 21C62\nCheckpoint FAILURE id: 0x6B4 result=1113: failed to restore APFS image\n21:35:12.500    <Info> Previous restore exit status: 0\n21:35:12.502    <Info> Panic log is available:\npanic(cpu 0 caller 0xfffffff0273d4a10): "userspace watchdog timeout"\nDebugger message: panic\n')
    p.locator('[data-log-check]').click(); p.wait_for_selector('.log-row')
    leaks=p.evaluate("window.__bidiLeaks('[data-log-result]')")
    assert leaks==[], leaks
    pick_language(p, 'en')
    p.wait_for_function("document.documentElement.dir==='ltr'")
    p.locator('[data-page=settings]').click();p.locator('[data-agreement]').click();p.wait_for_selector('#agreement[open]')
    assert agreement_text('en')[:120] in ' '.join(p.locator('#agreement-copy').inner_text().split()), 'the dialog shows the agreement file, word for word'
    assert not p.locator('#agreement-accept').is_visible()
    p.locator('#agreement-close').click()
    for lang,dirn in [('en','ltr'),('zh','ltr'),('ar','rtl'),('ru','ltr')]:
        pick_language(p, lang)
        p.wait_for_function("document.documentElement.dir === "+repr(dirn))
        assert tr('Настройки',lang) in p.locator('[data-page=settings]').inner_text()
        p.locator('[data-agreement]').click();p.wait_for_selector('#agreement[open]')
        assert agreement_text(lang)[:120] in ' '.join(p.locator('#agreement-copy').inner_text().split()), lang
        p.locator('#agreement-close').click()
    # The history page answers in lines a technician can read, never as a JSON dump.
    p.locator('[data-page=history]').click();p.locator('[data-utility=history]').click()
    p.wait_for_function("document.querySelector('[data-tool-output=history]').textContent.trim()!=='—'")
    hist=p.locator('[data-tool-output=history]').inner_text()
    assert not hist.strip().startswith('{') and '"sessions"' not in hist, hist[:120]
    assert p.locator('[data-standard-restore]').is_disabled()
    # Simulate a ready plan without performing any USB or write operation.
    p.locator('[data-page=dashboard]').click();p.evaluate("window.pywebview.api.state=async()=>({...await window.bridge('state',[0]),ready:true,busy:false})");p.wait_for_function("!document.querySelector('[data-restore]').disabled");p.locator('[data-restore]').first.click();p.wait_for_selector('#agreement[open]');assert p.locator('#agreement-accept').is_disabled();p.locator('#agreement-check').check();assert p.locator('#agreement-accept').is_enabled();p.locator('#agreement-close').click();assert not p.locator('#agreement').is_visible()
    # Exercise every tool button through the actual JS dispatch, without any device actions.
    p.evaluate("()=>{window.toolClicks=[];window.pywebview.api.utility=async(name)=>{window.toolClicks.push(name);return {ok:true}}}")
    # The pull button is live only when the phone's mode has been read and is Normal, so the
    # state says so here; every other tool button on the page is live regardless.
    p.evaluate("window.pywebview.api.state=async()=>({...await window.bridge('state',[0]),ready:false,busy:false,watch:{mode:'booted',pwnd:''},tools:{mode:{mode:'booted',text:'Normal mode'}}})")
    # The window polls state twice a second and re-renders the gates, so wait for the fake
    # normal-mode reading to land before clicking anything: a click that races the render
    # waits on a button that is about to be enabled and times out.
    p.wait_for_function("document.querySelector('[data-utility=enter_recovery]')&&!document.querySelector('[data-utility=enter_recovery]').disabled")
    # One slow answer is enough to gate every control for longer than any fixed guess: call()
    # ends with a state round-trip, and the page disables its controls for the length of the
    # call. This loop failed one run in three on exactly that, so the case is made certain
    # here instead of being left to the machine's mood: the next answer is held for five
    # seconds, longer than the four the old wait allowed.
    p.evaluate("()=>{const real=window.pywebview.api.state;let slow=1;window.pywebview.api.state=async()=>{if(slow-->0)await new Promise(r=>setTimeout(r,5000));return real()}}")
    skipped=[]
    # The two installer-file checks live behind one folded line on the updates page. Open every
    # folded section before the loop, so a button inside one is reachable and the loop still
    # proves that every utility control on every page can be pressed.
    p.evaluate("document.querySelectorAll('details').forEach(d=>d.open=true)")
    for key in ['diagnostics','panic','apps','backup','parts','history','updates','standard','device','firmware']:
        p.locator('[data-page='+key+']').click()
        p.evaluate("document.querySelectorAll('details').forEach(d=>d.open=true)")
        buttons=p.locator('[data-view='+key+'] [data-utility]')
        for i in range(buttons.count()):
            b=buttons.nth(i);name=b.get_attribute('data-utility')
            # The window polls state twice a second and updateButtons disables every control
            # while a call is in flight, so a button read between two renders looks gated when
            # it is only busy. Give the loop its own frame before deciding, and a button that
            # stays disabled is still a skip and still fails the run below.
            # The page says when a call is in flight: updateButtons marks the body aria-busy
            # and disables every control from the same value, and call() ends with a state
            # round-trip. Wait for that statement to clear and read the gate after it. The
            # four seconds this used to allow were a guess at how long a round-trip takes;
            # one slow answer made the loop call a live button gated and fail the run.
            # The control this loop pressed, in the page it pressed it on. A document-wide
            # selector found the first match with that name, which for exit_recovery is the
            # dashboard's button - one the device card hides and disables unless the phone is in
            # Recovery - so the sweep waited on a control it had not pressed and called a live
            # card button gated.
            try:
                p.wait_for_function("([view,n])=>{if(document.body.getAttribute('aria-busy')==='true')return false;"
                                    "const e=document.querySelector('[data-view=\"'+view+'\"] [data-utility=\"'+n+'\"]');"
                                    "return !!e&&!e.disabled}",arg=[key,name],timeout=20000)
            except Exception as error:
                raise AssertionError('%s never came live; the page says %s'%(name,p.evaluate("()=>({busy:document.body.getAttribute('aria-busy'),working:(typeof working==='undefined'?null:working),state:!!state,state_busy:state?state.busy:null})"))) from error
            if not b.is_enabled():
                # A button the app refuses in this state must say why in its own words, and
                # clicking it would only hang: the gate is the behaviour, not an accident.
                assert b.get_attribute('title'),name+' is disabled with no reason given'
                skipped.append(name);continue
            b.click();p.wait_for_function("window.toolClicks.includes("+repr(name)+")")
    # With a phone in Normal mode every tool button is live, so nothing may have been skipped.
    assert not skipped,skipped
    expected=set(p.locator('[data-utility]').evaluate_all('(nodes)=>nodes.map(n=>n.dataset.utility)'))
    assert set(p.evaluate('window.toolClicks'))==expected,(expected,p.evaluate('window.toolClicks'))
    p.locator('[data-page=updates]').click()
    p.evaluate("window.pywebview.api.state=async()=>({...await window.bridge('state',[0]),tools:{updates:{latest:'v1.2.3',current:'1.19.0',newer:true,verified:true,prerelease:true,status:'update_available'}},busy:false})")
    p.wait_for_function("document.querySelector('[data-update-state]').textContent.includes('1.2.3')")
    for lang in ('en','zh','ar','ru'):
        pick_language(p, lang)
        p.wait_for_function("document.querySelector('[data-update-state]').textContent.includes('1.2.3')")
        sentence=p.evaluate("()=>document.querySelector('[data-update-state]').textContent")
        assert sentence and '1.2.3' in sentence,(lang,sentence)
    # The refusal is the same sentence in every language, and it never offers an install.
    p.evaluate("window.pywebview.api.state=async()=>({...await window.bridge('state',[0]),tools:{updates:{latest:'v1.2.3',current:'1.19.0',newer:true,verified:false,status:'unverified_release'}},busy:false})")
    pick_language(p,'ru')
    p.wait_for_function("document.querySelector('[data-update-state]').textContent.includes('не прошёл проверку подписи')")
    assert p.locator('[data-update-install]').is_hidden()
    assert p.locator('[data-update-stage]').is_hidden()
    # A found log keeps each run in its own direction, so a date stays day before time
    # and a path keeps its leading slash in Arabic.
    p.evaluate("""()=>{const real=window.pywebview.api.state;window.pywebview.api.state=async()=>{const s0=await real();
      return {...s0,logs:[{date:'12.12 20:43',name:'iPhone12,1_17.2_update.log',kind:'suspected',build:'21C62',path:'/tmp/x/iPhone12,1_17.2_update.log'}]}}}""")
    p.locator('[data-page=logs]').click()
    p.wait_for_selector('.logchoice')
    for lang in ('ar','en'):
        pick_language(p, lang)
        p.locator('[data-page=logs]').click(); p.wait_for_timeout(300)
        runs=p.evaluate("""()=>{const b=document.querySelector('.logchoice');return [...b.querySelectorAll('bdi')].map(x=>({text:x.textContent,dir:getComputedStyle(x).direction}))}""")
        assert runs and all(r['dir']=='ltr' for r in runs), (lang, runs)
        assert runs[0]['text']=='12.12 20:43', (lang, runs[0])
        assert runs[-1]['text'].startswith('/tmp/'), (lang, runs[-1])
    # put the update state back: the log override above replaced it
    p.evaluate("window.pywebview.api.state=async()=>({...await window.bridge('state',[0]),tools:{updates:{latest:'v1.2.3',current:'1.19.0',newer:true,verified:true,prerelease:true,status:'update_available'}},busy:false})")
    p.locator('[data-page=updates]').click()
    p.wait_for_function("document.querySelector('[data-update-state]').textContent.includes('1.2.3')")
    p.evaluate("window.releaseOpened=false;window.pywebview.api.open_release_page=async()=>{window.releaseOpened=true;return {ok:true}}")
    p.locator('[data-release-page]').click();p.wait_for_function('window.releaseOpened===true')
    # The download has to show itself: a bar from the bytes that arrive, the sentence and the
    # exception when it breaks, and the button still there to continue. Before this, the page
    # said "downloading" and then nothing at all, which is what he photographed.
    from app import Studio as _Studio
    failed_key=_Studio.UPDATE_REASONS['download_failed']
    p.evaluate("""window.pywebview.api.state=async()=>({...await window.bridge('state',[0]),
      tools:{updates:{latest:'v1.2.3',current:'1.19.0',newer:true,verified:true,status:'update_available'}},
      update_progress:{phase:'download',state:'running',done:9*1024*1024,total:18*1024*1024,resumed_from:1024*1024},
      update_result:null,busy:false})""")
    pick_language(p,'ar')
    p.wait_for_function("document.querySelector('[data-update-state]').textContent.includes('9.0')")
    assert p.locator('[data-update-progress]').is_visible()
    width=p.evaluate("()=>document.querySelector('[data-update-progress] span').style.width")
    assert width=='50%',width
    running=p.evaluate("()=>document.querySelector('[data-update-state]').textContent")
    assert 'م.ب' in running and '50' not in running.replace('50%',''),running
    assert p.locator('[data-update-stage]').is_visible(), 'the button left while the bytes were arriving'
    assert p.locator('[data-update-stage]').is_disabled(), 'the button is pressable twice during a download'
    assert p.locator('[data-update-detail]').is_hidden()
    # The failure: the sentence in his language, the exception under it, the bar red, and the
    # button that continues the download where it stopped.
    p.evaluate("""([key,detail])=>window.pywebview.api.state=async()=>({...await window.bridge('state',[0]),
      tools:{updates:{latest:'v1.2.3',current:'1.19.0',newer:true,verified:true,status:'update_available'}},
      update_progress:{phase:'download',state:'failed',done:9*1024*1024,total:18*1024*1024,resumed_from:0,reason:'download_failed',detail:detail},
      update_result:{ok:false,reason:'download_failed',reason_key:key,reason_fields:{},detail:detail},busy:false})""",
      [failed_key,'HTTP Error 504: Gateway Timeout'])
    p.wait_for_function("document.querySelector('[data-update-detail]').textContent.includes('504')")
    assert 'bad' in (p.locator('[data-update-progress]').get_attribute('class') or ''), 'the failed bar is not red'
    detail=p.evaluate("()=>document.querySelector('[data-update-detail]').textContent")
    assert 'HTTP Error 504' in detail and detail.startswith('السبب'),detail
    failed=p.evaluate("()=>document.querySelector('[data-update-state]').textContent")
    assert 'التنزيل انقطع' in failed,failed
    assert p.locator('[data-update-stage]').is_visible() and not p.locator('[data-update-stage]').is_disabled()
    assert p.locator('[data-update-stage]').text_content().strip()=='أعد التنزيل'
    assert p.locator('[data-update-install]').is_hidden(), 'a failed download offered an install'
    # The same failure in English, so the words are the catalogue's and not one language's.
    pick_language(p,'en')
    p.wait_for_function("document.querySelector('[data-update-state]').textContent.includes('The download stopped')")
    # And the success that follows it: the bar goes away and the install is offered.
    p.evaluate("""window.pywebview.api.state=async()=>({...await window.bridge('state',[0]),
      tools:{updates:{latest:'v1.2.3',current:'1.19.0',newer:true,verified:true,status:'update_available'}},
      update_progress:{phase:'done',state:'ok',done:18*1024*1024,total:18*1024*1024,resumed_from:0},
      update_result:{ok:true,reason:'',detail:'',tag:'v1.2.3'},
      update_pending:{tag:'v1.2.3',sha256:'a'*64,path:'/tmp/x/HDRecovery_Setup.exe'},busy:false})""")
    p.wait_for_function("()=>{const b=document.querySelector('[data-update-install]');return b&&!b.hidden}")
    assert p.locator('[data-update-progress]').is_hidden()
    assert p.locator('[data-update-stage]').is_hidden()
    assert p.locator('[data-update-detail]').is_hidden()
    pick_language(p,'ru')
    # The firmware page answers where he pressed. He pressed "download the matching build"
    # and nothing appeared, because the refusal went to the log panel on another page. The
    # picker needs the model of the phone, and with no engine and no phone the reason has to
    # be on this page; a download with nothing chosen has to be dead rather than silent.
    p.locator('[data-page=firmware]').click()
    assert p.locator('[data-view=firmware]').is_visible()
    assert p.locator('[data-fw-download]').is_disabled(), 'a download with no build chosen must be disabled'
    p.locator('[data-fw-load]').click()
    p.wait_for_function("document.querySelector('[data-fw-pick-note]').textContent.trim().length>0")
    lang=p.evaluate("document.documentElement.lang.split('-')[0]")
    expected=tr('Движок не готов. Нажмите «Подготовить движок».',lang)
    got=p.locator('[data-fw-pick-note]').inner_text().strip()
    assert got==expected,(lang,got,expected)
    assert p.locator('[data-fw-note]').first.is_hidden(), 'the picker line must not print under the other button'
    # Nothing may still read Russian in the Arabic UI before the first state arrives: the markup's
    # own placeholders are wired to the catalogue rather than left in the source language.
    fresh=browser.new_context(viewport={'width':1400,'height':1000},bypass_csp=True).new_page()
    fresh.set_content(ui_html())
    fresh.evaluate("window.pywebview={api:{state:()=>null,backup_types:async()=>[]}};window.dispatchEvent(new Event('pywebviewready'))")
    fresh.wait_for_timeout(400)
    fresh.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    fresh.evaluate("(l)=>{setLanguage(l)}", 'ar')
    CYRILLIC=("()=>{const out=[];const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;"
              "while(n=w.nextNode()){const t=n.textContent.trim();if(/[\u0410-\u044F\u0401\u0451]/.test(t)){const el=n.parentElement;"
              "if(el&&el.offsetParent!==null)out.push((el.id?'#'+el.id:'')+' :: '+t.slice(0,60))}}return out}")
    for page_name in fresh.evaluate("()=>[...document.querySelectorAll('.side [data-page]')].map(b=>b.dataset.page)"):
        fresh.evaluate("(v)=>{page(v)}", page_name)
        fresh.wait_for_timeout(80)
        leftover=fresh.evaluate(CYRILLIC)
        assert not leftover,(page_name,leftover[:5])
    # The IMEI registration card. Two things have to hold on the page itself: the warning
    # appears when the number in the phone is not the number in the record, and it stays out
    # of the way when they agree. The status buttons go dead while the warning is up, because
    # an answer typed then would be filed against the number that is no longer in the phone.
    _reg=tempfile.TemporaryDirectory()
    _regpath=Path(_reg.name)/egyptreg.FILENAME
    _phone={'serial':'F17ABCDEFGHI','imei':'353045111597868','imei2':'353045111599999','product':'iPhone13,2'}
    egyptreg.card(fields=_phone,model='iPhone 12',path=_regpath,action='registered')
    _same=egyptreg.card(fields=_phone,model='iPhone 12',path=_regpath)
    _moved=egyptreg.card(fields=dict(_phone,imei='353045118880011',imei2='353045118880022'),
                         model='iPhone 12',path=_regpath)
    fresh.evaluate("(v)=>{page('devicefull');renderEgyptCard(v)}",_same)
    assert fresh.locator('[data-egypt-warning]').is_hidden(), 'the warning is up on an unchanged phone'
    assert fresh.locator('[data-egypt-set=registered]').is_enabled()
    assert fresh.locator('[data-egypt-ack]').is_hidden()
    assert fresh.locator('[data-egypt-body] .detail-row').count()==8,_regpath
    fresh.evaluate("(v)=>{renderEgyptCard(v)}",_moved)
    assert fresh.locator('[data-egypt-warning]').is_visible(), 'the change was not shown'
    _warn=fresh.locator('[data-egypt-warning]').inner_text()
    assert '353045111597868' in _warn and '353045118880011' in _warn,_warn
    assert '124645' in _warn, 'the warning must cite the page that states the rule'
    for _name in ('registered','unregistered','unchecked'):
        assert fresh.locator('[data-egypt-set=%s]'%_name).is_disabled(), _name
    assert fresh.locator('[data-egypt-ack]').is_visible()
    # Every row that carries a value meant to be pasted has one copy button, and no row has two.
    assert fresh.evaluate("()=>document.querySelectorAll('[data-egypt-body] .detail-copy').length")==4
    _reg.cleanup()
    # The log pane, measured rather than eyeballed. A sentence in Arabic with a Latin name
    # inside it has to come out in the order it was written: the first word of the line sits
    # to the right of the last one. The Latin device line has to stay left to right on the
    # same pane. The pane is pinned to direction:ltr for the technical lines, so this is the
    # check that the pinning does not reach into the Arabic, and it is the one thing a
    # screenshot cannot settle: the script reads backwards to a Latin eye either way.
    p.locator('[data-page=recovery]').click()
    pick_language(p,'ar')
    _ENDS=("(t)=>{const box=[...document.querySelectorAll('[data-console]')].find(e=>e.offsetParent!==null);"
           "const line=[...box.children].filter(d=>d.textContent.includes(t)).pop();if(!line)return null;"
           "const w=document.createTreeWalker(line,NodeFilter.SHOW_TEXT);const words=[];let n;"
           "while(n=w.nextNode()){const txt=n.textContent;if(!txt.trim())continue;"
           "for(const m of txt.matchAll(/\\S+/g)){const r=document.createRange();r.setStart(n,m.index);"
           "r.setEnd(n,m.index+m[0].length);words.push([m[0],Math.round(r.getBoundingClientRect().left)])}}"
           "return words.length?{first:words[0],last:words[words.length-1]}:null}")
    _CONNECT=tr('Подключите ровно один разблокированный и доверенный iPhone в обычном режиме.','ar')
    _DEVICE='iPhone 12 · iPhone13,2 · d53gAP · Recovery'
    for _line,_rtl in ((_CONNECT,True),(_DEVICE,False)):
        p.evaluate("(t)=>log({text:t})",_line)
        p.wait_for_timeout(150)
        _ends=p.evaluate(_ENDS,_line)
        assert _ends,('the log line was not drawn',_line)
        _first,_last=_ends['first'],_ends['last']
        if _rtl:
            assert _first[1]>_last[1],('the Arabic line is laid out backwards',_first,_last)
        else:
            assert _first[1]<_last[1],('the device line lost its left-to-right order',_first,_last)
    # A signed build and an unsigned one have to be told apart without reading the words. The
    # palette pass painted both catalogue states the same muted grey and no test noticed, so this
    # reads what the browser actually computes for the two badges.
    _states = p.evaluate("()=>{const host=document.createElement('div');document.body.append(host);"
                         "host.append(fwSignBadge(true,'catalogue'),fwSignBadge(false,'catalogue'),"
                         "fwSignBadge(true,'apple'),fwSignBadge(false,'apple'));"
                         "const out=[...host.querySelectorAll('.fw-sign')].map(b=>{const c=getComputedStyle(b);"
                         "return [b.dataset.signed,b.dataset.source,c.backgroundImage,c.backgroundColor,c.color]});"
                         "host.remove();return out}")
    for index in (0, 2):
        signed, unsigned = _states[index], _states[index + 1]
        assert (signed[2], signed[3]) != (unsigned[2], unsigned[3]), ('the two signing states look the same', signed, unsigned)
        assert signed[4] != unsigned[4], ('the two signing states use the same ink', signed, unsigned)
    pick_language(p,'en')
    assert not errors,errors
    if os.environ.get('UI_SCREENSHOT'):p.screenshot(path=os.environ['UI_SCREENSHOT'],full_page=True)
    browser.close()
print('UI integration: PASS — 20 sections, live Python bridge, no demo controls, blocked initial restore, agreement view and explicit opt-in, no JS errors')
