"""The camera record card, in Arabic, through the app's own read path with a recorded node."""
import plistlib
import tempfile
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright

import app as A
import core as c
import iornodes
from app import ui_html
from test_camerarecord import FULL

tmp = tempfile.TemporaryDirectory()
c.DATA = Path(tmp.name)
studio = A.Studio()
TEXT = plistlib.dumps(FULL).decode('utf-8')
ANSWER = {'state': 'reported', 'node': 'AppleH20CamIn', 'values': iornodes.parse(TEXT),
          'raw': TEXT, 'reason': '', 'tried': []}


def fake_entry(root, node):
    if node == 'AppleH20CamIn':
        return ANSWER
    return {'state': 'absent', 'node': node, 'values': {}, 'raw': '', 'reason': 'no_entry', 'tried': []}


with patch.object(iornodes, 'entry', fake_entry):
    payload = studio.camera_record()
print('fields', [(f['key'], f['state']) for f in payload['fields']])

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1200}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null,camera_record:async()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(250)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(l)=>{setLanguage(l)}", 'ar')
    p.evaluate("()=>{page('diagnostics')}")
    p.evaluate("(r)=>{renderCameraRecord(r)}", payload)
    p.evaluate("()=>{const c=document.querySelector('[data-camera-fields]');if(c)c.closest('.card').id='cam-target'}")
    p.evaluate("()=>{let n=document.getElementById('cam-target');while(n){n.style.maxHeight='none';n.style.height='auto';n.style.overflow='visible';n=n.parentElement}document.documentElement.style.height='auto';document.body.style.height='auto';document.body.style.overflow='visible'}")
    p.wait_for_timeout(250)
    p.locator('#cam-target').screenshot(path='/downloads/camera-record-ar.png')
    print('text:', p.evaluate("()=>document.getElementById('cam-target').innerText.replace(/\\s+/g,' ').slice(0,300)"))
    b.close()
