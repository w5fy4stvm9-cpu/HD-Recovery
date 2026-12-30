"""Render the two new panels from fixtures: the charging card and the DFU stability panel.

Nothing here touches a device: the state is built from what a read returns, in both languages,
and each panel is screenshotted on its own so the pixels can be looked at.
"""
import tempfile
from pathlib import Path

import core as c
import app as A
import dfutimer
from app import ui_html
from playwright.sync_api import sync_playwright

FIELDS = {'product': 'iPhone13,2', 'version': '27.2', 'build': '24B119',
          'serial': 'DNPDD2620F00', 'battery': '87',
          'storage_total': '64000000000', 'storage_free': '21000000000', 'name': 'iPhone 12'}

POWER = {'state': 'reported', 'mode': 'booted', 'at': '2026-12-30T09:41:12',
         'fields': {'current_ma': {'value': -412, 'unit': 'mA', 'key': 'InstantAmperage',
                                   'source': 'entry:AppleSmartBattery'},
                    'voltage_mv': {'value': 4013, 'unit': 'mV', 'key': 'Voltage',
                                   'source': 'entry:AppleSmartBattery'},
                    'temperature_c': {'value': 30.12, 'unit': 'C', 'key': 'Temperature',
                                      'source': 'entry:IOPMPowerSource'},
                    'cycle_count': {'value': 214, 'unit': '', 'key': 'CycleCount',
                                    'source': 'entry:AppleSmartBattery'}},
         'missing_fields': [], 'charging': False, 'external': True, 'fully_charged': False,
         'direction': 'discharging', 'charge_percent': 87,
         'cycle_count': 214, 'design_capacity': 3110, 'full_charge_capacity': 2960,
         'capacity_ratio': 95, 'temperature': 3012, 'temperature_celsius': 30.12,
         'voltage': 4013, 'amperage': -412, 'source': 'entry:AppleSmartBattery',
         'layout': 'flat', 'missing': []}

# A phone that answered with its cycle count and nothing else, and one that said nothing at all.
POWER_THIN = {'state': 'reported', 'mode': 'booted', 'at': '2026-12-30T09:41:12',
              'fields': {'cycle_count': {'value': 709, 'unit': '', 'key': 'CycleCount',
                                         'source': 'entry:AppleSmartBattery'}},
              'missing_fields': [{'name': 'current_ma', 'key': 'InstantAmperage', 'reason': 'not_in_entry'},
                                 {'name': 'voltage_mv', 'key': 'Voltage', 'reason': 'not_in_entry'},
                                 {'name': 'temperature_c', 'key': 'Temperature', 'reason': 'unit_unstated'}],
              'charging': None, 'external': None, 'fully_charged': None, 'direction': '',
              'charge_percent': 60, 'cycle_count': 709, 'missing': ['design_capacity',
              'full_charge_capacity', 'temperature', 'voltage', 'amperage']}

POWER_SILENT = {'state': 'empty', 'mode': 'booted', 'at': '2026-12-30T09:41:12', 'fields': {},
                'missing_fields': [{'name': 'current_ma', 'key': 'InstantAmperage', 'reason': 'no_answer'},
                                   {'name': 'voltage_mv', 'key': 'Voltage', 'reason': 'no_answer'},
                                   {'name': 'temperature_c', 'key': 'Temperature', 'reason': 'no_answer'},
                                   {'name': 'cycle_count', 'key': 'CycleCount', 'reason': 'no_answer'}],
                'reason': 'idevicediagnostics did not start', 'charge_percent': 87, 'missing': []}


def dfu_state(samples):
    state = dfutimer.new()
    for when, mode in samples:
        state = dfutimer.note(state, when, mode)
    return state


RESETTING = dfu_state([(float(t), 'dfu') for t in range(0, 9)] +
                      [(9.0, 'absent'), (10.0, 'dfu'), (11.0, 'dfu'), (12.0, 'absent'),
                       (13.0, 'dfu'), (14.0, 'dfu'), (15.0, 'dfu'), (16.0, 'dfu'), (17.0, 'dfu')])
