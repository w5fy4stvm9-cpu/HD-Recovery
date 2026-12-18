"""The board page with the five chips listed, in Arabic and English."""
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

import app as A
import arduino_a5
import core as c
import picoboard

tmp = tempfile.TemporaryDirectory()
c.DATA = Path(tmp.name)
studio = A.Studio()

PORTS = [{'name': 'COM7', 'label': 'USB Serial Device', 'bridge': False, 'vendor': ''}]
PORTS_ANSWER = {'ports': PORTS, 'models': arduino_a5.models(), 'boards': picoboard.boards(),
                'chips': arduino_a5.chips(), 'chip': arduino_a5.DEFAULT_CHIP, 'baud': 9600}
IDLE = {'state': 'idle', 'steps': [], 'log': [], 'verdict': ''}

with sync_playwright() as pw:
    launch = {'headless': True, 'args': ['--no-sandbox']}
    if Path('/usr/bin/google-chrome').exists():
        launch['executable_path'] = '/usr/bin/google-chrome'   # Linux bench; CI uses the bundled build
    b = pw.chromium.launch(**launch)
    ctx = b.new_context(viewport={'width': 1400, 'height': 1000}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(A.ui_html())
    p.evaluate("(a)=>{window.pywebview={api:{state:()=>null,arduino_ports:async()=>a.ports,arduino_state:async()=>a.state}}}",
               {'ports': PORTS_ANSWER, 'state': IDLE})
    p.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(300)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("()=>{page('arduino')}")
    p.evaluate("async()=>{await loadArduinoPorts()}")
    p.wait_for_timeout(200)

    shots = (('ar', 'a5', 'arduino', '/downloads/chips-ar-a5.png'),
             ('ar', 'a12', 'arduino', '/downloads/chips-ar-a12.png'),
             ('en', 'a13', 'pico2', '/downloads/chips-en-a13.png'))
    for lang, chip, board, out in shots:
        p.evaluate("(l)=>{setLanguage(l)}", lang)
        p.evaluate("async()=>{await loadArduinoPorts()}")
        p.wait_for_timeout(120)
        p.evaluate("(b)=>{const s=document.querySelector('[data-arduino-board]');s.value=b;s.onchange()}", board)
        p.click('[data-arduino-chips] .chiprow[data-chip="%s"]' % chip)
        p.wait_for_timeout(120)
        p.evaluate("()=>{const c=document.querySelector('[data-arduino-chips]');c.closest('.card').id='bd-target'}")
        p.evaluate("()=>{let n=document.getElementById('bd-target');while(n){n.style.maxHeight='none';n.style.height='auto';n.style.overflow='visible';n=n.parentElement}document.documentElement.style.height='auto';document.body.style.height='auto';document.body.style.overflow='visible'}")
        p.wait_for_timeout(200)
        p.locator('#bd-target').screenshot(path=out)
        print(out, p.evaluate("()=>document.getElementById('bd-target').innerText.replace(/\\s+/g,' ').slice(0,200)"))
        p.evaluate("()=>{document.getElementById('bd-target').removeAttribute('id')}")
    b.close()
