"""The Boot RAM disk page and its menu entry, in the bench language, as pixels."""
import tempfile
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright

import app as A
import core as c
from app import ui_html

tmp = tempfile.TemporaryDirectory()
c.DATA = Path(tmp.name)
studio = A.Studio()
# A phone that is not attached: the page still has to name itself and say what it knows.
studio._paths['engine'] = '/nonexistent-engine'
payload = studio.ramdisk_state()

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 820}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null,ramdisk_state:async()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(200)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(l)=>{setLanguage(l)}", 'ar')
    p.evaluate("()=>{page('ramdisk')}")
    p.evaluate("(r)=>{renderRamdisk(r)}", payload)
    p.wait_for_timeout(250)
    p.screenshot(path='/downloads/ramdisk-name-ar.png')
    print('nav:', p.evaluate("()=>{const b=document.querySelector('[data-page=ramdisk]');return b?b.textContent:''}"))
    print('title:', p.evaluate("()=>{const t=document.querySelector('[data-page-title]');return t?t.textContent:''}"))
    print('h2:', p.evaluate("()=>{const s=document.querySelector('[data-view=ramdisk]');return s?s.innerText.replace(/\\s+/g,' ').slice(0,160):''}"))
    b.close()
