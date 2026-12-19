"""The update download on the updates page, in Arabic: the bar while it runs, and the failure.

The state is the app's own: a real Studio, the real signature check against the live release, a
real transfer that drops at 9 MB. Nothing here is a hand-written state object.
"""
import json
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

import app as A
import core as c
import extensions as x
from app import ui_html

tmp = tempfile.TemporaryDirectory()
c.DATA = Path(tmp.name)
studio = A.Studio()
studio._tools['updates'] = {'latest': 'v1.23.0', 'current': '1.21.0', 'newer': True,
                            'verified': True, 'status': 'update_available', 'prerelease': False,
                            'page': 'https://github.com/w5fy4stvm9-cpu/HD-Recovery/releases/tag/v1.23.0'}
studio._language = 'ar'


class Dropped(ConnectionResetError):
    pass


real_download = x.download_to


def slow_and_dropped(url, path, limit, report=None, resume=True):
    """The real client, slowed so the bar can be photographed, and cut at 9 MB."""
    def told(phase, done=0, total=None, **extra):
        if report:
            report(phase, done, total, **extra)
        time.sleep(0.02)
        if done >= 9 * 1024 * 1024:
            raise Dropped('connection reset by peer')
    return real_download(url, path, limit, report=told, resume=resume)


x.download_to = slow_and_dropped
studio.update_stage()
mid = None
deadline = time.time() + 60
while time.time() < deadline:
    progress = studio.state()['update_progress'] or {}
    if progress.get('state') == 'running' and (progress.get('done') or 0) >= 8 * 1024 * 1024:
        mid = studio.state()
        break
    time.sleep(0.05)
studio._update_thread.join(120)
x.download_to = real_download
failed = studio.state()
print('progress state :', {k: mid['update_progress'].get(k) for k in ('phase', 'state', 'done', 'total', 'resumed_from')})
print('failure state  :', {k: failed['update_progress'].get(k) for k in ('state', 'reason', 'detail')})
print('reason sentence:', A.Studio.UPDATE_REASONS[failed['update_result']['reason']])
print('log tail       :', [line.get('text') for line in failed['lines']][-2:])

with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = browser.new_context(viewport={'width': 1280, 'height': 1000}, device_scale_factor=2, bypass_csp=True)
    page = ctx.new_page()
    page.set_content(ui_html())
    page.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    page.wait_for_timeout(300)
    page.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    page.evaluate("(l)=>{setLanguage(l)}", 'ar')
    page.evaluate("()=>{page('updates')}")
    for name, state, out in (('progress', mid, '/downloads/update-progress-ar.png'),
                             ('failed', failed, '/downloads/update-failed-ar.png')):
        page.evaluate("(s)=>{window.__state=s;render(s)}", state)
        page.wait_for_timeout(250)
        page.evaluate("()=>{const c=document.querySelector('[data-update-state]').closest('.card');c.id='tgt'}")
        page.locator('#tgt').screenshot(path=out)
        print(out)
        print('  text:', page.evaluate("()=>document.getElementById('tgt').innerText.replace(/\\s+/g,' ').slice(0,320)"))
        print('  bar :', page.evaluate("()=>{const b=document.querySelector('[data-update-progress]');return b?{hidden:b.hidden,cls:b.className,width:b.querySelector('span').style.width}:null}"))
        print('  stage:', page.evaluate("()=>{const b=document.querySelector('[data-update-stage]');return {hidden:b.hidden,disabled:b.disabled,label:b.textContent}}"))
        page.evaluate("()=>{document.getElementById('tgt').removeAttribute('id')}")
    browser.close()
