"""The device-details page with no phone attached, in Arabic, at 1366."""
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c
from app import ui_html

tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
studio = A.Studio(); state = studio.state(0)
state.update({'ready': True, 'engine_ready': True, 'busy': False, 'device': None,
              'watch': {'mode': 'absent'}, 'recovery': None,
              # what his session had: a card that was read once and has no phone behind it now
              'device_details': {'state': 'unavailable', 'message': '', 'fields': {}, 'closed': {}}})

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    for lang in ('ar', 'ru'):
        ctx = b.new_context(viewport={'width': 1366, 'height': 768}, device_scale_factor=2, bypass_csp=True)
        p = ctx.new_page(); p.set_content(ui_html())
        p.evaluate("window.pywebview={api:new Proxy({},{get:(t,k)=>k==='state'?()=>null:()=>Promise.resolve(null)})};window.dispatchEvent(new Event('pywebviewready'))")
        p.wait_for_timeout(250)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(t)=>{document.documentElement.dataset.theme=t}", 'violet')
        p.evaluate("(c)=>setLanguage(c)", lang)
        p.evaluate("(s)=>render(s)", state)
        p.wait_for_timeout(150)
        p.evaluate("()=>page('device')"); p.wait_for_timeout(250)
        # the card the technician opens with «Сведения об устройстве»
        p.evaluate("()=>{const b=document.querySelector('[data-open-details]');if(b)b.click()}"); p.wait_for_timeout(300)
        p.screenshot(path='/downloads/details-empty-%s.png' % lang)
        print('==', lang, p.evaluate("""()=>{const body=document.querySelector('[data-details-body]');
          const idn=document.querySelector('[data-identity-rows]');
          const cyr=/[\\u0400-\\u04FF]/;
          const txt=(n)=>n?n.innerText.trim():'';
          return {bodyChildren:body.children.length, body:txt(body).slice(0,160),
                  identityChildren:idn.children.length, identity:txt(idn).slice(0,160),
                  tables:document.querySelectorAll('[data-details-body] table').length,
                  cyrillic:cyr.test(txt(body)+txt(idn))}}"""))
        ctx.close()
    b.close()
