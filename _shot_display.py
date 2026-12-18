"""The display identity record card, in Arabic, through the app's own read path.

No iPhone here, so the nodes answer from a recorded fixture of the shape iornodes reads: a
plist per node with the keys the matrix names."""
import tempfile
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright

import app as A
import core as c
import displayrecord
import iornodes
from app import ui_html

tmp = tempfile.TemporaryDirectory()
c.DATA = Path(tmp.name)
studio = A.Studio()

DISPLAY = {'state': 'reported', 'node': 'AppleCLCD2', 'reason': '', 'tried': ['AppleCLCD2'],
           'values': {'Panel_ID': 'G9QK7123ABCD', 'LCDString': 'LPTSN-2841', 'DisplayAttributes': 'x'}}
AUTH = {'state': 'reported', 'node': 'roswell', 'reason': '', 'tried': ['mogul-display', 'roswell'],
        'values': {'auth-passed': '1', 'Serial': 'AUTH-77'}}
TOUCH = {'state': 'reported', 'node': 'AppleMultitouchSPI', 'reason': '',
         'tried': ['AppleMultitouchDevice', 'AppleMultitouchSPI'],
         'values': {'ConfigID': 'B388', 'FirmwareVersion': 'G3P-01', 'ProductID': '0x8020',
                    'ChipID': 'C1', 'Serial': 'MT-5512'}}


def fake_entry(root, node):
    if node == 'roswell':
        return AUTH
    if node == 'AppleMultitouchSPI':
        return TOUCH
    return {'state': 'absent', 'node': node, 'values': {}, 'reason': 'no_entry', 'tried': []}


with patch.object(iornodes, 'display', lambda root: DISPLAY), \
        patch.object(iornodes, 'entry', fake_entry):
    payload = studio.display_record()

print('fields', [(f['key'], f['state'], f['value'], f['source']) for f in payload['fields']])

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1000}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null,display_record:async()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(250)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(l)=>{setLanguage(l)}", 'ar')
    p.evaluate("()=>{page('diagnostics')}")
    p.evaluate("(r)=>{renderDisplayRecord(r)}", payload)
    p.evaluate("()=>{const c=document.querySelector('[data-display-fields]');if(c)c.closest('.card').id='dp-target'}")
    p.evaluate("()=>{let n=document.getElementById('dp-target');while(n){n.style.maxHeight='none';n.style.height='auto';n.style.overflow='visible';n=n.parentElement}document.documentElement.style.height='auto';document.body.style.height='auto';document.body.style.overflow='visible'}")
    p.wait_for_timeout(250)
    p.locator('#dp-target').screenshot(path='/downloads/display-record-ar.png')
    print('card text:', p.evaluate("()=>document.getElementById('dp-target').innerText.replace(/\\s+/g,' ').slice(0,400)"))
    p.evaluate("(l)=>{setLanguage(l)}", 'en')
    p.evaluate("(r)=>{renderDisplayRecord(r)}", payload)
    p.wait_for_timeout(200)
    p.locator('#dp-target').screenshot(path='/downloads/display-record-en.png')
    print('en text:', p.evaluate("()=>document.getElementById('dp-target').innerText.replace(/\\s+/g,' ').slice(0,600)"))
    b.close()
