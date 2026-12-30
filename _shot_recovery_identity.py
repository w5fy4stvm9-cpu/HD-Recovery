"""Device details in Recovery while the identity card came from a Normal read, at 1280x720."""
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c
from app import ui_html

tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
st = A.Studio(); base = st.state(0)
DD = {'state': 'ok', 'message': '', 'mode': 'booted', 'at': '2026-12-30T07:52:56',
      'fields': {'product': 'iPhone12,1', 'serial': 'DNPD2620F00', 'version': '18.3',
                 'name': 'iPhone 11', 'imei': '353061100000001', 'region': 'LL/A',
                 'activation': 'Activated', 'ecid': '1234567890ABCDEF'},
      'udid': '00008101-000C51441A40001E', 'model_name': 'iPhone 11', 'chip': {'name': 'A13'},
      'battery': {'cycle_count': 214, 'design_capacity': 3110}}
base.update({'ready': True, 'engine_ready': True, 'busy': False,
             'device': {'name': 'iPhone', 'product': 'iPhone12,1', 'board': 'N104AP'},
             'watch': {'mode': 'recovery', 'pwnd': ''}, 'device_details': DD})
with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    for lang in ('ar', 'en'):
        ctx = b.new_context(viewport={'width': 1280, 'height': 720}, device_scale_factor=2, bypass_csp=True)
        p = ctx.new_page(); p.set_content(ui_html())
        p.evaluate("window.pywebview={api:new Proxy({},{get:(t,k)=>k==='state'?()=>null:()=>Promise.resolve(null)})};window.dispatchEvent(new Event('pywebviewready'))")
        p.wait_for_timeout(250)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(c)=>setLanguage(c)", lang)
        p.evaluate("(s)=>render(s)", base)
        p.wait_for_timeout(200)
        p.evaluate("()=>page('device')"); p.wait_for_timeout(250)
        p.screenshot(path='/downloads/identity-recovery-%s.png' % lang)
        print('==', lang, p.evaluate("""()=>{const b=document.querySelector('[data-identity-rows]');
          return {text:b.innerText.replace(/\\n/g,' | ').slice(0,300),
                  notes:[...b.querySelectorAll('.fact-v')].map(v=>v.title).filter(Boolean).slice(0,3)}}"""))
        ctx.close()
    b.close()