STABLE = dfu_state([(float(t), 'dfu') for t in range(0, 133)])


c.DATA = Path(tempfile.mkdtemp())
# One Studio for the whole run: a fresh one per fixture would put a fresh start-up line in the
# log panel for each of them, and the render would show a log a technician never sees.
STUDIO = A.Studio()


def stage(mode='booted', power=None, dfu=None, now=None):
    studio = STUDIO
    studio._device_details = ({'state': 'ok', 'fields': dict(FIELDS), 'mode': 'booted',
                               'at': '2026-12-30T09:41:10', 'model_name': 'iPhone 12',
                               'chip': {'name': 'A14'}} if mode == 'booted' else None)
    studio._dfu = dfu if dfu is not None else dfutimer.new()
    state = studio.state()
    state['watch'] = {'mode': mode}
    state['power'] = power
    if dfu is not None:
        state['dfu'] = dfutimer.view(dfu, now=now)
    return state


CYR = ("()=>{const out=[];const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;"
       "while(n=w.nextNode()){const t=n.textContent.trim();if(/[А-Яа-яЁё]/.test(t)){const el=n.parentElement;"
       "if(el&&el.offsetParent!==null)out.push(t.slice(0,60))}}return out}")

COPY = """()=>{const old=document.getElementById('shotwrap');if(old)old.remove();
  const src=document.querySelector(%s);src.hidden=false;
  const wrap=document.createElement('div');wrap.id='shotwrap';
  wrap.style.cssText='position:absolute;left:0;top:0;width:%dpx;padding:16px;z-index:99999;background:#100c24';
  wrap.append(src.cloneNode(true));document.body.append(wrap);window.scrollTo(0,0);}"""

