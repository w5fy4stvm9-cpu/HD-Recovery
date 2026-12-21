"""All 25 sidebar pages, Arabic, violet, at window size, in sidebar order."""
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c, extensions as x
from app import ui_html
import _page_fixture as fx

tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
studio = A.Studio()
state = studio.state(0)
state['device'] = {'name': 'iPhone', 'product': 'iPhone13,2', 'board': 'd53gAP'}
state['device_details'] = {'state': 'ok', 'message': '', 'udid': 'd1a6370eb3de48d687eaca244846923d88620000',
                           'fields': dict(fx.FIELDS, password_protected='false'),
                           'closed': dict(x.CLOSED_FIELDS), 'model_name': 'iPhone 12'}
state['ready'] = True; state['engine_ready'] = True

PAGES = [('01','dashboard'),('02','device'),('03','devicefull'),('04','nand'),('05','firmware'),
         ('06','logs'),('07','recovery'),('08','ramdisk'),('09','arduino'),('10','purple'),
         ('11','settings'),('12','diagnostics'),('13','panic'),('14','errors'),('15','logcheck'),
         ('16','boot'),('17','console'),('18','toolbox'),('19','apps'),('20','backup'),
         ('21','parts'),('22','center'),('23','history'),('24','updates'),('25','standard')]

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1000}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:new Proxy({},{get:(t,k)=>k==='state'?()=>null:()=>Promise.resolve(null)})};"
           "window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(250)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(t)=>{document.documentElement.dataset.theme=t}", 'violet')
    p.evaluate("(c)=>setLanguage(c)", 'ar')
    p.evaluate("(s)=>render(s)", state)
    p.wait_for_timeout(200)
    for num, view in PAGES:
        p.evaluate("(v)=>page(v)", view)
        p.wait_for_timeout(220)
        out = '/downloads/1.23.16-%s-%s.png' % (num, view)
        p.screenshot(path=out)
        info = p.evaluate("""(v)=>{const s=document.querySelector('[data-view='+v+']');
          const vis=e=>{const st=getComputedStyle(e);const r=e.getBoundingClientRect();
            return st.display!=='none'&&st.visibility!=='hidden'&&r.width>0&&r.height>0};
          const words=Array.from(s.querySelectorAll('h2,p,span,div,button,label,li,td,th,pre'))
            .filter(e=>vis(e)&&e.children.length===0).map(e=>e.textContent.trim()).filter(Boolean)
            .join(' ').split(/\\s+/).filter(Boolean).length;
          const controls=Array.from(s.querySelectorAll('button,input,select,textarea')).filter(vis).length;
          return {w:words,c:controls}}""", view)
        print(out, info)
    ctx.close(); b.close()
