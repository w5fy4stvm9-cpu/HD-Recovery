"""The SysCfg component map page, in Arabic and Russian at 1366."""
import json
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c
from app import ui_html
import syscfgmap

tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
studio = A.Studio(); state = studio.state(0)
state.update({'ready': True, 'engine_ready': True, 'busy': False})
payload = json.dumps(syscfgmap.payload(), ensure_ascii=False)

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    for lang in ('ar', 'ru'):
        ctx = b.new_context(viewport={'width': 1366, 'height': 900}, device_scale_factor=2, bypass_csp=True)
        p = ctx.new_page(); p.set_content(ui_html())
        p.evaluate("""(payload)=>{const data=JSON.parse(payload);
          window.pywebview={api:new Proxy({},{get:(t,k)=>{
            if(k==='state')return ()=>null;
            if(k==='syscfg_map')return async()=>data;
            return ()=>Promise.resolve(null)}})};
          window.dispatchEvent(new Event('pywebviewready'))}""", payload)
        p.wait_for_timeout(250)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("()=>{document.documentElement.dataset.theme='violet'}")
        p.evaluate("(c)=>setLanguage(c)", lang)
        p.evaluate("(s)=>render(s)", state)
        p.wait_for_timeout(120)
        p.evaluate("()=>page('syscfg')"); p.wait_for_timeout(500)
        p.screenshot(path='/downloads/syscfg-%s.png' % lang)
        print('==', lang, p.evaluate("""()=>{const t=document.querySelector('[data-sc-table]');
          const heads=Array.from(t.querySelectorAll('thead th')).map(e=>e.textContent);
          const rows=t.querySelectorAll('tbody tr').length;
          const first=Array.from(t.querySelectorAll('tbody tr')[0].querySelectorAll('td')).map(e=>e.textContent);
          const uncertain=Array.from(t.querySelectorAll('td.sc-uncertain')).map(e=>e.textContent);
          return {rows, heads, first, uncertain,
                  intro:(document.querySelector('[data-view=syscfg] .notice')||{}).textContent,
                  state:(document.querySelector('[data-sc-state]')||{}).hidden}}"""))
        ctx.close()
    b.close()
