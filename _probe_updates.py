import sys, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c
from app import ui_html

theme = sys.argv[1] if len(sys.argv) > 1 else 'light'
tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
studio = A.Studio(); state = studio.state(0)
state['ready'] = True; state['engine_ready'] = True
state['version'] = c.VERSION
state['tools'] = dict(state.get('tools') or {})
state['tools']['updates'] = {'status': 'ok', 'newer': True, 'latest': 'v1.23.16', 'current': c.VERSION}

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1366, 'height': 768}, device_scale_factor=1, bypass_csp=True)
    p = ctx.new_page()
    errs = []
    p.on('console', lambda m: errs.append(m.type + ': ' + m.text) if m.type in ('error',) else None)
    p.on('pageerror', lambda e: errs.append('pageerror: ' + str(e)))
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:new Proxy({},{get:(t,k)=>k==='state'?()=>null:()=>Promise.resolve(null)})};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(300)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(t)=>{document.documentElement.dataset.theme=t}", theme)
    p.evaluate("(c)=>setLanguage(c)", 'ar')
    p.evaluate("(s)=>render(s)", state)
    p.wait_for_timeout(200)
    p.evaluate("()=>page('updates')"); p.wait_for_timeout(300)
    p.screenshot(path='/downloads/probe-updates-%s.png' % theme)
    print(p.evaluate("""()=>{
      const s=document.querySelector('[data-view=updates]');
      const r=s.getBoundingClientRect();
      const cs=getComputedStyle(s);
      const cards=Array.from(s.querySelectorAll('.card')).map(c=>{const b=c.getBoundingClientRect();
        return {h:Math.round(b.height), w:Math.round(b.width), disp:getComputedStyle(c).display}});
      const m=document.querySelector('.main').getBoundingClientRect();
      return {section:{x:Math.round(r.x),y:Math.round(r.y),w:Math.round(r.width),h:Math.round(r.height),
              display:cs.display, hidden:s.hidden, kids:s.children.length, vis:cs.visibility},
              main:{x:Math.round(m.x),y:Math.round(m.y),w:Math.round(m.width),h:Math.round(m.height)},
              cards, bodyH:document.body.scrollHeight, page:currentPage}}"""))
    print('ERRORS:', errs[:6])
    ctx.close(); b.close()
