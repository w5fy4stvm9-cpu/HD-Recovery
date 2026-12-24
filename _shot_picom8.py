"""The picom8 section, in Arabic and English, through the app's own ports payload and start branch."""
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

import app as A
import core as c
from app import ui_html

tmp = tempfile.TemporaryDirectory()
c.DATA = Path(tmp.name)
studio = A.Studio()

PORTS = studio.arduino_ports()
START = studio.arduino_start('', 'ipad3', 'picom8', 'a5')
STATE = studio.arduino_state()
print('start ok:', START, 'state:', STATE['state'], STATE.get('plan', {}).get('image'))

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1400}, device_scale_factor=2, bypass_csp=True)
    for lang in ('ar', 'en'):
        p = ctx.new_page()
        p.set_content(ui_html())
        p.evaluate("""(data)=>{
          window.pywebview={api:{state:()=>null,
            arduino_ports:()=>Promise.resolve(data.ports),
            arduino_start:()=>Promise.resolve(data.start),
            arduino_state:()=>Promise.resolve(data.state),
            arduino_cancel:()=>Promise.resolve({ok:true})}};
          window.dispatchEvent(new Event('pywebviewready'));
        }""", {'ports': PORTS, 'start': START, 'state': STATE})
        p.wait_for_timeout(300)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("()=>{page('arduino')}")
        p.evaluate("(l)=>{setLanguage(l)}", lang)
        p.evaluate("async()=>{await loadArduinoPorts()}")
        p.wait_for_timeout(200)
        p.select_option('[data-arduino-board]', 'picom8')
        p.wait_for_timeout(200)
        p.select_option('[data-arduino-model]', 'ipad3')
        p.wait_for_timeout(200)
        p.evaluate("(s)=>{renderArduino(s)}", STATE)
        p.evaluate("()=>{const p=document.querySelector('[data-picom8-panel]');if(p)p.closest('.card').id='p8-target'}")
        p.evaluate("()=>{let n=document.getElementById('p8-target');while(n){n.style.maxHeight='none';n.style.height='auto';n.style.overflow='visible';n=n.parentElement}document.documentElement.style.height='auto';document.body.style.height='auto';document.body.style.overflow='visible'}")
        p.wait_for_timeout(200)
        out = '/downloads/picom8-%s.png' % lang
        p.locator('#p8-target').screenshot(path=out)
        print(out, p.evaluate("()=>document.getElementById('p8-target').innerText.replace(/\\s+/g,' ').slice(0,260)"))
        p.close()
    b.close()
