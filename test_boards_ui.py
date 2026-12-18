"""The chip list on the board page, driven through the real page in Chromium.

What it checks: the five chips he named are on the page, A5 is the one this sketch can pwn, the
other four say why in the language on screen, and a run started for one of them on the Arduino
never reaches the bridge as a sketch run. The page is the real ui.html with a stub bridge, so the
assertions are about the JS that ships, not about a copy of it.
"""
import json
import tempfile
from pathlib import Path

if __name__ != '__main__':
    # A browser test that runs on import; CI runs it as `python test_boards_ui.py`.
    import unittest
    raise unittest.SkipTest('run directly: python test_boards_ui.py')

from playwright.sync_api import sync_playwright

import app as A
import arduino_a5
import core as c
import picoboard

tmp = tempfile.TemporaryDirectory()
c.DATA = Path(tmp.name)
studio = A.Studio()
CATALOG = json.loads((c.BASE / 'translations.json').read_text(encoding='utf-8'))

PORTS_ANSWER = {'ports': [{'name': 'COM7', 'label': 'USB Serial Device', 'bridge': False, 'vendor': ''}],
                'models': arduino_a5.models(), 'boards': picoboard.boards(),
                'chips': arduino_a5.chips(), 'chip': arduino_a5.DEFAULT_CHIP, 'baud': arduino_a5.BAUD}
IDLE = {'state': 'idle', 'steps': [], 'log': [], 'verdict': ''}

STUB = """(a)=>{
  window.__calls=[];
  window.pywebview={api:{
    state:()=>null,
    arduino_ports:async()=>a.ports,
    arduino_state:async()=>a.state,
    arduino_start:async(...args)=>{window.__calls.push(args);return {ok:false,error:'stub'}},
    arduino_cancel:async()=>({ok:true}),
    set_language:async()=>({ok:true})}};
}"""

failures = []
checks = []


def check(name, ok, detail=''):
    checks.append(name)
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else ' :: ' + str(detail)))
    if not ok:
        failures.append(name)


with sync_playwright() as pw:
    launch = {'headless': True, 'args': ['--no-sandbox']}
    if Path('/usr/bin/google-chrome').exists():
        launch['executable_path'] = '/usr/bin/google-chrome'   # Linux bench; CI uses the bundled build
    b = pw.chromium.launch(**launch)
    ctx = b.new_context(viewport={'width': 1400, 'height': 1000}, device_scale_factor=1, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(A.ui_html())
    p.evaluate(STUB, {'ports': PORTS_ANSWER, 'state': IDLE})
    p.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(300)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("()=>{page('arduino')}")
    p.evaluate("(l)=>{setLanguage(l)}", 'ar')
    p.evaluate("async()=>{await loadArduinoPorts()}")
    p.wait_for_timeout(200)

    rows = p.evaluate("()=>[...document.querySelectorAll('[data-arduino-chips] .chiprow')].map(r=>r.dataset.chip)")
    check('five chips in his order', rows == ['a5', 'a12', 'a12x', 'a12z', 'a13'], rows)

    labels = p.evaluate("()=>[...document.querySelectorAll('[data-arduino-chips] .chiprow b')].map(b=>b.textContent)")
    check('each row names its chip and cpid',
          labels == ['A5 · 0x8940 / 0x8942 / 0x8945', 'A12 · 0x8020', 'A12X · 0x8027',
                     'A12Z · 0x8027', 'A13 · 0x8030'], labels)

    default = p.evaluate("()=>document.querySelector('[data-arduino-chips] input:checked')?.value")
    check('A5 is the default', default == 'a5', default)

    a5_note = p.evaluate("()=>document.querySelector('[data-arduino-chips] .chiprow[data-chip=a5] span').textContent")
    check('the A5 line is the catalogue sentence in Arabic',
          a5_note == CATALOG['strings'][arduino_a5.BY_CHIP['a5']['note']]['ar'], a5_note)

    check('A5 keeps the model list usable',
          p.evaluate("()=>!document.querySelector('[data-arduino-model]').disabled"))
    check('A5 keeps Start usable', p.evaluate("()=>!document.querySelector('[data-arduino-start]').disabled"))

    for key in ('a12', 'a12x', 'a12z', 'a13'):
        p.click('[data-arduino-chips] .chiprow[data-chip="%s"]' % key)
        p.wait_for_timeout(60)
        note = p.evaluate("()=>document.querySelector('[data-arduino-chips] .chiprow[data-chip=%s] span').textContent" % key)
        check('%s line is its own sentence in Arabic' % key,
              note == CATALOG['strings'][arduino_a5.BY_CHIP[key]['note']]['ar'], note)
        check('%s disables the model list' % key,
              p.evaluate("()=>document.querySelector('[data-arduino-model]').disabled"))
        check('%s disables Start on the Arduino board' % key,
              p.evaluate("()=>document.querySelector('[data-arduino-start]').disabled"))

    # A Pico is a different rig: the chip line still says what the chip needs, and the run is the
    # Pico's, so Start is available again with A13 selected.
    p.evaluate("()=>{const s=document.querySelector('[data-arduino-board]');s.value='pico2';s.onchange()}")
    p.wait_for_timeout(60)
    check('a Pico board with A13 keeps Start usable',
          p.evaluate("()=>!document.querySelector('[data-arduino-start]').disabled"))
    check('a Pico board keeps the model list disabled',
          p.evaluate("()=>document.querySelector('[data-arduino-model]').disabled"))

    p.click('[data-arduino-start]')
    p.wait_for_timeout(150)
    calls = p.evaluate("()=>window.__calls")
    check('the start call carries the chosen chip',
          bool(calls) and len(calls[0]) == 4 and calls[0][3] == 'a13', calls)

    # A language switch re-reads the chip sentences, because each row carries its catalogue key.
    p.evaluate("(l)=>{setLanguage(l)}", 'en')
    p.wait_for_timeout(150)
    en = p.evaluate("()=>document.querySelector('[data-arduino-chips] .chiprow[data-chip=a13] span').textContent")
    check('the A13 line follows the language', en == CATALOG['strings'][arduino_a5.BY_CHIP['a13']['note']]['en'], en)

    # What the page refuses to do is also refused by the bridge, so the button is not the only guard.
    refused = studio.arduino_start('COM7', 'ipad3', 'arduino', 'a12')
    check('the bridge refuses a sketch run for A12', not refused['ok'] and 'A12' in refused.get('error', ''), refused)

    b.close()

print('\n%d checks, %d failed' % (len(checks), len(failures)))
if failures:
    raise SystemExit('failed: ' + ', '.join(failures))
