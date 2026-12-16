"""The MID lookup, in Arabic, through the app's own render: a MID, a part name, a MID the
table does not hold, and a code the master holds only as board readings."""
from playwright.sync_api import sync_playwright
import app as A
import mids
import timeline
from app import ui_html

CASES = [('mid-lookup-ar', '0x010B'), ('mid-name-ar', 'S2MPB02'), ('mid-unknown-ar', '0x0FFF'),
         ('mid-board-ar', '0x030E'), ('mid-digits-ar', '4095')]
with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1920, 'height': 1400}, device_scale_factor=2, bypass_csp=True)
    for name, query in CASES:
        p = ctx.new_page()
        s = A.Studio(); s._watch_stop = True; s._timeline = timeline.Timeline()
        s.set_language('ar')
        result = s.mid_lookup(query)
        p.set_content(ui_html())
        p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
        p.wait_for_function("()=>typeof renderMid==='function'")
        p.wait_for_timeout(150)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(l)=>{setLanguage(l)}", 'ar')
        p.evaluate("(q)=>{document.querySelectorAll('.page').forEach(x=>x.hidden=true);document.querySelector('[data-view=\"mid\"]').hidden=false;const i=document.querySelector('[data-mid-q]');if(i)i.value=q}", query)
        p.evaluate("(r)=>{renderMid(r)}", result)
        p.wait_for_timeout(200)
        print(name, '|', p.evaluate("()=>document.querySelector('[data-mid]').innerText.replace(/\\n/g,' | ')")[:360])
        p.locator('[data-view="mid"]').screenshot(path='/downloads/%s.png' % name)
    b.close()
