"""The panic ranking card, in Arabic and Russian, with a report from this phone."""
import json
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from app import ui_html
import panicrank

tmp = tempfile.TemporaryDirectory()
reader = {'state': 'ok', 'product': 'iPhone13,2', 'reason': 'panic: ENOSPC: no space left on device',
          'blob': 'panicString: userspace watchdog timeout: no checkins from watchdogd in 180 seconds',
          'fields': {'os_version': '27.2'}, 'code': '0x1',
          'verdict': {'kind': 'watchdog_timeout', 'seconds': 180, 'evidence': 'watchdog timeout'},
          'action': {'text': '', 'needs_service': True}}
context = {'product': 'iPhone13,2', 'os_version': '27.2',
           'disk_text': 'TotalDataAvailable: 300000000\nTotalDataCapacity: 128000000000',
           'gauge': {'values': {'BatteryCurrentCapacity': 12, 'AppleRawMaxCapacity': 2600, 'DesignCapacity': 3200}}}
view = panicrank.rank(reader, context)
payload = json.dumps(view, ensure_ascii=False)

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    for lang in ('ar', 'ru'):
        ctx = b.new_context(viewport={'width': 1366, 'height': 1000}, device_scale_factor=2, bypass_csp=True)
        p = ctx.new_page(); p.set_content(ui_html())
        p.evaluate("""(payload)=>{const view=JSON.parse(payload);
          window.pywebview={api:new Proxy({},{get:(t,k)=>{
            if(k==='state')return ()=>null;
            if(k==='panic_rank')return async()=>view;
            return ()=>Promise.resolve(null)}})};
          window.dispatchEvent(new Event('pywebviewready'))}""", payload)
        p.wait_for_timeout(250)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("()=>{document.documentElement.dataset.theme='violet'}")
        p.evaluate("(c)=>setLanguage(c)", lang)
        p.evaluate("()=>page('panic')")
        p.wait_for_timeout(150)
        p.evaluate("(v)=>panicRankRender(v)", view)
        p.wait_for_timeout(250)
        p.evaluate("()=>{const b=document.querySelector('[data-pr-rows]');if(b)b.scrollIntoView({block:'center'})}")
        p.wait_for_timeout(200)
        p.screenshot(path='/downloads/panicrank-%s.png' % lang)
        print('==', lang, p.evaluate("""()=>{const rows=document.querySelector('[data-pr-rows]');
          const box=rows.getBoundingClientRect();
          return {n:rows.querySelectorAll('li').length,
                  titles:Array.from(rows.querySelectorAll('.pr-title')).map(e=>e.textContent),
                  checks:Array.from(document.querySelectorAll('[data-pr-checks] li')).length,
                  box:{x:Math.round(box.x),y:Math.round(box.y),w:Math.round(box.width),h:Math.round(box.height)}}}"""))
        ctx.close()
    b.close()
