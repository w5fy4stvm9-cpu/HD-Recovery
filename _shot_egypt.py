"""Render the IMEI registration card in its three states, for the screenshot in the report.

The values are a fixture, not a phone: the same iPhone 12 the details page is rendered with,
so the card is read in the page it lives on. The record file is written to a temporary folder
and the path on the card is rewritten to the one it has on Windows, because the screenshot is
for a technician who will run this on Windows and a /tmp path would be a picture of my bench.
"""
import tempfile
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

from app import ui_html
import details
import egyptreg
import i18n

FIELDS = {
    'name': 'iPhone', 'product': 'iPhone13,2', 'version': '27.2', 'build': '24B119',
    'serial': 'F17ABCDEFGHI', 'ecid': '8255219204468000', 'model_number': 'MGGM3',
    'region': 'en_EG', 'wifi': 'FC:66:CF:18:66:B7', 'bluetooth': 'C4:61:8B:34:00:00',
    'imei': '353045111597868', 'imei2': '353045111599999', 'baseband': '8.10.01',
    'activation': 'Activated', 'sim1': 'physical', 'sim2': 'esim',
    'timezone': 'Africa/Cairo', 'cpu': 'arm64', 'hardware': 'D53gAP',
    'password_protected': 'false', 'storage_total': '64000000000',
    'storage_free': '1060000000', 'battery': '82', 'network': '602-01',
    'carrier': 'Vodafone 61.1', 'carrier_id': 'com.apple.Vodafone_eg',
    'sim_status': 'SIM готов', 'sim_status_code': 'kCTSIMSupportSIMStatusReady',
}

WINDOWS_PATH = 'C:\\Users\\Hamedo\\AppData\\Local\\HDRecovery\\imei-registration.json'


def details_page():
    return details.build(fields=FIELDS, model_name='iPhone 12', chip='A14 Bionic',
                         battery={'cycle_count': 132, 'capacity_ratio': 89},
                         parts={'battery': 'F5D1234567', 'display': 'DKN1234567'},
                         udid='d1a6370eb3de48d687eaca244846923d88620000')


def rewrite(card):
    """The same card with the path it will have on his Windows machine."""
    card = dict(card)
    card['store'] = WINDOWS_PATH
    card['rows'] = [dict(row, value=WINDOWS_PATH) if row['key'] == 'store' else dict(row)
                    for row in card['rows']]
    return card


def states():
    folder = tempfile.TemporaryDirectory()
    path = Path(folder.name) / egyptreg.FILENAME
    # A date the program could actually have written: the phone was on the bench in November,
    # and it is back today with a different board. Nothing here is in the future.
    first = egyptreg.card(fields=FIELDS, model='iPhone 12', path=path,
                          now=datetime(2026, 11, 2, 10, 15))
    set_ = egyptreg.card(fields=FIELDS, model='iPhone 12', path=path, action='registered',
                         now=datetime(2026, 11, 2, 10, 20))
    swapped = dict(FIELDS, imei='353045118880011', imei2='353045118880022')
    changed = egyptreg.card(fields=swapped, model='iPhone 12', path=path,
                            now=datetime(2026, 12, 19, 21, 50))
    return folder, {'first': first, 'set': set_, 'changed': changed}


SHOW = ("Array.from(document.querySelectorAll('.page')).forEach(e=>{e.hidden=(e.dataset.view!=='devicefull')});")

folder, cards = states()
page_payload = details_page()

for theme, code, states_to_draw in (('', 'ar', ('first', 'set', 'changed')),
                                    ('light', 'ar', ('changed',)),
                                    ('dark', 'ar', ('changed',))):
    i18n.set_language(code)
    for name in states_to_draw:
        for width, height, tag in ((1400, 900, 'wide'), (1050, 720, 'min')):
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True, args=['--no-sandbox'],
                                             executable_path='/usr/bin/google-chrome')
                ctx = browser.new_context(viewport={'width': width, 'height': height},
                                          device_scale_factor=2, bypass_csp=True)
                page = ctx.new_page()
                page.set_content(ui_html())
                page.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
                page.wait_for_timeout(200)
                page.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
                page.evaluate("(c)=>{setLanguage(c)}", code)
                if theme:
                    page.evaluate("(t)=>{document.documentElement.dataset.theme=t}", theme)
                page.evaluate(SHOW)
                page.evaluate("(p)=>{renderDetailsPage(p.details);renderEgyptCard(p.egypt)}",
                              {'details': page_payload, 'egypt': rewrite(cards[name])})
                page.wait_for_timeout(250)
                over = page.evaluate(
                    "()=>{const bad=[];for(const el of document.querySelectorAll('[data-egypt-card] *'))"
                    "{const r=el.getBoundingClientRect();if(r.width>0&&r.right>window.innerWidth+1)"
                    "bad.push((el.className||el.tagName)+':'+Math.round(r.right))}return bad.slice(0,5)}")
                rows = page.evaluate(
                    "()=>Array.from(document.querySelectorAll('[data-egypt-body] .detail-row'))"
                    ".map(r=>Array.from(r.children).map(c=>c.innerText.replace(/\\s+/g,' ').trim()).filter(Boolean).join(' | '))")
                warn = page.evaluate("()=>{const w=document.querySelector('[data-egypt-warning]');return w.hidden?'':w.innerText.replace(/\\s+/g,' ').trim()}")
                state_line = page.evaluate("()=>{const s=document.querySelector('[data-egypt-state]');return s.hidden?'':s.innerText.trim()}")
                print('==', code, name, tag, theme or 'app', 'overflow:', over)
                for line in rows:
                    print('   ', line)
                buttons = page.evaluate(
                    "()=>Array.from(document.querySelectorAll('[data-egypt-card] button')).map(b=>({t:b.textContent.trim(),"
                    "d:b.disabled,o:getComputedStyle(b).opacity,bg:getComputedStyle(b).backgroundColor,"
                    "bi:getComputedStyle(b).backgroundImage.slice(0,44)}))")
                page_theme = page.evaluate("()=>document.documentElement.dataset.theme||'(none)'")
                print('    theme:', page_theme, 'buttons:', buttons)
                print('    warning:', warn[:300])
                print('    state:', state_line)
                page.locator('[data-egypt-card]').screenshot(
                    path='/downloads/egypt-%s-%s%s-%s.png' % (name, code, ('-'+theme) if theme else '', tag))
                browser.close()
folder.cleanup()
