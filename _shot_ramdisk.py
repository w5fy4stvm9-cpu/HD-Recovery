"""The RAM disk page in Arabic, through the app's own render, for three device states."""
from playwright.sync_api import sync_playwright
import app as A
import devicestate, ramdisk
from app import ui_html

RECOVERY = """CPID: 0x8010
ECID: 0x1234567890ABCDEF
SRTG: iBoot-3859.0.59.101.3
SRNM: C39Q1234N72J
MODE: Recovery
PRODUCT: iPhone9,3
"""
PWND = """CPID: 0x8020
ECID: 0x00A1B2C3D4E5F607
SRTG: iBoot-11881.0.154.0.1
SRNM: F17XK9ABCDEF
MODE: DFU
PRODUCT: iPhone12,3
PWND:[checkm8]
"""
CASES = [('ramdisk-recovery-ar', devicestate.read(RECOVERY)),
         ('ramdisk-pwnd-ar', devicestate.read(PWND)),
         ('ramdisk-absent-ar', devicestate.read(''))]
with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1920, 'height': 1400}, device_scale_factor=2, bypass_csp=True)
    for name, state in CASES:
        p = ctx.new_page()
        payload = {'capabilities': ramdisk.capabilities(), 'state': state,
                   'rows': devicestate.rows(state), 'section': ramdisk.section(state)}
        p.set_content(ui_html())
        p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
        p.wait_for_function("()=>typeof renderRamdisk==='function'")
        p.wait_for_timeout(150)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(l)=>{setLanguage(l)}", 'ar')
        p.evaluate("()=>{document.querySelectorAll('.page').forEach(x=>x.hidden=true);document.querySelector('[data-view=\"ramdisk\"]').hidden=false}")
        p.evaluate("(r)=>{renderRamdisk(r)}", payload)
        p.wait_for_timeout(200)
        print(name, '|', p.evaluate("()=>document.querySelector('[data-view=\"ramdisk\"]').innerText.replace(/\\n/g,' | ')")[:400])
        p.locator('[data-view="ramdisk"]').screenshot(path='/downloads/%s.png' % name)
    b.close()
