"""The iBoot environment panel, rendered by the app's own page in a real Chromium.

Nothing here photographs a mock: the payloads come from `ibootenv` through its own read path
(the console's runner stubbed, because there is no iPhone on this machine), and the page is
`ui.html` exactly as the app ships it. One PNG per state, plus the write lock's four stages.
"""
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

import app as A
import core as c
from test_ibootenv_ui import payloads

tmp = tempfile.TemporaryDirectory()
c.DATA = Path(tmp.name)
studio = A.Studio()
base = studio.state()
panels = payloads()

STATES = [('ok-ar', 'ar', 'recovery', 'ok'),
          ('ok-en', 'en', 'recovery', 'ok'),
          ('restricted-ar', 'ar', 'recovery', 'restricted'),
          ('empty-ar', 'ar', 'recovery', 'empty'),
          ('failed-ar', 'ar', 'recovery', 'failed'),
          ('blocked-normal-ar', 'ar', 'booted', 'blocked')]

with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True, args=['--no-sandbox'],
                                 executable_path='/usr/bin/google-chrome')
    ctx = browser.new_context(viewport={'width': 1400, 'height': 1400}, device_scale_factor=2,
                              bypass_csp=True)
    page = ctx.new_page()
    page.set_content(A.ui_html())
    page.evaluate("window.pywebview={api:{state:()=>null,iboot_env:async()=>null,"
                  "iboot_env_export:async()=>null,iboot_env_open:async()=>null}};"
                  "window.dispatchEvent(new Event('pywebviewready'))")
    page.wait_for_timeout(250)
    page.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    page.evaluate("()=>{page('boot')}")

    for name, language, mode, state in STATES:
        page.evaluate("(l)=>{setLanguage(l)}", language)
        payload = dict(base)
        payload['watch'] = {'mode': mode}
        payload['iboot_env'] = panels[state]
        page.evaluate("()=>{window.__envLast=null}")
        page.evaluate("(s)=>{render(s)}", payload)
        page.evaluate("()=>{const c=document.querySelector('[data-env-state]');"
                      "if(c)c.closest('.card').id='env-target'}")
        page.evaluate("()=>{let n=document.getElementById('env-target');while(n){n.style.maxHeight='none';"
                      "n.style.height='auto';n.style.overflow='visible';n=n.parentElement}"
                      "document.documentElement.style.height='auto';document.body.style.height='auto';"
                      "document.body.style.overflow='visible'}")
        page.wait_for_timeout(150)
        page.locator('#env-target').screenshot(path='/downloads/ibootenv-%s.png' % name)
        seen = page.evaluate("()=>Array.from(document.querySelectorAll('[data-env-view]'))"
                             ".filter(el=>!el.hidden).map(el=>el.dataset.envView)")
        text = page.evaluate("()=>document.getElementById('env-target').innerText.replace(/\\s+/g,' ').trim()")
        print('%-18s view=%s len=%d  %s' % (name, seen, len(text), text[:160]))
        assert seen == [state], (name, seen)
        assert 'undefined' not in text and 'null' not in text, name
    browser.close()

print('done')
