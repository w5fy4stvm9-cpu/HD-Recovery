"""The sensors and buttons card, in Arabic and English, through the app's own read path.

No iPhone here: the Face ID and Touch ID nodes answer from recorded shapes."""
import tempfile
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright

import app as A
import sensorsrecord
import core as c
import iornodes
from app import ui_html

tmp = tempfile.TemporaryDirectory()
c.DATA = Path(tmp.name)
studio = A.Studio()

def entry(state='reported', node='', values=None, reason=''):
    return {'state': state, 'node': node, 'values': values or {}, 'reason': reason, 'tried': []}


def payload(face=True):
    answers = {'ApplePearlSEPDriver': entry('reported', 'ApplePearlSEPDriver',
                                            {'PearlSerial': 'P1234', 'AuthPass': '1'})} if face else {}

    def fake(root, node):
        return answers.get(node) or entry('absent', node, reason='no_entry')

    with patch.object(iornodes, 'entry', fake):
        return studio.sensors_record()


with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1200}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null,sensors_record:async()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(250)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("()=>{page('diagnostics')}")
    for lang, out in (('ar', '/downloads/sensors-record-ar.png'),
                      ('en', '/downloads/sensors-record-en.png')):
        p.evaluate("(l)=>{setLanguage(l)}", lang)
        p.evaluate("(r)=>{renderSensorsRecord(r)}", payload())
        p.evaluate("()=>{const c=document.querySelector('[data-sensors-fields]');if(c)c.closest('.card').id='sn-target'}")
        p.evaluate("()=>{let n=document.getElementById('sn-target');while(n){n.style.maxHeight='none';n.style.height='auto';n.style.overflow='visible';n=n.parentElement}document.documentElement.style.height='auto';document.body.style.height='auto';document.body.style.overflow='visible'}")
        p.wait_for_timeout(200)
        p.locator('#sn-target').screenshot(path=out)
        print(out, p.evaluate("()=>document.getElementById('sn-target').innerText.replace(/\\s+/g,' ').slice(0,240)"))
    b.close()
