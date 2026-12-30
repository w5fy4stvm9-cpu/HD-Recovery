"""Selecting a build row, and what the actions do with it."""
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c
from app import ui_html
ROWS=[{'version':'18.3','build':'22D63','signed':True,'size_text':'7.6 GB'},
      {'version':'17.7','build':'21H16','signed':False,'size_text':'7.1 GB'}]
tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
st = A.Studio(); s = st.state(0)
s.update({'ready': True, 'engine_ready': True, 'busy': False, 'device': None, 'watch': {'mode': 'absent'},
          'device_details': None, 'tools': {'catalog': ROWS}, 'fw_builds_at': '2026-12-30T08:12:00'})
with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1280, 'height': 720}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page(); p.set_content(ui_html())
    p.evaluate("window.pywebview={api:new Proxy({},{get:(t,k)=>k==='state'?()=>null:()=>Promise.resolve(null)})};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(250)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(c)=>setLanguage(c)", 'en')
    p.evaluate("(s)=>render(s)", s); p.wait_for_timeout(200)
    p.evaluate("()=>page('firmware')"); p.wait_for_timeout(250)
    p.evaluate("()=>{const rows=document.querySelectorAll('.fw-row');rows[1].click()}")
    p.wait_for_timeout(150)
    print('selected:', p.evaluate("()=>[...document.querySelectorAll('.fw-row')].map(r=>r.getAttribute('data-selected'))"))
    print('select value:', p.evaluate("()=>{const s=document.getElementById('fw-build');return s?s.value:''}"))
    print('detail:', p.evaluate("()=>{const d=document.querySelector('[data-fw-detail]');return d?d.innerText:''}"))
    el=p.query_selector('.fw-sec'); (el or p.query_selector('[data-tool-output="center"]')).screenshot(path='/downloads/fw-selected.png')
    b.close()
