"""The card and the panic page, in Arabic, on a real report from a phone."""
import types
from playwright.sync_api import sync_playwright
import app as A
import timeline
from app import ui_html

PATH = 'tests/panic_corpus/panic-full-2026-10-11-032433.0002-b4fa4618.ips'

s = A.Studio(); s._watch_stop = True; s._timeline = timeline.Timeline()
s._panic_reader = s._panic_read(path=PATH)
s._device = types.SimpleNamespace(name='iPhone 11', product='iPhone12,1', board='n104ap')
st = s.state()

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1920, 'height': 1600}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_function("()=>typeof renderLikely==='function'")
    p.wait_for_timeout(200)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(l)=>{setLanguage(l)}", 'ar')
    p.evaluate("(s)=>{render(s)}", st)
    p.wait_for_timeout(300)
    p.evaluate("()=>{document.querySelector('[data-likely]').closest('.card').setAttribute('data-shot','1')}")
    p.wait_for_timeout(100)
    print('card:', p.evaluate("()=>document.querySelector('[data-likely]').innerText.replace(/\\n/g,' | ')")[:260])
    p.locator('[data-shot="1"]').screenshot(path='/downloads/likely-real-ar.png')
    p.evaluate("()=>{document.querySelector('[data-shot=\"1\"]').removeAttribute('data-shot');page('panic')}")
    p.wait_for_timeout(300)
    print('page:', p.evaluate("()=>{const b=document.querySelector('[data-panic-reader]');return b?b.innerText.slice(0,200):'NO BOX'}"))
    p.evaluate("()=>{const b=document.querySelector('[data-panic-reader]');b.closest('.card').setAttribute('data-shot','1')}")
    p.wait_for_timeout(100)
    p.locator('[data-shot="1"]').screenshot(path='/downloads/panic-real-ar.png')
    b.close()
