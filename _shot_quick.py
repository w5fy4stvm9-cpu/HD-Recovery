"""Render the two new panels from fixtures: the charging card and the DFU stability panel.

Nothing here touches a device: the state is built from what a read returns, in both languages,
and each panel is screenshotted on its own so the pixels can be looked at.
"""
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


def stage(mode='booted', power=None, dfu=None, now=None):
    studio = A.Studio()
    if mode == 'booted':
        studio._device_details = {'state': 'ok', 'fields': dict(FIELDS), 'mode': 'booted',
                                  'at': '2026-12-30T09:41:10', 'model_name': 'iPhone 12',
                                  'chip': {'name': 'A14'}}
    if dfu is not None:
        studio._dfu = dfu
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
    page.set_content(ui_html())
    page.evaluate("window.pywebview={api:{state:()=>null,power_watch:async()=>null,power_read:async()=>null}};"
                  "window.dispatchEvent(new Event('pywebviewready'))")
    page.wait_for_timeout(200)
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
    # The real layout: the whole dashboard at window size, both languages, both modes.
    for lang in ('ar', 'en'):
        for name, view, state in (('page-device', 'device', stage('booted', POWER)),
                                  ('page-dfu', 'dashboard', stage('dfu', None, RESETTING, now=18.0))):
            page.evaluate("(l)=>{setLanguage(l)}", lang)
            page.evaluate("(v)=>{page(v)}", view)
            page.evaluate("()=>{document.querySelectorAll('[data-sig]').forEach(e=>e.removeAttribute('data-sig'))}")
            page.evaluate("(s)=>{render(s)}", state)
            page.evaluate("()=>{const w=document.getElementById('shotwrap');if(w)w.remove()}")
            page.wait_for_timeout(300)
            print(name, lang, 'dfu panel hidden:', page.evaluate("()=>document.querySelector('[data-dfu-timer]').hidden"))
            page.screenshot(path='/downloads/%s-%s.png' % (name, lang))
    print('cyrillic in ar:', page.evaluate(CYR)[:6])
    print('page errors:', errors[:6])
    browser.close()
