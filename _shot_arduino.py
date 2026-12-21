"""The Arduino page with a run on it, in Arabic and Russian, for reading the Stop sentence."""
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c
from app import ui_html
import _page_fixture as fx

STEPS = [
    {'key': 'handshake', 'level': 'ok'},
    {'key': 'model', 'level': 'ok', 'params': {'model': 'iPhone 4S'}},
    {'key': 'cpid', 'level': 'ok', 'params': {'cpid': 'A5_8940', 'expected': 'A5_8940'}},
    {'key': 'reset', 'level': 'ok', 'params': {'pulse': '3'}},
    {'key': 'stage1', 'level': 'ok'},
    {'key': 'stage2', 'level': 'ok'},
    {'key': 'payload-status', 'level': 'warn', 'params': {'bad': '2', 'total': '18'}},
    {'key': 'done', 'level': 'ok'},
]
LOG = ['Please wait flashing checkm8..', 'iphone4s', 'A5_8940', '3', '2', '1',
       '1. heap feng-shui', '2. set global state', '    OUT: 0', '    OUT: 1F',
       '3. heap occupation', 'overwrite sending ...', '    OUT: 0', 'payload sending ...',
       'thanks: Synackuk for Arduino checkm8-a5', 'Done! Flashing Checkm8 A5']
ARD = {'state': 'failed', 'verdict': 'done-unconfirmed', 'port': 'COM5', 'model': 'iphone4s',
       'chip': 'a5', 'steps': STEPS, 'log': LOG, 'sent': 'iphone4s'}

tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
studio = A.Studio(); state = studio.state(0)
state['ready'] = True; state['engine_ready'] = True
state['arduino'] = ARD

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    for lang in ('ar', 'ru'):
        ctx = b.new_context(viewport={'width': 1400, 'height': 1000}, device_scale_factor=2, bypass_csp=True)
        p = ctx.new_page(); p.set_content(ui_html())
        p.evaluate("window.pywebview={api:new Proxy({},{get:(t,k)=>k==='state'?()=>null:()=>Promise.resolve(null)})};window.dispatchEvent(new Event('pywebviewready'))")
        p.wait_for_timeout(250)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(t)=>{document.documentElement.dataset.theme=t}", 'violet')
        p.evaluate("(c)=>setLanguage(c)", lang)
        p.evaluate("(s)=>render(s)", state)
        p.wait_for_timeout(200)
        p.evaluate("(v)=>page(v)", 'arduino'); p.wait_for_timeout(250)
        # the page polls arduino_state on open and the stub answers null, so the run is painted
        # again here: this script is for reading the sentence, not for testing the poll
        p.evaluate("(a)=>renderArduino(a)", ARD); p.wait_for_timeout(200)
        p.screenshot(path='/downloads/arduino-%s.png' % lang)
        print('==', lang, p.evaluate("""()=>{
          const n=document.querySelector('[data-view=arduino] p[data-key]');
          const r=n.getBoundingClientRect();
          return {note:n.textContent, w:Math.round(r.width), h:Math.round(r.height),
                  overflow:document.querySelector('[data-view=arduino]').scrollWidth>document.querySelector('[data-view=arduino]').clientWidth}}"""))
        ctx.close()
    b.close()
