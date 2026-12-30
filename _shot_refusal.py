"""The firmware card after a refused press, and the same card with nothing run yet."""
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c
from app import ui_html
tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
st = A.Studio(); base = st.state(0)
ROWS=[{'version':'18.3','build':'22D63','signed':True,'size_text':'7.6 GB'},
      {'version':'17.7','build':'21H16','signed':False,'size_text':'7.1 GB'}]
CASES = {
 'refused': {'tools': {'verify_firmware': {'ok': False, 'error': 'Телефон в режиме Normal (iOS загружен). Выключите его и включите в режиме Recovery.'}}},
 'untouched': {'tools': {}},
 'catalog': {'tools': {'catalog': ROWS}, 'fw_builds_at': '2026-12-30T08:12:00', 'fw_builds_model': 'iPhone12,1'},
}
with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    for name, patch in CASES.items():
        s = dict(base); s.update({'ready': True, 'engine_ready': True, 'busy': False, 'device': None,
                                  'watch': {'mode': 'absent'}, 'device_details': None})
        s.update(patch)
        ctx = b.new_context(viewport={'width': 1280, 'height': 720}, device_scale_factor=2, bypass_csp=True)
        p = ctx.new_page(); p.set_content(ui_html())
        p.evaluate("window.pywebview={api:new Proxy({},{get:(t,k)=>k==='state'?()=>null:()=>Promise.resolve(null)})};window.dispatchEvent(new Event('pywebviewready'))")
        p.wait_for_timeout(250)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(c)=>setLanguage(c)", 'en')
        p.evaluate("(s)=>render(s)", s); p.wait_for_timeout(200)
        p.evaluate("()=>page('firmware')"); p.wait_for_timeout(250)
        p.screenshot(path='/downloads/fw-%s.png' % name)
        el=p.query_selector('[data-tool-output="center"]')
        if el: el.scroll_into_view_if_needed(); p.wait_for_timeout(150); el.screenshot(path='/downloads/fw-%s-box.png' % name)
        print('==', name, p.evaluate("""()=>{const n=document.querySelector('[data-tool-output=\"center\"]');return n?n.innerText.replace(/\\n/g,' | ').slice(0,220):'MISSING'}"""))
        ctx.close()
    b.close()
