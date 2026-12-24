"""The RAM disk page with the route card, in Arabic, through the app's own render.

Two states: a phone in DFU with a full bootchain in the folder (the steps the page lists), and a
chip outside the route (the refusal). Written to /downloads so the pictures can be looked at.
"""
from playwright.sync_api import sync_playwright

import tempfile
from pathlib import Path

import devicestate, img4, ramdisk, ramdiskroute
from app import ui_html

STATE = devicestate.read("""CPID: 0x8010
ECID: 0x1234567890ABCDEF
SRTG: iBoot-3859.0.59.101.3
SRNM: F17XK9ABCDEF
MODE: DFU
PRODUCT: iPhone9,3
""")

FOLDER = tempfile.mkdtemp()
for _key, _type in (('ibss', 'ibss'), ('ibec', 'ibec'), ('ramdisk', 'rdsk'),
                    ('devicetree', 'rdtr'), ('kernelcache', 'rkrn'), ('trustcache', 'rtsc')):
    (Path(FOLDER) / ('%s.img4' % _key)).write_bytes(img4.wrap(_type, b'body of ' + _key.encode()))
FILES = ramdiskroute.files_in(FOLDER)

CASES = [
    ('route-plan-ar', STATE, ramdiskroute.plan(STATE, FILES)),
    ('route-refused-ar', devicestate.read("""CPID: 0x8020
ECID: 0x00A1B2C3D4E5F607
MODE: DFU
PRODUCT: iPhone11,2
"""), None),
]

with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True, args=['--no-sandbox'],
                                 executable_path='/usr/bin/google-chrome')
    context = browser.new_context(viewport={'width': 1400, 'height': 1500},
                                  device_scale_factor=2, bypass_csp=True)
    for name, state, plan in CASES:
        page = context.new_page()
        page.set_content(ui_html())
        page.evaluate("window.pywebview={api:{state:()=>null}};"
                      "window.dispatchEvent(new Event('pywebviewready'))")
        page.wait_for_function("()=>typeof renderRoute==='function'")
        page.wait_for_timeout(150)
        page.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        page.evaluate("(l)=>{setLanguage(l)}", 'ar')
        page.evaluate("()=>{document.querySelectorAll('.page').forEach(x=>x.hidden=true);"
                      "document.querySelector('[data-view=\"ramdisk\"]').hidden=false}")
        page.evaluate("(r)=>{renderRamdisk(r)}",
                      {'capabilities': ramdisk.capabilities(), 'state': state,
                       'rows': devicestate.rows(state), 'section': ramdisk.section(state)})
        route = {'ok': True, 'state': state,
                 'plan': plan if plan is not None else
                 ramdiskroute.plan(dict(state, mode='dfu', cpid='0x8020'), FILES)}
        page.evaluate("(r)=>{renderRoute(r)}", route)
        page.wait_for_timeout(250)
        print(name, '|', page.evaluate(
            "()=>document.querySelector('[data-view=\"ramdisk\"]').innerText.replace(/\\n/g,' | ')")[:700])
        page.locator('[data-view="ramdisk"]').screenshot(path='/downloads/%s.png' % name)
    browser.close()
