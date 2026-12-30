"""The device card's illustration in every state, at 1280x720, so the frame can be looked at."""
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c
from app import ui_html

tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
studio = A.Studio(); base = studio.state(0)
DEVICE = {'name': 'iPhone', 'product': 'iPhone14,2', 'board': 'D63AP'}
DETAILS = {'state': 'ok', 'message': '', 'fields': {'product': 'iPhone14,2', 'serial': 'F17XR0ABCDEF'},
           'udid': '00008110-000A1D2E3F40001E', 'model_name': 'iPhone 13 Pro', 'chip': {'name': 'A15'},
           'battery': {'cycle_count': 214, 'design_capacity': 3095}}
CASES = [
    ('recovery', {'device': DEVICE, 'watch': {'mode': 'recovery', 'pwnd': ''}, 'device_details': None, 'busy': False, 'progress': 0}),
    ('dfu', {'device': DEVICE, 'watch': {'mode': 'dfu', 'pwnd': ''}, 'device_details': None, 'busy': False, 'progress': 0}),
    ('normal', {'device': DEVICE, 'watch': {'mode': 'booted', 'pwnd': ''}, 'device_details': DETAILS, 'busy': False, 'progress': 0}),
    ('disconnected', {'device': None, 'watch': {'mode': 'absent', 'pwnd': ''}, 'device_details': None, 'busy': False, 'progress': 0}),
    ('restoring', {'device': DEVICE, 'watch': {'mode': 'recovery', 'pwnd': ''}, 'device_details': None, 'busy': True, 'progress': 42}),
]
with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    for name, patch in CASES:
        state = dict(base); state.update({'ready': True, 'engine_ready': True}); state.update(patch)
        ctx = b.new_context(viewport={'width': 1280, 'height': 720}, device_scale_factor=2, bypass_csp=True)
        p = ctx.new_page(); p.set_content(ui_html())
        p.evaluate("window.pywebview={api:new Proxy({},{get:(t,k)=>k==='state'?()=>null:()=>Promise.resolve(null)})};window.dispatchEvent(new Event('pywebviewready'))")
        p.wait_for_timeout(200)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(c)=>setLanguage(c)", 'en')
        p.evaluate("(s)=>render(s)", state)
        p.wait_for_timeout(200)
        p.evaluate("()=>page('dashboard')"); p.wait_for_timeout(250)
        card = p.query_selector('.phone-card')
        card.screenshot(path='/downloads/device-card-%s.png' % name)
        p.screenshot(path='/downloads/device-page-%s.png' % name)
        print('==', name, p.evaluate("""()=>{const ph=document.querySelector('.phone-area .phone');
          if(!ph)return {phone:false};
          const cs=getComputedStyle(ph);
          return {phone:true, shadow:cs.boxShadow, border:cs.borderTopWidth+' '+cs.borderTopColor,
                  state:(document.querySelector('.phone-area')||{}).dataset.avatar}}"""))
        ctx.close()
    b.close()
