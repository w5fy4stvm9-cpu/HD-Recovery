import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c, extensions as x
from app import ui_html
import _page_fixture as fx
tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
studio = A.Studio(); state = studio.state(0)
state['device'] = {'name': 'iPhone', 'product': 'iPhone13,2', 'board': 'd53gAP'}
state['device_details'] = {'state': 'ok', 'message': '', 'udid': 'd1a6370eb3de48d687eaca244846923d88620000',
                           'fields': dict(fx.FIELDS, password_protected='false'),
                           'closed': dict(x.CLOSED_FIELDS), 'model_name': 'iPhone 12'}
state['ready'] = True; state['engine_ready'] = True
ps = dict(state.get('purple') or {})
ps.update({'folder':'C:\\Users\\Hamedo\\iPhone14,2_16.1','files':7,'selected':'d21',
  'boards':[{'board':'d21','selected':True,'connected':False,'complete':True,'fallback':True,
             'diag_from':'d2x','chip_name':'A13','chip':'t8030',
             'status_key':'Diag взят у {source}: {why}. На телефоне не проверено.',
             'status_fields':{'source':'D2X','why':'то же семейство чипа'}},
            {'board':'d22','selected':False,'connected':False,'complete':True,
             'status_key':'Полный набор.','status_fields':{}}]})
state['purple']=ps
with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width':1400,'height':1200}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page(); p.set_content(ui_html())
    p.evaluate("window.pywebview={api:new Proxy({},{get:(t,k)=>k==='state'?()=>null:()=>Promise.resolve(null)})};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(250)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(t)=>{document.documentElement.dataset.theme=t}", 'violet')
    p.evaluate("(c)=>setLanguage(c)", 'ar')
    p.evaluate("(s)=>render(s)", state); p.wait_for_timeout(250)
    p.evaluate("(v)=>page(v)", 'purple'); p.wait_for_timeout(250)
    print(p.evaluate("""()=>{const b=document.querySelector('[data-purple-boards]');
      return Array.from(b.querySelectorAll('.chiprow')).map(r=>r.textContent)}"""))
    print(p.evaluate("""()=>Array.from(document.querySelectorAll('[data-view=purple] .card')).map(c=>{const r=c.getBoundingClientRect();return [Math.round(r.y),Math.round(r.height),(c.querySelector('h2')||{}).textContent||'']})"""))
    el=p.locator('[data-view=purple] .card').nth(2); el.screenshot(path='/downloads/_borrow-boards.png')
    el2=p.locator('[data-view=purple] .card').nth(3); el2.screenshot(path='/downloads/_borrow-boot.png')
    ctx.close(); b.close()
