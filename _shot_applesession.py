"""The Apple session view: the step rail, the session button, and the record, in Arabic and Russian."""
import json
import tempfile
from datetime import datetime
from pathlib import Path
from playwright.sync_api import sync_playwright
from app import ui_html
import applediag as a

tmp = tempfile.TemporaryDirectory()
store = Path(tmp.name) / 'apple-diagnostics.json'
open('/tmp/session-result.pdf', 'wb').write(b'%PDF-1.4 sample\n')
a.opened(store, 'DNPDD2620F00', 'console', when=datetime.fromisoformat('2026-12-22T21:10:00+02:00'))
a.mark_mode(store, 'DNPDD2620F00', when=datetime.fromisoformat('2026-12-22T21:12:30+02:00'))
a.record(store, 'DNPDD2620F00', 'mri', 'pass', now=datetime.fromisoformat('2026-12-22T21:15:00+02:00'))
a.attach_pdf(store, 'DNPDD2620F00', '/tmp/session-result.pdf', when=datetime.fromisoformat('2026-12-22T21:20:00+02:00'),
             folder=Path(tmp.name) / 'pdf')
card = a.card({'product': 'iPhone13,2', 'version': '27.2', 'serial': 'DNPDD2620F00', 'model': 'iPhone 12'},
              path=store)
payload = json.dumps(card, ensure_ascii=False)

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    for lang in ('ar', 'ru'):
        ctx = b.new_context(viewport={'width': 1366, 'height': 1000}, device_scale_factor=2, bypass_csp=True)
        p = ctx.new_page(); p.set_content(ui_html())
        p.evaluate("""(payload)=>{const card=JSON.parse(payload);
          window.pywebview={api:new Proxy({},{get:(t,k)=>{
            if(k==='state')return ()=>null;
            if(k==='apple_diagnostics')return async()=>card;
            return ()=>Promise.resolve(null)}})};
          window.dispatchEvent(new Event('pywebviewready'))}""", payload)
        p.wait_for_timeout(250)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("()=>{document.documentElement.dataset.theme='violet'}")
        p.evaluate("(c)=>setLanguage(c)", lang)
        p.evaluate("()=>page('applediag')")
        p.wait_for_timeout(200)
        p.evaluate("(c)=>renderAppleDiag(c)", card)
        p.wait_for_timeout(300)
        p.evaluate("()=>{const b=document.querySelector('[data-ad-rail]');if(b)b.scrollIntoView({block:'center'})}")
        p.wait_for_timeout(200)
        p.screenshot(path='/downloads/applesession-%s.png' % lang)
        print('==', lang, p.evaluate("""()=>{const rail=document.querySelector('[data-ad-rail]');
          const items=Array.from(rail.querySelectorAll('li')).map(li=>li.dataset.state+':'+li.textContent);
          const r=rail.getBoundingClientRect();
          return {items, box:{x:Math.round(r.x),y:Math.round(r.y),w:Math.round(r.width),h:Math.round(r.height)},
                  pdfLine:(document.querySelector('[data-ad-pdf-line]')||{}).textContent,
                  openLine:(document.querySelector('[data-ad-open-line]')||{}).textContent,
                  overflow:document.documentElement.scrollWidth>document.documentElement.clientWidth}}"""))
        ctx.close()
    b.close()
