"""The component-pairing card: Russian and Arabic, with the DOM text beside the render."""
import json, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c, unbind
from app import ui_html
import syscfgmap

tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
studio = A.Studio(); state = studio.state(0)
state.update({'ready': True, 'engine_ready': True, 'busy': False})
VALUES = {'SrNm': 'DNPDD2620F00', 'MLB#': 'C02912300J9JG0CAF', 'Mod#': 'MGHN3', 'Regn': 'VC/A',
          'WMac': 'FC:66:CF:18:66:B7', 'BMac': 'FC:66:CF:18:66:B6'}
UNREACH = ['Batt','BCMS','BCMB','FCMS','FCMB','LCM#','MtSN','EMac','CGSp','CLCG','CLHS','NSrN','NvSn','RMd#']
import i18n
def build_rows(lang):
    i18n.set_language(lang)
    rows = unbind.rows(VALUES, 'normal', UNREACH)
    for row in rows:
        row['candidates'] = ['F5D1234567890', 'F5D9999999999'] if row['key'] == 'Batt' else []
    return rows
rows = unbind.rows(VALUES, 'normal', UNREACH)
for row in rows:
    row['candidates'] = ['F5D1234567890', 'F5D9999999999'] if row['key'] == 'Batt' else []
PAIR = {'status': 'ok', 'serial': VALUES['SrNm'], 'model': 'iPhone12,1', 'udid': 'd1a6370e',
        'mode': 'normal', 'rows': rows,
        'bench': {'devices': 3, 'models': 2, 'tested': ['iPhone12,1'], 'keys': {'Batt': 3},
                  'writes': 1, 'matched': 1},
        'tested': True, 'console': {'open': True, 'port': 'COM7'},
        'backup': {'state': 'verified', 'serial': VALUES['SrNm'], 'keys': 9, 'bytes': 214,
                   'at': '2026-12-23T19:05:00+02:00', 'sha256': 'a' * 64}}
payload = json.dumps({'map': syscfgmap.payload(), 'pair': PAIR}, ensure_ascii=False)

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    for lang in ('ru', 'ar'):
        ctx = b.new_context(viewport={'width': 1366, 'height': 1000}, device_scale_factor=2, bypass_csp=True)
        pair = dict(PAIR); pair['rows'] = build_rows(lang)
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
          window.dispatchEvent(new Event('pywebviewready'))}""", json.dumps({'map': syscfgmap.payload(), 'pair': pair}, ensure_ascii=False))
        p.wait_for_timeout(250)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("()=>{document.documentElement.dataset.theme='violet'}")
        p.evaluate("(c)=>setLanguage(c)", lang)
        p.evaluate("(s)=>render(s)", state)
        p.wait_for_timeout(120)
        p.evaluate("()=>page('syscfg')"); p.wait_for_timeout(900)
        p.evaluate("()=>{const b=document.querySelector('[data-ub-card]');if(b)b.scrollIntoView({block:'start'})}")
        p.wait_for_timeout(300)
        p.screenshot(path='/downloads/unbind-%s.png' % lang)
        print('==', lang, json.dumps(p.evaluate("""()=>{const card=document.querySelector('[data-ub-card]');
          const t=card.querySelector('[data-ub-table]');
          return {head:Array.from(t.querySelectorAll('thead th')).map(e=>e.textContent),
            rows:Array.from(t.querySelectorAll('tbody tr')).slice(0,4).map(r=>Array.from(r.querySelectorAll('td')).map(e=>e.textContent)),
            who:(card.querySelector('[data-ub-who]')||{}).textContent,
            state:(card.querySelector('[data-ub-state]')||{}).textContent,
            bench:(card.querySelector('[data-ub-bench]')||{}).textContent,
            keyOpts:Array.from(card.querySelectorAll('[data-ub-key] option')).map(o=>o.textContent+(o.disabled?' [off]':'')),
            valueOpts:Array.from(card.querySelectorAll('[data-ub-value] option')).map(o=>o.textContent),
            heading:card.querySelector('h2').textContent}}"""), ensure_ascii=False))
        ctx.close()
    b.close()
