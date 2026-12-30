"""The top status chip in its three states, in the theme whose default dot was pink."""
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c
from app import ui_html
tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
st = A.Studio(); base = st.state(0)
CASES = {'waiting': {'device': None, 'ready': False},
         'device': {'device': {'name': 'iPhone', 'product': 'iPhone12,1', 'board': 'N104AP'}, 'ready': False},
         'ready': {'device': {'name': 'iPhone', 'product': 'iPhone12,1', 'board': 'N104AP'}, 'ready': True}}
with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    for name, patch in CASES.items():
        s = dict(base); s.update({'engine_ready': True, 'busy': False, 'watch': {'mode': 'recovery'}}); s.update(patch)
        ctx = b.new_context(viewport={'width': 1280, 'height': 720}, device_scale_factor=2, bypass_csp=True)
        p = ctx.new_page(); p.set_content(ui_html())
        p.evaluate("window.pywebview={api:new Proxy({},{get:(t,k)=>k==='state'?()=>null:()=>Promise.resolve(null)})};window.dispatchEvent(new Event('pywebviewready'))")
        p.wait_for_timeout(250)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(t)=>{document.documentElement.dataset.theme=t}", 'violet')
        p.evaluate("(c)=>setLanguage(c)", 'ar')
        p.evaluate("(s)=>render(s)", s); p.wait_for_timeout(200)
        el = p.query_selector('#top-status')
        el.screenshot(path='/downloads/status-%s.png' % name)
        print('==', name, p.evaluate("()=>{const d=document.querySelector('#top-status .dot');const cs=getComputedStyle(d);return {label:document.querySelector('#top-label').innerText, bg:cs.backgroundColor, cls:document.querySelector('#top-status').className}}"))
        ctx.close()
    b.close()
