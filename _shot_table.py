"""The device page's details table, with a phone read, in Arabic and Russian at 1366."""
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c, extensions as x
from app import ui_html
import _page_fixture as fx

tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
studio = A.Studio(); state = studio.state(0)
fields = dict(fx.FIELDS)
fields.update({'password_protected': 'false', 'eid': '', 'seid': '', 'carrier_lock': 'Unlocked',
               'sim_status': 'ready', 'storage_total': '128000000000',
               'storage_free': '63400000000', 'battery': '82', 'ecid': '1056133441'})
state.update({'ready': True, 'engine_ready': True, 'busy': False,
              'device': {'name': 'iPhone 12', 'product': 'iPhone13,2', 'board': 'd53gAP'},
              'watch': {'mode': 'booted'},
              'device_details': {'state': 'ok', 'message': '', 'udid': 'd1a6370eb3de48d687eaca244846923d88620000',
                                 'fields': fields, 'closed': dict(x.CLOSED_FIELDS),
                                 'model_name': 'iPhone 12'}})

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    for lang in ('ar', 'ru'):
        ctx = b.new_context(viewport={'width': 1366, 'height': 768}, device_scale_factor=2, bypass_csp=True)
        p = ctx.new_page(); p.set_content(ui_html())
        p.evaluate("window.pywebview={api:new Proxy({},{get:(t,k)=>k==='state'?()=>null:()=>Promise.resolve(null)})};window.dispatchEvent(new Event('pywebviewready'))")
        p.wait_for_timeout(250)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(t)=>{document.documentElement.dataset.theme=t}", 'violet')
        p.evaluate("(c)=>setLanguage(c)", lang)
        p.evaluate("(s)=>render(s)", state)
        p.wait_for_timeout(150)
        p.evaluate("()=>page('device')"); p.wait_for_timeout(200)
        p.evaluate("()=>{const b=document.querySelector('[data-open-details]');if(b)b.click()}"); p.wait_for_timeout(300)
        p.evaluate("()=>{const g=document.querySelector('[data-details-body] .dtable');if(g)g.scrollIntoView({block:'start'})}")
        p.wait_for_timeout(250)
        p.screenshot(path='/downloads/table-%s.png' % lang)
        p.screenshot(path='/downloads/table-%s-full.png' % lang, full_page=True)
        print('==', lang, p.evaluate("""()=>{const rtl=document.documentElement.dir==='rtl';
          const t=document.querySelector('[data-details-body] .dtable');
          const panel=document.querySelector('[data-details-panel]');
          const main=document.querySelector('.main');
          const pr=panel.getBoundingClientRect(), mr=main.getBoundingClientRect();
          const row=t.querySelector('tbody tr');
          const th=row.querySelector('th').getBoundingClientRect();
          const v=row.querySelector('.dtable-v');
          const bd=v.querySelector('bdi').getBoundingClientRect();
          const ec=t.querySelector('tr[data-key=ecid]');
          const textRect=(el)=>{const r=document.createRange();r.selectNodeContents(el);
            const b=r.getBoundingClientRect();return b;};
          const dec=textRect(ec.querySelector('.dtable-v bdi'));
          const hexEl=ec.querySelector('.dtable-extra');
          const hex=hexEl?textRect(hexEl):null;
          const copy=row.querySelector('.dtable-copy');
          const groups=t.querySelectorAll('.dtable-group');
          const mono=t.querySelectorAll('.dtable-v.mono').length;
          const dashes=Array.from(t.querySelectorAll('.dtable-v')).filter(v=>v.textContent.trim()==='—').length;
          const sentences=Array.from(t.querySelectorAll('.dtable-v')).filter(v=>/في هذا الوضع|в этом режиме/.test(v.textContent)).length;
          const startOf=(r)=>Math.round(rtl?r.right:r.left);
          return {groups:groups.length, rows:t.querySelectorAll('tbody tr').length, mono, dashes, sentences,
                  width:Math.round(t.getBoundingClientRect().width),
                  scroll:document.querySelector('[data-details-body]').scrollWidth>document.querySelector('[data-details-body]').clientWidth+1,
                  panelW:Math.round(pr.width), mainW:Math.round(mr.width),
                  panelFills:Math.round(pr.width)>=Math.round(mr.width-46)-2,
                  labelToValue:Math.abs(startOf(bd)-(rtl?th.right:th.left)),
                  ecidLinesAligned:hex?Math.abs(startOf(hex)-startOf(dec)):null,
                  copyAfterValue:copy?Math.abs(startOf(copy.getBoundingClientRect())-startOf(bd))<220:null}}"""))
        ctx.close()
    b.close()
