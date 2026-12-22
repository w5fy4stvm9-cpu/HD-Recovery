"""The SysCfg component map page, in Arabic and Russian at 1366."""
import json
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c
from app import ui_html
import syscfgmap

tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
studio = A.Studio(); state = studio.state(0)
state.update({'ready': True, 'engine_ready': True, 'busy': False})
payload = json.dumps(syscfgmap.payload(), ensure_ascii=False)

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    for lang in ('ar', 'ru'):
        ctx = b.new_context(viewport={'width': 1366, 'height': 900}, device_scale_factor=2, bypass_csp=True)
        p = ctx.new_page(); p.set_content(ui_html())
        p.evaluate("""(payload)=>{const data=JSON.parse(payload);
          window.pywebview={api:new Proxy({},{get:(t,k)=>{
            if(k==='state')return ()=>null;
            if(k==='syscfg_map')return async()=>data;
            if(k==='syscfg_read')return async()=>({status:'ok',mode:'normal',udid:'d1a6370eb3de48d687eaca244846923d88620000',
              values:{SrNm:'DNPDD2620F00','MLB#':'C02912300J9JG0CAF','Mod#':'MGHN3',Regn:'VC/A',
                      WMac:'FC:66:CF:18:66:B7',BMac:'FC:66:CF:18:66:B6'},
              missing:['Batt','BCMS','BCMB','FCMS','FCMB','LCM#','MtSN','EMac','CGSp','CLCG','CLHS','NSrN','NvSn','RMd#'],
              unreachable:['Batt','BCMS','BCMB','FCMS','FCMB','LCM#','MtSN','EMac','CGSp','CLCG','CLHS','NSrN','NvSn','RMd#']});
            if(k==='syscfg_save')return async()=>({ok:true,path:'C:/Users/tech/Desktop/syscfg-backup.txt'});
            return ()=>Promise.resolve(null)}})};
          window.dispatchEvent(new Event('pywebviewready'))}""", payload)
        p.wait_for_timeout(250)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("()=>{document.documentElement.dataset.theme='violet'}")
        p.evaluate("(c)=>setLanguage(c)", lang)
        p.evaluate("(s)=>render(s)", state)
        p.wait_for_timeout(120)
        p.evaluate("()=>page('syscfg')"); p.wait_for_timeout(500)
        p.evaluate("()=>{const b=document.querySelector('[data-sc-read]');if(b)b.click()}"); p.wait_for_timeout(600)
        p.screenshot(path='/downloads/syscfg-%s.png' % lang)
        p.evaluate("()=>{const c=document.querySelector('[data-sc-accessories]');if(c)c.scrollIntoView({block:'start'})}")
        p.wait_for_timeout(250)
        p.screenshot(path='/downloads/syscfg-acc-%s.png' % lang)
        print('==', lang, p.evaluate("""()=>{const t=document.querySelector('[data-sc-table]');
          const heads=Array.from(t.querySelectorAll('thead th')).map(e=>e.textContent);
          const rows=t.querySelectorAll('tbody tr').length;
          const first=Array.from(t.querySelectorAll('tbody tr')[0].querySelectorAll('td')).map(e=>e.textContent);
          const uncertain=Array.from(t.querySelectorAll('td.sc-uncertain')).map(e=>e.textContent);
          const readCells=Array.from(t.querySelectorAll('td.sc-read-value')).map(e=>e.textContent);
          const at=document.querySelector('[data-sc-acc-table]');
          const accRows=at?at.querySelectorAll('tbody tr').length:0;
          const accRead=at?Array.from(at.querySelectorAll('td.sc-acc-read')).map(e=>e.textContent):[];
          const accDisabled=at?Array.from(at.querySelectorAll('input[type=checkbox]')).every(i=>i.disabled):null;
          return {accRows, accFilled:accRead.filter(x=>x&&x!=='\u2014').length, accDisabled, rows, heads, first, uncertain, filled:readCells.filter(Boolean).length, empty:readCells.filter(x=>!x).length,
                  state:(document.querySelector('[data-sc-state]')||{}).textContent,
                  intro:(document.querySelector('[data-view=syscfg] .notice')||{}).textContent,
                  state:(document.querySelector('[data-sc-state]')||{}).hidden}}"""))
        ctx.close()
    b.close()
