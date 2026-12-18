"""The fault analyzer card, in Arabic, through the app's own record path with a recorded report."""
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

import app as A
import core as c
from app import ui_html
from test_panicrecord import READER

tmp = tempfile.TemporaryDirectory()
c.DATA = Path(tmp.name)
studio = A.Studio()
studio._panic_reader = dict(READER)
studio._panic_files = ['C:/panic/panic-full-2026-12-17-061422.ips']
payload = studio.panic_record()
print('fields', [(f['key'], f['state']) for f in payload['fields']])

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1300}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null,panic_record:async()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(250)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(l)=>{setLanguage(l)}", 'ar')
    p.evaluate("()=>{page('panic')}")
    p.evaluate("(r)=>{renderPanicRecord(r)}", payload)
    p.evaluate("()=>{const c=document.querySelector('[data-panic-record-fields]');if(c)c.closest('.card').id='pr-target'}")
    p.evaluate("()=>{let n=document.getElementById('pr-target');while(n){n.style.maxHeight='none';n.style.height='auto';n.style.overflow='visible';n=n.parentElement}document.documentElement.style.height='auto';document.body.style.height='auto';document.body.style.overflow='visible'}")
    p.wait_for_timeout(250)
    p.locator('#pr-target').screenshot(path='/downloads/panic-record-ar.png')
    print('text:', p.evaluate("()=>document.getElementById('pr-target').innerText.replace(/\\s+/g,' ').slice(0,300)"))
    b.close()
