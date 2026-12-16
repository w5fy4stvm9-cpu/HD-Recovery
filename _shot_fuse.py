"""The fuse card, in Arabic, through the app's own path: a real dump, another model, and text
that is not a dump at all."""
from playwright.sync_api import sync_playwright
import app as A
import timeline
from app import ui_html

REAL = open('tests/fuse_corpus/soc-properties-8030.txt', encoding='utf-8').read()
CASES = [('fuse-ok-ar', REAL),
         ('fuse-other-ar', REAL.replace('model: 8030', 'model: 8020')),
         ('fuse-not-ar', 'hello, this is a note about the phone')]

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1920, 'height': 1600}, device_scale_factor=2, bypass_csp=True)
    for name, text in CASES:
        p = ctx.new_page()
        s = A.Studio(); s._watch_stop = True; s._timeline = timeline.Timeline()
        s.set_language('ar')
        print(name, s.paste_check(text))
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
        print('   text:', p.evaluate("()=>document.querySelector('[data-paste]').innerText.replace(/\\n/g,' | ')")[:400])
        p.locator('[data-shot="1"]').screenshot(path='/downloads/%s.png' % name)
    b.close()
