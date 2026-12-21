"""The NAND page with one package pressed, in Arabic and Russian at 1366."""
import json
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c
from app import ui_html
import nandpackages as np

tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
studio = A.Studio(); state = studio.state(0)
state.update({'ready': True, 'engine_ready': True, 'busy': False})
payload = json.dumps(np.payload(), ensure_ascii=False)

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    for lang in ('ar', 'ru'):
        ctx = b.new_context(viewport={'width': 1366, 'height': 900}, device_scale_factor=2, bypass_csp=True)
        p = ctx.new_page(); p.set_content(ui_html())
        p.evaluate("""(payload)=>{const data=JSON.parse(payload);
          window.pywebview={api:new Proxy({},{get:(t,k)=>{
            if(k==='state')return ()=>null;
            if(k==='nand_packages')return async()=>data;
            if(k==='nand_matrix')return async()=>({status:'unavailable',reason:'',missing_path:''});
            return ()=>Promise.resolve(null)}})};
          window.dispatchEvent(new Event('pywebviewready'))}""", payload)
        p.wait_for_timeout(250)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        # The theme the app was showing him: violet, as the details-page probe sets it. Without
        # this line the page paints its startup default, which is light.
        p.evaluate("()=>{document.documentElement.dataset.theme='violet'}")
        p.evaluate("(c)=>setLanguage(c)", lang)
        p.evaluate("(s)=>render(s)", state)
        p.wait_for_timeout(120)
        p.evaluate("()=>page('nand')"); p.wait_for_timeout(400)
        p.evaluate("()=>{const b=document.querySelector('[data-np-base=BGA110]');if(b)b.click()}")
        p.wait_for_timeout(400)
        p.evaluate("()=>{const c=document.querySelector('[data-nand-packages]');if(c)c.scrollIntoView({block:'start'})}")
        p.wait_for_timeout(200)
        p.screenshot(path='/downloads/nand-%s.png' % lang)
        p.screenshot(path='/downloads/nand-%s-full.png' % lang, full_page=True)
        print('==', lang, p.evaluate("""()=>{const t=document.querySelector('[data-np-table]');
          const wrap=document.querySelector('.np-wrap');
          const rows=t.querySelectorAll('tbody tr').length;
          const heads=Array.from(t.querySelectorAll('thead th')).map(e=>e.textContent);
          const marks=t.querySelectorAll('td.np-mark').length;
          const yes=t.querySelectorAll('td.np-mark .np-y').length;
          const no=t.querySelectorAll('td.np-mark .np-n').length;
          const un=t.querySelectorAll('td.np-mark .np-u').length;
          const pressed=Array.from(document.querySelectorAll('[data-np-base]')).map(b=>b.dataset.npBase+':'+b.getAttribute('aria-pressed')+':'+b.textContent);
          return {rows, cols:heads.length, heads:heads.slice(0,9), marks, yes, no, un,
                  scrollW:wrap?Math.round(wrap.scrollWidth):0, clientW:wrap?Math.round(wrap.clientWidth):0,
                  count:(document.querySelector('[data-np-count]')||{}).textContent, pressed}}"""))
        ctx.close()
    b.close()
