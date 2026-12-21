import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c, extensions as x
from app import ui_html
import _page_fixture as fx
tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
studio = A.Studio(); state = studio.state(0)
state['device'] = {'name':'iPhone','product':'iPhone13,2','board':'d53gAP'}
state['device_details'] = {'state':'ok','message':'','udid':'d1a6370eb3de48d687eaca244846923d88620000',
 'fields':dict(fx.FIELDS,password_protected='false'),'closed':dict(x.CLOSED_FIELDS),'model_name':'iPhone 12'}
state['ready']=True; state['engine_ready']=True
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1400,'height':1000},device_scale_factor=2,bypass_csp=True)
    p=ctx.new_page(); p.set_content(ui_html())
    p.evaluate("window.pywebview={api:new Proxy({},{get:(t,k)=>k==='state'?()=>null:()=>Promise.resolve(null)})};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(250)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(t)=>{document.documentElement.dataset.theme=t}",'violet')
    p.evaluate("(c)=>setLanguage(c)",'ar')
    p.evaluate("(s)=>render(s)",state); p.wait_for_timeout(200)
    p.evaluate("(v)=>page(v)",'purple'); p.wait_for_timeout(250)
    print(p.evaluate("""()=>{
      const row=document.querySelector('[data-purple-bootargs]').closest('.row');
      const out=[];
      for(const lab of row.querySelectorAll('label')){
        const r=lab.getBoundingClientRect(), i=lab.querySelector('input').getBoundingClientRect();
        out.push({text:lab.textContent.trim().slice(0,30), lab:[Math.round(r.left),Math.round(r.right)],
                  inp:[Math.round(i.left),Math.round(i.right)]});
      }
      const rr=row.getBoundingClientRect();
      const cs=getComputedStyle(row);
      return {row:[Math.round(rr.left),Math.round(rr.right)], dir:cs.direction, display:cs.display, flexDir:cs.flexDirection, items:out};
    }"""))
    ctx.close(); b.close()
