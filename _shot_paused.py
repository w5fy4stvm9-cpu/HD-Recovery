"""The mode-history card when the watcher has stopped recording."""
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c
from app import ui_html
tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
st = A.Studio(); base = st.state(0)
base.update({'ready': True, 'engine_ready': True, 'busy': False,
             'device': {'name': 'iPhone', 'product': 'iPhone12,1', 'board': 'N104AP'},
             'watch': {'mode': 'recovery'}, 'device_details': None,
             'watch_at': '2026-12-30T07:53:51', 'watch_paused': True,
             'mode_history': [{'at': '2026-12-30T07:52:56', 'mode': 'booted', 'pwnd': ''},
                              {'at': '2026-12-30T07:53:51', 'mode': 'recovery', 'pwnd': ''}]})
with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1280, 'height': 720}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page(); p.set_content(ui_html())
    p.evaluate("window.pywebview={api:new Proxy({},{get:(t,k)=>k==='state'?()=>null:()=>Promise.resolve(null)})};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(250)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(c)=>setLanguage(c)", 'ar')
    p.evaluate("(s)=>render(s)", base); p.wait_for_timeout(200)
    p.evaluate("()=>page('dashboard')"); p.wait_for_timeout(250)
    el=p.query_selector('[data-mode-history]')
    el.screenshot(path='/downloads/mode-paused-ar.png')
    print('note:', p.evaluate("()=>{const n=document.querySelector('[data-mode-history-note]');return n?n.innerText:''}"))
    b.close()
