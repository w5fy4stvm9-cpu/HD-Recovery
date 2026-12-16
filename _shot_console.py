from playwright.sync_api import sync_playwright
import app as A
import ibootref
from app import ui_html

CAP = """:: iBoot for d17ap, Copyright 2007-2020, Apple Inc.
::\tLocal boot, Board 0xf (d17ap)/Rev 0xf
::\tBUILD_TAG: iBoot-6723.0.40
::\tBUILD_STYLE: RELEASE
::\tUSB_SERIAL_NUMBER: CPID:8110 CPRV:11 BDID:0C ECID:000E7056282B60A6 SRNM:[FFMW341JGRYG]
battery voltage 3570 mV
power supply type usb host
Boot Failure Count: 1\tPanic Fail Count: 0
34b4db11417aa37:224
34b4db11417aa37:224
iBoot Panic :: 34b4db11417aa37:224
Board: d17ap:0xf
Chip: 8110:0x11
Build: RELEASE:mBoot-20457.42.5
34b4db11417aa37:224
done
"""
open('/tmp/cap224.log', 'w', encoding='utf-8').write(CAP)


def staged():
    s = A.Studio()
    s.boot_attach('/tmp/cap224.log')
    return s.state()


with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1920, 'height': 1800}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(200)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")

    def shot(name, state):
        p.evaluate("()=>{page('boot')}")
        p.evaluate("(s)=>{render(s)}", state)
        p.wait_for_timeout(250)
        p.evaluate("()=>{const r=document.querySelector('[data-boot-panic]');const c=r.closest('.card');c.setAttribute('data-shot','1')}")
        p.locator('[data-shot="1"]').screenshot(path='/downloads/%s.png' % name)
        print(name, '|', p.evaluate("()=>{const r=document.querySelector('[data-boot-panic]');return r.innerText.replace(/\\s+/g,' ').slice(0,400)}"))

    shot('console-ref-224', staged())
    real = ibootref.available
    ibootref.available = lambda path=None: False
    try:
        shot('console-ref-absent', staged())
    finally:
        ibootref.available = real
    b.close()
