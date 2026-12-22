"""The mode history on the device card, in Arabic and Russian, with a phone that moved
Normal -> Recovery -> DFU -> Normal."""
import json
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c
from app import ui_html

tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
studio = A.Studio(); state = studio.state(0)
history = [
    {'at': '2026-12-22T19:41:07', 'mode': 'booted', 'pwnd': ''},
    {'at': '2026-12-22T19:44:52', 'mode': 'recovery', 'pwnd': ''},
    {'at': '2026-12-22T19:47:30', 'mode': 'dfu', 'pwnd': 'checkm8'},
    {'at': '2026-12-22T19:52:11', 'mode': 'booted', 'pwnd': ''},
]
state.update({'ready': True, 'engine_ready': True, 'busy': False,
              'watch': {'mode': 'booted', 'pwnd': ''}, 'mode_history': history})

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    for lang in ('ar', 'ru'):
        ctx = b.new_context(viewport={'width': 1366, 'height': 900}, device_scale_factor=2, bypass_csp=True)
        p = ctx.new_page(); p.set_content(ui_html())
        p.evaluate("""()=>{window.pywebview={api:new Proxy({},{get:(t,k)=>{
            if(k==='state')return ()=>null;return ()=>Promise.resolve(null)}})};
          window.dispatchEvent(new Event('pywebviewready'))}""")
        p.wait_for_timeout(250)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("()=>{document.documentElement.dataset.theme='violet'}")
        p.evaluate("(c)=>setLanguage(c)", lang)
        p.evaluate("(s)=>render(s)", state)
        p.wait_for_timeout(200)
        p.evaluate("()=>{const b=document.querySelector('[data-mode-history]');if(b)b.scrollIntoView({block:'center'})}")
        p.wait_for_timeout(250)
        p.screenshot(path='/downloads/modehistory-%s.png' % lang)
        print('==', lang, p.evaluate("""()=>{const box=document.querySelector('[data-mode-history]');
          if(!box)return {found:false};
          const items=Array.from(box.querySelectorAll('li')).map(li=>li.textContent);
          const r=box.getBoundingClientRect();
          return {found:true,hidden:box.hidden,items,note:(box.querySelector('[data-mode-history-note]')||{}).textContent,
                  title:(box.querySelector('.mh-title')||{}).textContent,
                  width:Math.round(r.width),height:Math.round(r.height),
                  overflow:document.documentElement.scrollWidth>document.documentElement.clientWidth,
                  box:{x:Math.round(r.x),y:Math.round(r.y),w:Math.round(r.width),h:Math.round(r.height)}}}"""))
        ctx.close()
    b.close()
