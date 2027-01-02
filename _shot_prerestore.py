"""The pre-restore panel, rendered by the app's own page in a real Chromium.

Nothing here photographs a mock: the payloads come from `prerestore` through its own read path
(a real BuildManifest.plist inside a real zip, the signing question answered by a stub because
no iPhone is attached to this machine), and the page is `ui.html` exactly as the app ships it.
One PNG per state, in Arabic - the language Hamedo reads the panel in.
"""
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

import app as A
import core as c
import i18n
import prerestore
import tss
from test_prerestore import Answer, ask, ipsw, manifest

tmp = tempfile.TemporaryDirectory()
c.DATA = Path(tmp.name)
studio = A.Studio()
# The window is Arabic, so the program's own sentences are read in Arabic too: a sentence
# built in Python and handed to the page is translated where it is built, and a render with
# the two sides in different languages would photograph a state the app never shows.
studio.set_language('ar')
i18n.set_language('ar')
base = studio.state()


class DeadNetwork:
    """An opener that cannot open: the request never leaves, which is the state to photograph."""

    def open(self, request, timeout=None):
        raise OSError('timed out')


def unreachable(manifest_, device, timeout=None, apnonce=None, sepnonce=None):
    """The real `tss.check`, with a network that is not there: its own sentence comes back."""
    return tss.check(manifest_, device, timeout=timeout, opener=DeadNetwork(),
                     apnonce=apnonce, sepnonce=sepnonce)


def panel(**kwargs):
    return prerestore.panel(prerestore.read(ipsw(kwargs.pop('build', None)),
                                            kwargs.pop('fields', None) or __import__('test_prerestore').FIELDS,
                                            ask=kwargs.pop('ask', ask()), **kwargs))


STATES = [('prerestore-mismatch-ar', panel(build=manifest(board_id=0x0E))),
          ('prerestore-match-ar', panel()),
          ('prerestore-tss-notrun-ar', panel(ask=unreachable)),
          ('prerestore-no-phone-ar', panel(fields={}, mode='booted')),
          ('prerestore-unsigned-ar', panel(ask=ask(Answer(False, 94, "This device isn't eligible for the requested build."))))]

with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True, args=['--no-sandbox'],
                                 executable_path='/usr/bin/google-chrome')
    ctx = browser.new_context(viewport={'width': 1400, 'height': 1600}, device_scale_factor=2,
                              bypass_csp=True)
    page = ctx.new_page()
    page.set_content(A.ui_html())
    page.evaluate("window.pywebview={api:{state:()=>null,pre_restore_check:async()=>null}};"
                  "window.dispatchEvent(new Event('pywebviewready'))")
    page.wait_for_timeout(250)
    page.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    page.evaluate("()=>{page('firmware')}")
    page.evaluate("(l)=>{setLanguage(l)}", 'ar')

    for name, payload in STATES:
        data = dict(base)
        data['pre_restore'] = payload
        page.evaluate("()=>{window.__preLast=null}")
        page.evaluate("(s)=>{render(s)}", data)
        page.evaluate("()=>{const c=document.querySelector('[data-pre-state]');"
                      "if(c)c.closest('.card').id='pre-target'}")
        # One width for every state, so two PNGs can be read against each other and a long
        # identity line wraps here exactly as it does in the window.
        page.evaluate("()=>{const c=document.getElementById('pre-target');"
                      "c.style.width='1100px';c.style.maxWidth='1100px';c.style.minWidth='0'}")
        page.locator('#pre-target').scroll_into_view_if_needed()
        page.wait_for_timeout(150)
        page.locator('#pre-target').screenshot(path='/downloads/%s.png' % name)
        seen = page.evaluate("()=>Array.from(document.querySelectorAll('[data-pre-view]'))"
                             ".filter(el=>!el.hidden).map(el=>el.dataset.preView)")
        text = page.evaluate("()=>document.getElementById('pre-target').innerText.replace(/\\s+/g,' ').trim()")
        print('%-28s view=%s len=%d  %s' % (name, seen, len(text), text[:200]))
        assert len(seen) == 1, (name, seen)
        assert 'undefined' not in text and 'null' not in text, name
    browser.close()

print('done')
