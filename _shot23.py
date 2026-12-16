from playwright.sync_api import sync_playwright
from app import ui_html
import app as A
import diagnostics as D

fields = {'product': 'iPhone13,2', 'version': '16.7.2', 'build': '20H115', 'serial': 'DNPDD2620F00',
          'battery': '82', 'storage_total': '64000000000', 'storage_free': '1060000000', 'name': 'iPhone 12'}
REPORTED = {'state': 'reported', 'reason': '',
            'values': {'PanelSerialNumber': 'G9PL4K2J1D3M',
                       'FrontFacingCameraModuleSerialNumber': 'F2A7K9L1',
                       'RearFacingCameraModuleSerialNumber': 'R8T3M5N2'}}
REFUSED = {'state': 'refused', 'reason': 'MobileGestaltDeprecated', 'values': {}}
GAUGE = {'state': 'reported', 'source': 'entry:IOPMPowerSource',
         'values': {'cycle_count': 512, 'design_capacity': 2815, 'full_charge_capacity': 2712,
                    'temperature': 3012, 'temperature_unit': 'celsius_hundredths',
                    'voltage': 4010, 'amperage': -120, 'source': 'entry:IOPMPowerSource'}}
PANICS = [{'name': 'panic-full-1.ips'}, {'name': 'panic-full-2.ips'}]

CYR = ("()=>{const out=[];const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;"
       "while(n=w.nextNode()){const t=n.textContent.trim();if(/[А-Яа-яЁё]/.test(t)){const el=n.parentElement;"
       "if(el&&el.offsetParent!==null)out.push(t.slice(0,40))}}return out}")
LATIN = ("()=>{const out=[];document.querySelectorAll('[data-verdict-rows] .nand-row, [data-verdict-rows] .verdict-group')"
         ".forEach(r=>{const t=r.innerText.replace(/\\s+/g,' ').trim();out.push(t.slice(0,120))});return out}")


def stage(parts_answer, gauge_answer):
    s = A.Studio()
    s._device_details = {'fields': fields}
    s._diagnostics = {'state': 'done', 'total': len(D.CHECKS),
                      'checks': D.run_all(fields, PANICS, parts_answer, gauge_answer)}
    return s.state()


with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1900}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null,backup_types:async()=>[],"
               "service_watch_start:async()=>({ok:true,path:'C:\\\\Users\\\\tech\\\\AppData\\\\Local\\\\HD Recovery\\\\DATA\\\\logs\\\\services-20261216-094500.log'}),"
               "service_watch_stop:async()=>({ok:true,path:''})}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(200)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")

    def shot(state, lang, name):
        p.evaluate("(l)=>{setLanguage(l)}", lang)
        p.evaluate("()=>{page('diagnostics')}")
        p.evaluate("(s)=>{render(s)}", state)
        p.evaluate("()=>{document.querySelectorAll('[data-console]').forEach(e=>e.replaceChildren())}")
        p.wait_for_timeout(200)
        p.locator('[data-verdict-card]').screenshot(path='/downloads/%s.png' % name)
        return p.evaluate(LATIN)

    rows = shot(stage(REPORTED, GAUGE), 'en', 'verdict-card')
    for r in rows:
        print('EN |', r)
    print('cyrillic in en render:', p.evaluate(CYR)[:5])
    rows = shot(stage(REFUSED, {'state': 'empty', 'reason': 'entry:IOPMPowerSource: exit 0; domain:GasGauge: exit 0', 'values': {}}),
                'ru', 'verdict-card-refused')
    for r in rows:
        print('RU |', r)
    print('cyrillic in ru render:', len(p.evaluate(CYR)))

    p.evaluate("(s)=>{render(s)}", stage(REPORTED, GAUGE))
    p.wait_for_timeout(150)
    p.locator('[data-watch-card]').screenshot(path='/downloads/watch-card.png')
    p.locator('.switch-track').click()
    p.wait_for_timeout(250)
    p.locator('[data-watch-card]').screenshot(path='/downloads/watch-card-on.png')
    print('watch path text:', p.evaluate("()=>{const e=document.querySelector('[data-watch-path]');return e?e.textContent:''}"))
    b.close()
