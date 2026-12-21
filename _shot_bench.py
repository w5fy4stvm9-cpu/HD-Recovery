"""Render the bench checklist in its states, for the report and for the eye.

The values are fixtures, not a phone: an iPhone 12 (A14, Apple's own route) and an iPhone X
(A11, the Diags route), so the card is read in both of the ways it can appear. The record file
is written to a temporary folder; the path printed on the card is the Windows one, because the
screenshot is for a technician who runs this on Windows.
"""
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright

from app import ui_html
import benchrecord
import i18n

WINDOWS_PATH = 'C:\\Users\\Hamedo\\AppData\\Local\\HDRecovery\\bench-tests.json'

FIELDS_12 = {'name': 'iPhone', 'product': 'iPhone13,2', 'serial': 'F17ABCDEFGHI',
             'chip': 'A14 Bionic', 'version': '27.2', 'build': '24B119'}
FIELDS_X = {'name': 'iPhone', 'product': 'iPhone10,3', 'serial': 'DNPX1234ABCD',
            'chip': 'A11 Bionic', 'version': '16.7.10', 'build': '20H350'}


def states():
    folder = tempfile.TemporaryDirectory()
    path = Path(folder.name) / benchrecord.FILENAME
    base = datetime(2026, 12, 21, 9, 30)
    fresh = benchrecord.card(fields=FIELDS_12, path=path, now=base)
    for index, action in enumerate(('set:display:pass', 'set:touch:pass',
                                    'set:camera:pass', 'set:speaker:fail',
                                    'set:vibration:skip')):
        done = benchrecord.card(fields=FIELDS_12, path=path, action=action,
                                now=base + timedelta(minutes=index + 1))
    old = benchrecord.card(fields=FIELDS_X, path=path, action='set:display:pass', now=base)
    return folder, {'fresh': fresh, 'done': done, 'diags': old}


def with_path(card):
    card = dict(card)
    card['store'] = WINDOWS_PATH
    return card


folder, cards = states()

for code in ('ar', 'ru'):
    i18n.set_language(code)
    for name in ('fresh', 'done', 'diags'):
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, args=['--no-sandbox'],
                                         executable_path='/usr/bin/google-chrome')
            ctx = browser.new_context(viewport={'width': 1400, 'height': 1000},
                                      device_scale_factor=2, bypass_csp=True)
            page = ctx.new_page()
            page.set_content(ui_html())
            page.evaluate("window.pywebview={api:new Proxy({},{get:(t,k)=>k==='state'?()=>null:()=>Promise.resolve(null)})};window.dispatchEvent(new Event('pywebviewready'))")
            page.wait_for_timeout(200)
            page.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
            page.evaluate("(t)=>{document.documentElement.dataset.theme=t}", 'violet')
            page.evaluate("(c)=>{setLanguage(c)}", code)
            page.evaluate("(p)=>{page(p)}", 'bench')
            page.evaluate("(c)=>{renderBenchCard(c)}", with_path(cards[name]))
            page.wait_for_timeout(200)
            over = page.evaluate(
                "()=>{const bad=[];for(const el of document.querySelectorAll('[data-view=bench] *'))"
                "{const r=el.getBoundingClientRect();if(r.width>0&&r.right>window.innerWidth+1)"
                "bad.push((el.className||el.tagName)+':'+Math.round(r.right))}return bad.slice(0,6)}")
            rows = page.evaluate(
                "()=>Array.from(document.querySelectorAll('[data-bench-rows] .bench-row'))"
                ".map(r=>Array.from(r.children).map(c=>c.innerText.replace(/\\s+/g,' ').trim()).filter(Boolean).join(' | '))")
            head = page.evaluate(
                "()=>{const r=document.querySelector('[data-bench-route]');"
                "const s=document.querySelector('[data-bench-score]');"
                "return {route:r.innerText.replace(/\\s+/g,' ').trim(),score:s.innerText.replace(/\\s+/g,' ').trim()}}")
            state = page.evaluate(
                "()=>{const s=document.querySelector('[data-bench-state]');return s.hidden?'':s.innerText.trim()}")
            print('==', code, name, 'overflow:', over)
            print('   route:', head['route'][:220])
            print('   score:', head['score'])
            print('   state:', state)
            for line in rows:
                print('     ', line)
            page.screenshot(path='/downloads/bench-%s-%s.png' % (name, code))
            browser.close()
folder.cleanup()
