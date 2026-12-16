"""The mode timeline, driven through the app's own state and render path.

Every fixture feeds the timeline the way the watcher does (observe, one call per probe, with the
probe's own timestamps), then asks state() for the payload the page renders. The rows are
simulated: no phone was attached, and the ages are minutes on a bench clock, not a live bus.
"""
import time
import types
from playwright.sync_api import sync_playwright
import app as A
import timeline
from app import ui_html


def stage(probes, now):
    """probes: [(seconds_before_now, mode, tag)] in the order the watcher would have seen them."""
    s = A.Studio()
    s._watch_stop = True                 # the real watcher would add its own rows mid-fixture
    s._timeline = timeline.Timeline()
    for ago, mode, tag in probes:
        s._timeline.observe(mode, tag, at=now - ago)
    s._watch = {'mode': probes[-1][1], 'pwnd': probes[-1][2]} if probes else None
    s._device = types.SimpleNamespace(name='iPhone 8', product='iPhone10,3', board='d22ap')
    s._device_details = {'state': 'ok', 'fields': {'product': 'iPhone10,3', 'version': '16.7.2'}}
    return s.state()


NOW = time.time()
CASES = [
    # A phone sitting in DFU that a dongle has already pwned, answering every poll.
    ('timeline-live', stage([(120, 'booted', ''), (95, 'recovery', ''), (30, 'dfu', ''),
                             (28, 'dfu', 'checkm8'), (2.5, 'dfu', 'checkm8')], NOW), NOW),
    # The probe stopped a minute ago: the last mode must not read as the mode the phone is in.
    ('timeline-stale', stage([(300, 'recovery', ''), (180, 'dfu', ''),
                              (120, 'dfu', ''), (60, 'dfu', '')], NOW), NOW),
    # Nothing has answered yet.
    ('timeline-empty', stage([], NOW), NOW),
]

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1920, 'height': 1600}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    for name, st, now in CASES:
        p.set_content(ui_html())
        p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
        p.wait_for_function("()=>typeof setLanguage==='function'&&typeof render==='function'&&typeof renderTimeline==='function'")
        p.wait_for_timeout(150)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(l)=>{setLanguage(l)}", 'ar')
        p.evaluate("(s)=>{render(s)}", st)
        p.wait_for_timeout(250)
        p.evaluate("()=>{const r=document.querySelector('[data-timeline]');r.closest('.card').setAttribute('data-shot','1')}")
        p.wait_for_timeout(100)
        print(name, 'box', p.evaluate("()=>{const r=document.querySelector('[data-shot=\"1\"]').getBoundingClientRect();return [Math.round(r.width),Math.round(r.height)]}"))
        print('   text', p.evaluate("()=>document.querySelector('[data-timeline]').innerText.replace(/\\n/g,' | ')")[:300])
        p.locator('[data-shot="1"]').screenshot(path='/downloads/%s.png' % name)
        if name == 'timeline-live':
            p.screenshot(path='/downloads/timeline-page.png', full_page=False)
    b.close()