with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True, args=['--no-sandbox'],
                                 executable_path='/usr/bin/google-chrome')
    ctx = browser.new_context(viewport={'width': 1400, 'height': 1600}, device_scale_factor=2,
                              bypass_csp=True)
    page = ctx.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('console', lambda m: errors.append('console:' + m.text) if m.type == 'error' else None)
    # The real bridge, not a stub. A stub carrying three methods makes every other call the page
    # makes land in its log panel as a TypeError, and a render that shows a fault in the harness
    # is worse than no render: the next person reads it as a fault in the program.
    studio = STUDIO
    methods = [name for name in dir(studio)
               if not name.startswith('_') and callable(getattr(studio, name))]

    def dispatch(name, args):
        fn = getattr(studio, name, None)
        if not callable(fn):
            return {'__bridge_error__': 'no method ' + str(name)}
        try:
            return fn(*list(args or []))
        except Exception as error:  # noqa: BLE001 - the page shows the refusal itself
            return {'__bridge_error__': '%s: %s' % (name, str(error)[:200])}

    page.expose_function('pycall', dispatch)
    page.set_content(ui_html())
    page.evaluate("(names)=>{const api={};for(const n of names){api[n]=(...a)=>window.pycall(n,a)};"
                  "window.pywebview={api};window.dispatchEvent(new Event('pywebviewready'))}", methods)
    # Let the page finish its own start-up against the real bridge, then stop its polling: from
    # here on the only state on screen is the fixture handed to render().
    page.wait_for_timeout(1500)
    page.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")

    def shoot(state, lang, view, selector, width, name):
        page.evaluate("(l)=>{setLanguage(l)}", lang)
        page.evaluate("(v)=>{page(v)}", view)
        page.evaluate("()=>{document.querySelectorAll('[data-sig]').forEach(e=>e.removeAttribute('data-sig'))}")
        page.evaluate("(s)=>{render(s)}", state)
        page.wait_for_timeout(250)
        page.evaluate(COPY % (selector, width))
        page.wait_for_timeout(150)
        page.locator('#shotwrap').screenshot(path='/downloads/%s.png' % name)
        return page.evaluate("()=>Array.from(document.querySelectorAll('#shotwrap .power-line,"
                             " #shotwrap .fact, #shotwrap p, #shotwrap h2, #shotwrap button'))"
                             ".map(e=>e.innerText.replace(/\\s+/g,' ').trim())")

    for lang in ('ar', 'en'):
        for line in shoot(stage('booted', POWER), lang, 'device', "'[data-power-cards]'", 330,
                          'power-%s' % lang):
            print(lang, 'power |', line)
    for line in shoot(stage('booted', POWER_THIN), 'ar', 'device', "'[data-power-cards]'", 330,
                      'power-thin-ar'):
        print('ar thin |', line)
    for line in shoot(stage('booted', POWER_SILENT), 'ar', 'device', "'[data-power-cards]'", 330,
                      'power-silent-ar'):
        print('ar silent |', line)
    for lang in ('ar', 'en'):
        for line in shoot(stage('dfu', None, RESETTING, now=18.0), lang, 'dashboard',
                          "'[data-dfu-timer]'", 760, 'dfu-%s' % lang):
            print(lang, 'dfu |', line)
    for line in shoot(stage('dfu', None, STABLE, now=133.0), 'ar', 'dashboard', "'[data-dfu-timer]'",
                      760, 'dfu-stable-ar'):
        print('ar stable |', line)
    # The real layout: the whole page at window size, both languages, both modes. Each one gets a
    # page of its own: switching language in a live page makes the log panel print its lines
    # again, and a screenshot that shows the same line twelve times is not what a technician sees.
    def fresh_page():
        fresh = ctx.new_page()
        fresh.on('pageerror', lambda e: errors.append(str(e)[:200]))
        fresh.expose_function('pycall', dispatch)
        fresh.set_content(ui_html())
        fresh.evaluate("(names)=>{const api={};for(const n of names){api[n]=(...a)=>window.pycall(n,a)};"
                       "window.pywebview={api};window.dispatchEvent(new Event('pywebviewready'))}", methods)
        # The polling is stopped before it paints anything: the page's first paint here is the
        # fixture below, in the language it will be photographed in. A language switch after a
        # paint re-appends the log's own lines, and a log that repeats itself is not the app.
        fresh.wait_for_timeout(250)
        fresh.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        return fresh

    for lang in ('ar', 'en'):
        for name, view, value in (('page-device', 'device', stage('booted', POWER)),
                                  ('page-dfu', 'dashboard', stage('dfu', None, RESETTING, now=18.0))):
            fresh = fresh_page()
            fresh.evaluate("(l)=>{setLanguage(l)}", lang)
            fresh.evaluate("(v)=>{page(v)}", view)
            fresh.evaluate("()=>{document.querySelectorAll('[data-sig]').forEach(e=>e.removeAttribute('data-sig'))}")
            # The page has already painted once from the bridge, which is where the app's own
            # start line comes from; the fixture repaints the panels and carries no log lines,
            # so the log is the one line a technician sees rather than two of the same line.
            fresh.evaluate("(s)=>{render(s)}", dict(value, lines=[]))
            fresh.wait_for_timeout(400)
            log = fresh.evaluate("()=>{const e=[...document.querySelectorAll('[data-console]')].find(x=>x.offsetParent!==null);"
                                 "return e?e.innerText:''}")
            print(name, lang, 'dfu panel hidden:', fresh.evaluate("()=>document.querySelector('[data-dfu-timer]').hidden"),
                  '| log:', ' // '.join(x for x in log.splitlines() if x.strip()))
            fresh.screenshot(path='/downloads/%s-%s.png' % (name, lang))
            fresh.close()
    print('cyrillic in ar:', page.evaluate(CYR)[:6])
    # A render is only clean if the page's own log panel is: a bridge method the stub does not
    # carry lands there as a TypeError and reads as a fault in the program.
    log = page.evaluate("()=>{const e=[...document.querySelectorAll('[data-console]')].find(x=>x.offsetParent!==null);"
                        "return e?e.innerText:''}")
    print('log panel:', ' | '.join(line for line in log.splitlines() if line.strip()))
    print('page errors:', errors[:6])
    browser.close()
