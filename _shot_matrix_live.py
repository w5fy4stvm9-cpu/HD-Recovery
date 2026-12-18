"""The matrix screen driven through the app's own read path with a recorded bench read.

There is no iPhone on this machine, so the reads below are the fixtures from
test_matrix_readings.py: a real AppleSmartBattery plist shape, the battery and disk-usage domain
answers, and the lockdown identity. Everything above them is the app's own code."""
import tempfile
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from playwright.sync_api import sync_playwright

import app as A
import core as c
import gauge
import matrix_readings as r
from app import ui_html
from test_matrix_readings import DISK, DOMAIN, FIELDS, gauge_answer

tmp = tempfile.TemporaryDirectory()
c.DATA = Path(tmp.name)
studio = A.Studio()
studio._device_details = {'state': 'ok', 'fields': dict(FIELDS)}
with patch.object(c, 'attached_state', lambda root, timeout=20: ('booted', '')), \
        patch.object(r, 'read', lambda root: {'disk': DISK, 'battery': DOMAIN, 'problems': []}), \
        patch.object(gauge, 'read', lambda root: gauge_answer()):
    payload = studio.diagnostics_matrix_view()

counts = {}
for card in payload['cards']:
    for state, n in card['counts'].items():
        counts[state] = counts.get(state, 0) + n
print('mode', payload['mode'], payload['mode_label'], '| counts', counts)

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1200}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(200)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(l)=>{setLanguage(l)}", 'ar')
    p.evaluate("(v)=>{page(v)}", 'diagnostics')
    p.evaluate("(r)=>{renderMatrix(r)}", payload)
    p.evaluate("()=>{const c=document.querySelector('[data-matrix]');if(c)c.closest('.card').id='mx-target'}")
    p.evaluate("()=>{let n=document.getElementById('mx-target');while(n){n.style.maxHeight='none';n.style.height='auto';n.style.overflow='visible';n=n.parentElement}document.documentElement.style.height='auto';document.body.style.height='auto';document.body.style.overflow='visible'}")
    p.wait_for_timeout(250)
    full = '/downloads/matrix-read-full.png'
    p.screenshot(path=full, full_page=True)
    box = p.evaluate("()=>{const r=document.getElementById('mx-target').getBoundingClientRect();return {y:r.y,h:r.height}}")
    im = Image.open(full)
    scale = im.size[0] / 1400.0
    crop = im.crop((0, int(box['y'] * scale), im.size[0], int((box['y'] + box['h']) * scale)))
    crop.resize((crop.size[0] // 2, crop.size[1] // 2), Image.LANCZOS).save('/downloads/matrix-read.png')
    w, h = Image.open('/downloads/matrix-read.png').size
    print('card px', w, h)
    for i in (1, 2):
        Image.open('/downloads/matrix-read.png').crop((0, (i - 1) * h // 2, w, i * h // 2)).save('/downloads/matrix-read-p%d.png' % i)
    b.close()
