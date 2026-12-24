"""The component-pairing card: the console read, its status line and the reply beside it.

Three renders: Russian and Arabic with a complete console answer, and Russian with a console that
said nothing. The DOM text is printed beside each render, because a screenshot alone cannot show
whether the sentence on screen is the sentence in the catalogue.
"""
import json, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c, unbind, i18n
from app import ui_html
import syscfgmap

tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
studio = A.Studio(); state = studio.state(0)
state.update({'ready': True, 'engine_ready': True, 'busy': False})

PRINT = """syscfg print
SrNm = DNPDD2620F00
MLB# = C02912300J9JG0CAF
Mod# = MGHN3
Regn = VC/A
WMac = FC:66:CF:18:66:B7
BMac = FC:66:CF:18:66:B6
Batt = F5D1234567890
LCM# = DTP1234567890
BCMS = 7C1A2B3C4D
FCMS = F2L123456789
MtSN = 1234567890
NSrN = 9876543210
> """


def pair(values, mode, read, unreach=()):
    rows = unbind.rows(values, mode, list(unreach))
    for row in rows:
        row['candidates'] = ['F5D1234567890', 'F5D9999999999'] if row['key'] == 'Batt' else []
    return {'status': 'ok', 'serial': values.get('SrNm', ''), 'model': 'iPhone12,1',
            'udid': 'd1a6370e', 'mode': mode, 'rows': rows,
            'bench': {'devices': 3, 'models': 2, 'tested': ['iPhone12,1'], 'keys': {'Batt': 3},
                      'writes': 1, 'matched': 1},
            'read': read, 'tested': True,
            'console': {'open': True, 'port': 'COM7'},
            'backup': {'state': 'verified', 'serial': values.get('SrNm', ''), 'keys': 9,
                       'bytes': 214, 'at': '2026-12-23T19:05:00+02:00', 'sha256': 'a' * 64}}


FULL = unbind.read_result(PRINT)
FULL['raw'] = PRINT
OK_PAIR = pair(FULL['values'], 'console', {k: v for k, v in FULL.items() if k != 'values'})

SILENT = unbind.read_result('')
SILENT['raw'] = ''
TIMEOUT_PAIR = pair({}, 'console', {k: v for k, v in SILENT.items() if k != 'values'})

SCENES = (('ru', OK_PAIR, 'unbind-ru'), ('ar', OK_PAIR, 'unbind-ar'),
          ('ru', TIMEOUT_PAIR, 'unbind-timeout-ru'))

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'],
                           executable_path='/usr/bin/google-chrome')
    for lang, payload_pair, name in SCENES:
        ctx = b.new_context(viewport={'width': 1366, 'height': 1000},
                            device_scale_factor=2, bypass_csp=True)
        p = ctx.new_page(); p.set_content(ui_html())
        p.evaluate("""(payload)=>{const d=JSON.parse(payload);
          window.pywebview={api:new Proxy({},{get:(t,k)=>{
            if(k==='state')return ()=>null;
            if(k==='syscfg_map')return async()=>d.map;
            if(k==='syscfg_pairing')return async()=>d.pair;
            if(k==='syscfg_ports')return async()=>({rows:[{port:'COM7',label:'COM7 · FTDI'}],default:'COM7'});
            if(k==='syscfg_console')return async(port)=>({status:'ok',open:!!port,port:port||''});
            if(k==='syscfg_backup')return async()=>({state:'verified',keys:9,bytes:214,at:'2026-12-23T19:05:00+02:00'});
            if(k==='syscfg_write')return async()=>({state:'written',key:'Batt',value:'F5D1234567890',readback:'F5D1234567890'});
            return ()=>Promise.resolve(null)}})};
          window.dispatchEvent(new Event('pywebviewready'))}""",
                   json.dumps({'map': syscfgmap.payload(), 'pair': payload_pair}, ensure_ascii=False))
        p.wait_for_timeout(250)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("()=>{document.documentElement.dataset.theme='violet'}")
        p.evaluate("(c)=>setLanguage(c)", lang)
        p.evaluate("(s)=>render(s)", state)
        p.wait_for_timeout(120)
        p.evaluate("()=>page('syscfg')"); p.wait_for_timeout(900)
        p.evaluate("()=>{const b=document.querySelector('[data-ub-card]');if(b)b.scrollIntoView({block:'start'})}")
        p.wait_for_timeout(300)
        p.screenshot(path='/downloads/%s.png' % name)
        print('==', name, json.dumps(p.evaluate("""()=>{const card=document.querySelector('[data-ub-card]');
          const t=card.querySelector('[data-ub-table]');
          const raw=card.querySelector('[data-ub-raw]');
          return {heading:card.querySelector('h2').textContent,
            who:(card.querySelector('[data-ub-who]')||{}).textContent,
            readLine:(card.querySelector('[data-ub-read]')||{}).textContent,
            rawShown:raw?!raw.hidden:null,
            rawText:raw?raw.textContent.slice(0,120):'',
            rows:Array.from(t.querySelectorAll('tbody tr')).slice(0,3).map(r=>Array.from(r.querySelectorAll('td')).map(e=>e.textContent)),
            states:Array.from(t.querySelectorAll('tbody tr')).slice(0,3).map(r=>r.querySelectorAll('td')[4].textContent)}}"""),
                                ensure_ascii=False))
        ctx.close()
    b.close()
