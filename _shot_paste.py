"""The paste button's three answers, in Arabic, through the app's own path.

The clipboard itself is not touched here: the page reads it and hands the text over, so what is
driven is paste_check(text) and the render that follows it.
"""
import types
from playwright.sync_api import sync_playwright
import app as A
import timeline
from app import ui_html

IPS = open('tests/panic_corpus/panic-full-2026-10-11-032433.0002-b4fa4618.ips', encoding='utf-8', errors='replace').read()
FLASH = open('tests/sample_log.txt', encoding='utf-8').read()
CASES = [('paste-ips-ar', 'Copied from 3uTools\n\n' + IPS),
         ('paste-flash-ar', FLASH),
         ('paste-empty-ar', '   '),
         ('paste-unreadable-ar', None)]

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1920, 'height': 1600}, device_scale_factor=2, bypass_csp=True)
    for name, text in CASES:
        p = ctx.new_page()   # a fresh document per case: reusing one page kept the old language
        s = A.Studio(); s._watch_stop = True; s._timeline = timeline.Timeline()
        s.set_language('ar')
        print(name, s.paste_check(text) if text is not None else s.paste_check())
        st = s.state()
        p.set_content(ui_html())
        p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
        p.wait_for_function("()=>typeof renderPaste==='function'")
        p.wait_for_timeout(150)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(l)=>{setLanguage(l)}", 'ar')
        p.evaluate("(s)=>{render(s)}", st)
        p.wait_for_timeout(250)
        p.evaluate("()=>{document.querySelector('[data-paste]').closest('.card').setAttribute('data-shot','1')}")
        p.wait_for_timeout(100)
        print('   text:', p.evaluate("()=>document.querySelector('[data-paste]').innerText.replace(/\\n/g,' | ')")[:180])
        p.locator('[data-shot="1"]').screenshot(path='/downloads/%s.png' % name)
    b.close()
