"""The Arduino page with the Pico boards in the COM list, in Arabic and English."""
import tempfile
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright

import app as A
import core as c
import picoboard
from app import ui_html

tmp = tempfile.TemporaryDirectory()
c.DATA = Path(tmp.name)
studio = A.Studio()

PORTS = [{'name': 'COM7', 'label': 'USB Serial Device', 'bridge': False, 'vendor': ''}]
PORTS_ANSWER = {'ports': PORTS, 'models': __import__('arduino_a5').models(),
                'boards': picoboard.boards(), 'baud': 9600}


def state(board, steps, verdict, state_name='running'):
    return {'state': state_name, 'port': 'COM7', 'model': 'pico2', 'board': board,
            'steps': steps, 'log': ['============ usbliter8 v1.0 ============',
                                    'Raspberry Pi Pico 2', 'waiting for device...',
                                    'got Apple DFU device: CPID 0x8030',
                                    ' PWND:[usbliter8]'],
            'verdict': verdict, 'sent': ''}


STEPS = [{'key': 'waiting', 'level': 'warn'},
         {'key': 'dfu', 'level': 'ok', 'params': {'ids': 'CPID 0x8030'}},
         {'key': 'pwned', 'level': 'ok', 'params': {'text': 'PWND:[usbliter8]'}}]

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 900}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("(a)=>{window.pywebview={api:{state:()=>null,arduino_ports:async()=>a.ports,arduino_state:async()=>a.state}}}",
               {'ports': PORTS_ANSWER, 'state': state('pico2', STEPS, 'pwned', 'done')})
    p.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(300)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("()=>{page('arduino')}")
    for lang, board, out in (('ar', 'pico2', '/downloads/boards-ar.png'),
                             ('en', 'pico2', '/downloads/boards-en.png'),
                             ('ar', 'pico', '/downloads/boards-rp2040-ar.png')):
        p.evaluate("(l)=>{setLanguage(l)}", lang)
        p.evaluate("()=>{loadArduinoPorts()}")
        p.wait_for_timeout(150)
        p.evaluate("(b)=>{const s=document.querySelector('[data-arduino-board]');if(s){s.value=b;renderBoardNote()}}", board)
        p.evaluate("(r)=>{renderArduino(r)}", state(board, STEPS, 'pwned', 'done'))
        p.evaluate("()=>{const c=document.querySelector('[data-arduino-state]');if(c)c.closest('.card').id='bd-target'}")
        p.evaluate("()=>{let n=document.getElementById('bd-target');while(n){n.style.maxHeight='none';n.style.height='auto';n.style.overflow='visible';n=n.parentElement}document.documentElement.style.height='auto';document.body.style.height='auto';document.body.style.overflow='visible'}")
        p.wait_for_timeout(200)
        p.locator('#bd-target').screenshot(path=out)
        print(out, p.evaluate("()=>document.getElementById('bd-target').innerText.replace(/\\s+/g,' ').slice(0,220)"))
        p.evaluate("()=>{document.getElementById('bd-target').removeAttribute('id')}")
    b.close()
