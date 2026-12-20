"""The Arduino checkm8 A5 page, in Arabic, driven through the app's own run path.

No board is attached to this machine, so the board's lines come from the sketch's own text:
every line below is one the sketch prints, in the order it prints it. Three shots: the page
before a port is chosen, a clean run, and the run whose `Done!` followed a packet the phone
refused."""
import tempfile
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright

import app as A
import core as c
import arduino_a5 as a
import picoboard
from app import ui_html
from test_arduino_a5 import FakeLink, HAPPY, REFUSED

tmp = tempfile.TemporaryDirectory()
c.DATA = Path(tmp.name)
studio = A.Studio()

IDLE = {'state': 'idle', 'steps': [], 'log': [], 'verdict': ''}


def finished(lines):
    """One finished run, through the real worker, with a fake board that prints the sketch's lines."""
    studio._arduino = {'state': 'running', 'port': 'COM7', 'model': 'ipad3',
                       'steps': [], 'log': [], 'verdict': '', 'sent': ''}
    with patch.object(a, 'Link', lambda name, baud=9600: FakeLink(lines)):
        studio._arduino_worker('COM7', 'ipad3')
    return studio.arduino_state()


PORTS = [{'name': 'COM7', 'label': 'Arduino Uno', 'bridge': True, 'vendor': 'Arduino'},
         {'name': 'COM4', 'label': 'FTDI FT232R', 'bridge': True, 'vendor': 'FTDI'}]
PORTS_ANSWER = {'ports': PORTS, 'models': a.models(), 'boards': picoboard.boards(),
                'chips': a.chips(), 'chip': a.DEFAULT_CHIP, 'baud': a.BAUD}

SHOTS = ((IDLE, '', '/downloads/arduino-a5-ar-noport.png'),
         (finished(HAPPY), 'COM7', '/downloads/arduino-a5-ar.png'),
         (finished(REFUSED), 'COM7', '/downloads/arduino-a5-ar-unconfirmed.png'))

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    for state, port, out in SHOTS:
        ctx = b.new_context(viewport={'width': 1400, 'height': 1100}, device_scale_factor=2, bypass_csp=True)
        p = ctx.new_page()
        p.set_content(ui_html())
        p.evaluate("(r)=>{window.pywebview={api:{state:()=>null,arduino_ports:async()=>r,"
                   "arduino_state:async()=>null,arduino_start:async()=>({ok:true}),"
                   "arduino_cancel:async()=>({ok:true})}};window.dispatchEvent(new Event('pywebviewready'))}",
                   PORTS_ANSWER)
        p.wait_for_timeout(250)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(l)=>{setLanguage(l)}", 'ar')
        p.evaluate("()=>{page('arduino')}")
        p.evaluate("async()=>{await loadArduinoPorts()}")
        p.wait_for_timeout(200)
        # the port and the phone model chosen the way the technician leaves them before Start
        if port:
            p.select_option('[data-arduino-port]', port)
            p.evaluate("()=>{document.querySelector('[data-arduino-model]').value='ipad3'}")
        p.evaluate("(r)=>{renderArduino(r)}", state)
        p.wait_for_timeout(250)
        # The shell scrolls inside the window; let the whole page stand at its full height so the
        # shot carries the card and the notes under it, not a scrollbar.
        p.evaluate("()=>{let n=document.querySelector('[data-view=arduino] .card');while(n){n.style.maxHeight='none';n.style.height='auto';n.style.overflow='visible';n=n.parentElement}document.documentElement.style.height='auto';document.body.style.height='auto';document.body.style.overflow='visible'}")
        p.set_viewport_size({'width': 1400, 'height': 1500})
        p.wait_for_timeout(200)
        p.screenshot(path=out, full_page=True)
        print(out, '| state', state['state'], '| verdict', state['verdict'],
              '| steps', len(state['steps']), '| log lines', len(state['log']))
        print('   port:', repr(p.evaluate("()=>document.querySelector('[data-arduino-port]').value")),
              '| model:', p.evaluate("()=>document.querySelector('[data-arduino-model]').value"),
              '| notes hidden:', p.evaluate("()=>document.querySelector('[data-arduino-port-notes]').hidden"))
        ctx.close()
    b.close()
