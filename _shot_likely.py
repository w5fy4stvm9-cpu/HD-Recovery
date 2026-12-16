"""The ranked-cause card, driven through the app's own state and render path, in Arabic.

Both fixtures use real panic reports from the tree and simulated device facts: no phone was
attached, and the storage and charge numbers are made up to exercise the rows.
"""
import types
from playwright.sync_api import sync_playwright
import app as A
import devicefacts, panicread, timeline
from app import ui_html


def stage(panic_path, battery, free, total):
    s = A.Studio(); s._watch_stop = True; s._timeline = timeline.Timeline()
    s._panic_reader = panicread.read(panic_path)
    s._panic_reader['state'] = 'ok'
    identity = {'ProductType': 'iPhone9,2', 'BuildVersion': '15E302',
                'ActivationState': 'Activated', 'PasswordProtected': 'false'}
    s._facts = {'state': 'ok', **devicefacts.facts(identity=identity, battery_fields=battery,
                                                  storage_free=free, storage_total=total)}
    s._device = types.SimpleNamespace(name='iPhone 8 Plus', product='iPhone9,2', board='d11ap')
    return s.state()


CASES = [
    # A watchdog from the phone's own record, with a nearly full disk under it.
    ('likely-watchdog', stage('tests/panic-full-ios11.ips',
                              {'level': 22, 'cycle_count': 903, 'design_capacity': 2691,
                               'full_charge_capacity': 1980, 'voltage': 3702, 'amperage': 60},
                              140_000_000, 64_000_000_000)),
    # A kernel panic with no code the reference knows, and no facts read.
    ('likely-panic', stage('tests/boot_corpus/panic-report-xnu-3789.log',
                           {'level': 60, 'cycle_count': 400, 'design_capacity': 2691,
                            'full_charge_capacity': 2500, 'voltage': 3900, 'amperage': 700},
                           900_000_000, 64_000_000_000)),
]

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1920, 'height': 1600}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    for name, st in CASES:
        p.set_content(ui_html())
        p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
        p.wait_for_function("()=>typeof renderLikely==='function'")
        p.wait_for_timeout(150)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(l)=>{setLanguage(l)}", 'ar')
        p.evaluate("(s)=>{render(s)}", st)
        p.wait_for_timeout(250)
        p.evaluate("()=>{const r=document.querySelector('[data-likely]');r.closest('.card').setAttribute('data-shot','1')}")
        p.wait_for_timeout(100)
        print(name, p.evaluate("()=>{const r=document.querySelector('[data-shot=\"1\"]').getBoundingClientRect();return [Math.round(r.width),Math.round(r.height)]}"))
        print('   ', p.evaluate("()=>document.querySelector('[data-likely]').innerText.replace(/\\n/g,' | ')")[:420])
        p.locator('[data-shot="1"]').screenshot(path='/downloads/%s.png' % name)
    b.close()
