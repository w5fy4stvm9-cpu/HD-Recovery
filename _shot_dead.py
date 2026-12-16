"""The dead-phone panel, in Arabic, through the app's own render path: a dead A10, a dead A11
in pwned DFU, and a phone that is simply not in a bootloader."""
from unittest.mock import patch
from playwright.sync_api import sync_playwright
import app as A
import core as c
import deadphone
import timeline
from app import ui_html
from test_deadphone import DFU_A10, DFU_A11_PWND


def fields_of(text):
    out = {}
    for line in text.splitlines():
        k, _, v = line.partition(':')
        out[k.strip()] = v.strip()
    return out


CASES = [('dead-a10-ar', DFU_A10), ('dead-a11-ar', DFU_A11_PWND)]
with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1920, 'height': 1600}, device_scale_factor=2, bypass_csp=True)
    for name, dump in CASES:
        p = ctx.new_page()
        s = A.Studio(); s._watch_stop = True; s._timeline = timeline.Timeline()
        s.set_language('ar')
        with patch('extensions.recovery_details', return_value={'state': 'ok', 'message': '', 'fields': fields_of(dump)}):
            s._dead = deadphone.read('/engine')
        st = s.state()
        p.set_content(ui_html())
        p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
        p.wait_for_function("()=>typeof renderDead==='function'")
        p.wait_for_timeout(150)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(l)=>{setLanguage(l)}", 'ar')
        p.evaluate("(s)=>{render(s)}", st)
        p.wait_for_timeout(250)
        # the panel lives on the device page, which is hidden until it is opened
        p.evaluate("()=>{document.querySelectorAll('.page').forEach(x=>x.hidden=true);document.querySelector('[data-view=\"device\"]').hidden=false;document.querySelector('[data-dead-card]').setAttribute('data-shot','1')}")
        p.wait_for_timeout(100)
        print(name, '|', p.evaluate("()=>document.querySelector('[data-dead]').innerText.replace(/\\n/g,' | ')")[:420])
        p.locator('[data-dead]').screenshot(path='/downloads/%s.png' % name)
        if name == 'dead-a10-ar':
            p.screenshot(path='/downloads/dead-a10-page-ar.png', full_page=False)
    # a phone that is not in a bootloader at all
    p = ctx.new_page()
    s = A.Studio(); s._watch_stop = True; s._timeline = timeline.Timeline()
    s.set_language('ar')
    with patch('extensions.recovery_details', return_value={'state': 'failed', 'message': 'irecovery ничего не ответил', 'fields': {}}), \
         patch.object(c, 'attached_state', return_value=('booted', '')):
        s._dead = deadphone.read('/engine')
    st = s.state()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_function("()=>typeof renderDead==='function'")
    p.wait_for_timeout(150)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(l)=>{setLanguage(l)}", 'ar')
    p.evaluate("(s)=>{render(s)}", st)
    p.wait_for_timeout(250)
    p.evaluate("()=>{document.querySelectorAll('.page').forEach(x=>x.hidden=true);document.querySelector('[data-view=\"device\"]').hidden=false;document.querySelector('[data-dead-card]').setAttribute('data-shot','1')}")
    p.wait_for_timeout(100)
    print('dead-booted-ar |', p.evaluate("()=>document.querySelector('[data-dead]').innerText.replace(/\\n/g,' | ')")[:300])
    p.locator('[data-dead]').screenshot(path='/downloads/dead-booted-ar.png')
    b.close()
