"""Render the Apple diagnostics page in its three states, for the eye and for the report.

The values are fixtures, not a phone: an iPhone 12 (the browser session), an iPhone 14 Pro Max
(the suite on the phone itself) and an iPhone 11 (no Apple diagnostics at all), so the page is
read in every way it can appear. The record file is written to a temporary folder; the path
printed on the card is the Windows one, because the screenshots are for a technician who runs
this on Windows.
"""
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright

from app import ui_html
import applediag as a
import i18n

WINDOWS_PATH = 'C:\\Users\\Hamedo\\AppData\\Local\\HDRecovery\\apple-diagnostics.json'

FIELDS_12 = {'product': 'iPhone13,2', 'version': '27.2', 'serial': 'DNPDD2620F00',
             'model': 'iPhone 12'}
FIELDS_14 = {'product': 'iPhone15,3', 'version': '27.2', 'serial': 'G0X1234ABCDE',
             'model': 'iPhone 14 Pro Max'}
FIELDS_11 = {'product': 'iPhone12,1', 'version': '26.4', 'serial': 'N104ABCDEFGH',
             'model': 'iPhone 11'}


def states():
    folder = tempfile.TemporaryDirectory()
    path = Path(folder.name) / a.FILENAME
    base = datetime(2026, 12, 22, 21, 15)
    fresh = a.card(FIELDS_12, path=path, now=base)
    a.card(FIELDS_12, path=path, action='opened', now=base)
    for index, action in enumerate(('set:mri:pass', 'set:display:pass', 'set:touch:pass',
                                    'set:camera:issue')):
        done = a.card(FIELDS_12, path=path, action=action, now=base + timedelta(minutes=index + 1))
    phone14 = a.card(FIELDS_14, path=path, now=base)
    old = a.card(FIELDS_11, path=path, now=base)
    return folder, {'fresh': fresh, 'done': done, 'phone14': phone14, 'old': old}


def with_path(card):
    card = dict(card)
    card['store'] = WINDOWS_PATH
    return card


folder, cards = states()

for code in ('ar', 'en', 'ru'):
    i18n.set_language(code)
    for name in ('fresh', 'done', 'phone14', 'old'):
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, args=['--no-sandbox'],
                                         executable_path='/usr/bin/google-chrome')
            ctx = browser.new_context(viewport={'width': 1400, 'height': 1100},
                                      device_scale_factor=2, bypass_csp=True)
            page = ctx.new_page()
            page.set_content(ui_html())
            page.evaluate("window.pywebview={api:new Proxy({},{get:(t,k)=>k==='state'?()=>null:()=>Promise.resolve(null)})};window.dispatchEvent(new Event('pywebviewready'))")
            page.wait_for_timeout(200)
            page.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
            page.evaluate("(t)=>{document.documentElement.dataset.theme=t}", 'violet')
            page.evaluate("(c)=>{setLanguage(c)}", code)
            page.evaluate("(p)=>{page(p)}", 'applediag')
            page.evaluate("(c)=>{renderAppleDiag(c)}", with_path(cards[name]))
            page.wait_for_timeout(250)
            over = page.evaluate(
                "()=>{const bad=[];for(const el of document.querySelectorAll('[data-view=applediag] *'))"
                "{const r=el.getBoundingClientRect();if(r.width>0&&r.right>window.innerWidth+1)"
                "bad.push((el.className||el.tagName)+':'+Math.round(r.right))}return bad.slice(0,6)}")
            rows = page.evaluate(
                "()=>Array.from(document.querySelectorAll('[data-ad-rows] .bench-row'))"
                ".map(r=>Array.from(r.children).map(c=>c.innerText.replace(/\\s+/g,' ').trim()).filter(Boolean).join(' | '))")
            head = page.evaluate(
                "()=>{const r=document.querySelector('[data-ad-route]');const o=document.querySelector('[data-ad-opened]');"
                "return {route:r.innerText.replace(/\\s+/g,' ').trim(),opened:o.innerText.trim(),"
                "serial:document.querySelector('[data-ad-serial]').value}}")
            state = page.evaluate(
                "()=>{const s=document.querySelector('[data-ad-state]');return s.hidden?'':s.innerText.trim()}")
            print('==', code, name, 'overflow:', over)
            print('   route:', head['route'][:200])
            print('   opened:', head['opened'], '| serial:', head['serial'])
            print('   state:', state)
            for line in rows:
                print('     ', line)
            page.screenshot(path='/downloads/applediag-%s-%s.png' % (name, code), full_page=True)
            browser.close()
folder.cleanup()
