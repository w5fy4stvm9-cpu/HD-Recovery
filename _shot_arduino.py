"""The Arduino checkm8 A5 page, in Arabic, driven through the app's own run path.

No board is attached to this machine, so the board's lines come from the sketch's own text:
every line below is one the sketch prints, in the order it prints it."""
import tempfile
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright

import app as A
import core as c
import arduino_a5 as a
from app import ui_html
from test_arduino_a5 import FakeClock, FakeLink, HAPPY

tmp = tempfile.TemporaryDirectory()
c.DATA = Path(tmp.name)
studio = A.Studio()

# One finished run, through the real worker, with a fake board that prints the sketch's lines.
studio._arduino = {'state': 'running', 'port': 'COM7', 'model': 'ipad3',
                   'steps': [], 'log': [], 'verdict': '', 'sent': ''}
with patch.object(a, 'Link', lambda name, baud=9600: FakeLink(HAPPY)), \
        patch.object(a, 'run', lambda port, model, on_event=None, should_stop=None: a.run.__wrapped__(port, model, on_event=on_event, should_stop=should_stop, link=FakeLink(HAPPY), clock=FakeClock(), sleep=lambda s: None)) if hasattr(a.run, '__wrapped__') else patch.object(a, 'Link', lambda name, baud=9600: FakeLink(HAPPY)):
    studio._arduino_worker('COM7', 'ipad3')
state = studio.arduino_state()

PORTS = [{'name': 'COM7', 'label': 'Arduino Uno', 'bridge': True, 'vendor': 'Arduino'},
         {'name': 'COM4', 'label': 'FTDI FT232R', 'bridge': True, 'vendor': 'FTDI'}]

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1150}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null,arduino_ports:async()=>({ports:[],models:[]}),arduino_state:async()=>null,arduino_start:async()=>({ok:true}),arduino_cancel:async()=>({ok:true})}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(250)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(l)=>{setLanguage(l)}", 'ar')
    p.evaluate("()=>{page('arduino')}")
    # the port and model lists the page would have loaded from arduino_ports()
    p.evaluate("""(data)=>{
      const portSel=document.querySelector('[data-arduino-port]');
      portSel.replaceChildren();
      for(const item of data.ports){const o=document.createElement('option');o.value=item.name;o.textContent=item.name+' · '+item.label;portSel.append(o)}
      const modelSel=document.querySelector('[data-arduino-model]');
      for(const m of data.models){const o=document.createElement('option');o.value=m.key;o.textContent=m.label+' · '+m.cpid;modelSel.append(o)}
      modelSel.value='ipad3'}""", {'ports': PORTS, 'models': a.models()})
    p.evaluate("(r)=>{renderArduino(r)}", state)
    p.wait_for_timeout(250)
    p.screenshot(path='/downloads/arduino-a5-ar.png')
    print('state', state['state'], '| verdict', state['verdict'], '| steps', len(state['steps']),
          '| log lines', len(state['log']))
    print('page text:', p.evaluate("()=>document.querySelector('[data-view=arduino]').innerText.replace(/\\s+/g,' ').slice(0,300)"))
    b.close()
