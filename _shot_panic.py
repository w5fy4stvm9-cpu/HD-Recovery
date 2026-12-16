from playwright.sync_api import sync_playwright
import app as A
from app import ui_html

IBOOT = """iBoot Panic :: 34b4db11417aa37:411
Board: d17ap:0xf
Chip: 8110:0x11
Build: RELEASE:mBoot-20457.42.5
UUID: 4C4A5036-1CC5-3986-B310-81F0DA8B1D7E
34b4db11417aa37:411
0xffffff8012345678
"""
CONFLICT = """iBoot Panic :: abc123:12
Board: d17ap:0xf
Chip: 8030:0x11
Build: RELEASE:mBoot-18000.162.10
"""
IOS = """panic(cpu 2 caller 0xffffff800f5d875f): assertion failed: foo
Debugger message: panic
OS version: 20A362
Kernel version: Darwin Kernel Version 22.0.0
"""
NEITHER = """:: iBoot for n104ap, Copyright 2007-2026, Apple Inc.
::\tLocal boot, Board 0x4 (n104ap)/Rev 0xf
"""


def stage(text):
    s = A.Studio()
    s.panic_paste(text)
    return s.state()


with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1920, 'height': 1800}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(200)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    for name, text, lang in [('panic-iboot', IBOOT, 'ru'), ('panic-iboot-ar', IBOOT, 'ar'),
                             ('panic-conflict', CONFLICT, 'ru'), ('panic-ios', IOS, 'ru'),
                             ('panic-neither', NEITHER, 'ru')]:
        p.evaluate("(l)=>{setLanguage(l)}", lang)
        p.evaluate("()=>{page('panic')}")
        p.evaluate("(s)=>{render(s)}", stage(text))
        p.wait_for_timeout(250)
        exists = p.evaluate("()=>!!document.querySelector('[data-panic-reader]')")
        print(name, 'box', exists, '|', p.evaluate("()=>{const e=document.querySelector('[data-panic-reader]');return e?e.innerText.replace(/\\s+/g,' ').slice(0,260):''}"))
        if exists:
            box = p.evaluate("()=>{const e=document.querySelector('[data-panic-reader]');const r=e.getBoundingClientRect();return {w:r.width,h:r.height,sw:e.scrollWidth,sw2:e.scrollHeight}}")
            print('   box', box)
            p.evaluate("()=>{const r=document.querySelector('[data-panic-reader]');const c=r.closest('.card')||r;c.setAttribute('data-shot','1')}")
            p.locator('[data-shot="1"]').screenshot(path='/downloads/%s.png' % name)
    b.close()
