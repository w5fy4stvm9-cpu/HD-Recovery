"""The dashboard device card: phone in Recovery with the exit button, and a booted phone."""
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c
from app import ui_html

CASES = [
    ('recovery', {'mode': 'recovery'}, None),
    ('recovery-failed', {'mode': 'recovery'},
     {'error': 'irecovery: الهاتف لم يستجب لإعادة التشغيل. تحقق من الكابل وأعد المحاولة.'}),
    ('booted', {'mode': 'booted'}, None),
]

tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
studio = A.Studio(); base = studio.state(0)

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    for lang in ('ar', 'ru'):
        for name, watch, tool in CASES:
            state = dict(base)
            state.update({'ready': True, 'engine_ready': True, 'watch': watch, 'busy': False,
                          'device': {'name': 'iPhone', 'product': 'iPhone13,2', 'board': 'd53gAP'},
                          'tools': dict(base.get('tools') or {})})
            if tool:
                state['tools']['exit_recovery'] = tool
            ctx = b.new_context(viewport={'width': 1366, 'height': 768}, device_scale_factor=2, bypass_csp=True)
            p = ctx.new_page(); p.set_content(ui_html())
            p.evaluate("window.pywebview={api:new Proxy({},{get:(t,k)=>k==='state'?()=>null:()=>Promise.resolve(null)})};window.dispatchEvent(new Event('pywebviewready'))")
            p.wait_for_timeout(250)
            p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
            p.evaluate("(t)=>{document.documentElement.dataset.theme=t}", 'violet')
            p.evaluate("(c)=>setLanguage(c)", lang)
            p.evaluate("(s)=>render(s)", state)
            p.wait_for_timeout(150)
            p.evaluate("()=>page('dashboard')"); p.wait_for_timeout(250)
            out = '/downloads/card-%s-%s.png' % (name, lang)
            p.screenshot(path=out)
            print('==', name, lang, p.evaluate("""()=>{const card=document.querySelector('[data-view=dashboard] .pair .card');
              const b=card.querySelector('[data-exit-recovery]');
              const n=card.querySelector('[data-exit-note]');
              const btn=[...card.querySelectorAll('.device-actions button')].map(x=>({t:x.textContent.trim(),hidden:x.hidden,
                box:(()=>{const r=x.getBoundingClientRect();return [Math.round(r.width),Math.round(r.height)]})()}));
              const r=b.getBoundingClientRect();
              return {exit:{hidden:b.hidden, box:[Math.round(r.width),Math.round(r.height)], text:b.textContent.trim()},
                      note:{hidden:n.hidden, text:n.textContent.trim()}, buttons:btn,
                      overflow:card.scrollWidth>card.clientWidth+1}}"""))
            ctx.close()
    b.close()
