from playwright.sync_api import sync_playwright
from app import ui_html
import app as A
import diagnostics as D

fields = {'product': 'iPhone13,2', 'version': '27.2', 'build': '24B119', 'serial': 'DNPDD2620F00',
          'battery': '82', 'storage_total': '64000000000', 'storage_free': '1060000000', 'name': 'iPhone 12'}
NODES = {'display': {'state': 'reported', 'node': 'AppleCLCD2', 'tried': ['AppleCLCD2'],
                     'values': {'panel': 'G9PL4K2J1D3M'}, 'reason': ''},
         'cameras': {'state': 'reported', 'node': 'AppleH13CamIn',
                     'tried': ['AppleH20CamIn', 'AppleH19CamIn', 'AppleH18CamIn', 'AppleH17CamIn',
                               'AppleH16CamIn', 'AppleH15CamIn', 'AppleH14CamIn', 'AppleH13CamIn'],
                     'values': {'Front': 'F2A7K9L1', 'Back': 'R8T3M5N2', 'BackSuperWide': 'SW7K2L9M'},
                     'reason': ''}}
ABSENT = {'display': NODES['display'],
          'cameras': {'state': 'absent', 'node': '', 'values': {},
                      'tried': ['AppleH20CamIn', 'AppleH19CamIn', 'AppleH18CamIn', 'AppleH17CamIn'],
                      'reason': 'no camera node answered'}}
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


def stage(nodes_answer, gauge_answer):
    s = A.Studio()
    s._device_details = {'fields': fields}
    s._diagnostics = {'state': 'done', 'total': len(D.CHECKS),
                      'checks': D.run_all(fields, PANICS, nodes_answer, gauge_answer)}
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

    rows = shot(stage(NODES, GAUGE), 'en', 'verdict-card')
    for r in rows:
        print('EN |', r)
    print('cyrillic in en render:', p.evaluate(CYR)[:5])
    rows = shot(stage(NODES, GAUGE), 'ru', 'verdict-card-ru')
    print('cyrillic in ru render:', len(p.evaluate(CYR)))
    rows = shot(stage(ABSENT, GAUGE), 'en', 'verdict-card-absent')
    for r in rows:
        print('ABSENT |', r)

    p.evaluate("(s)=>{render(s)}", stage(NODES, GAUGE))
    p.wait_for_timeout(150)
    p.locator('[data-watch-card]').screenshot(path='/downloads/watch-card.png')
    p.locator('.switch-track').click()
    p.wait_for_timeout(250)
    p.locator('[data-watch-card]').screenshot(path='/downloads/watch-card-on.png')
    print('watch path text:', p.evaluate("()=>{const e=document.querySelector('[data-watch-path]');return e?e.textContent:''}"))
    b.close()
