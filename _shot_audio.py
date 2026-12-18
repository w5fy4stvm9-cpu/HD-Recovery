"""The audio card, in Arabic, through the app's own read path with a recorded amplifier node."""
import tempfile
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright

import app as A
import core as c
import iornodes
from app import ui_html

tmp = tempfile.TemporaryDirectory()
c.DATA = Path(tmp.name)
studio = A.Studio()
AMP = {'state': 'reported', 'node': 'AppleCS35L27Amp', 'reason': '',
       'values': {'Product': 'CS35L27', 'Serial': 'AMP-4412'}}


def fake_entry(root, node):
    if node == 'AppleCS35L27Amp':
        return AMP
    return {'state': 'absent', 'node': node, 'values': {}, 'reason': 'no_entry'}


with patch.object(iornodes, 'entry', fake_entry):
    payload = studio.audio_record()
print('fields', [(f['key'], f['state']) for f in payload['fields']])

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1300}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null,audio_record:async()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(250)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(l)=>{setLanguage(l)}", 'ar')
    p.evaluate("()=>{page('diagnostics')}")
    p.evaluate("(r)=>{renderAudioRecord(r)}", payload)
    p.evaluate("()=>{const c=document.querySelector('[data-audio-fields]');if(c)c.closest('.card').id='aud-target'}")
    p.evaluate("()=>{let n=document.getElementById('aud-target');while(n){n.style.maxHeight='none';n.style.height='auto';n.style.overflow='visible';n=n.parentElement}document.documentElement.style.height='auto';document.body.style.height='auto';document.body.style.overflow='visible'}")
    p.wait_for_timeout(250)
    p.locator('#aud-target').screenshot(path='/downloads/audio-record-ar.png')
    print('text:', p.evaluate("()=>document.getElementById('aud-target').innerText.replace(/\\s+/g,' ').slice(0,260)"))
    b.close()
