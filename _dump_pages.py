import tempfile, json, sys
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
views=sys.argv[1:]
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
    for v in views:
        p.evaluate("(x)=>page(x)",v); p.wait_for_timeout(200)
        print('#####',v)
        print(p.evaluate("""(v)=>{const s=document.querySelector('[data-view='+v+']');
          const out=[];const walk=(e)=>{for(const n of e.childNodes){
            if(n.nodeType===3){const t=n.textContent.trim();if(t)out.push(t)}
            else if(n.nodeType===1){const st=getComputedStyle(n);
              if(st.display==='none'||st.visibility==='hidden')continue;walk(n)}}};
          walk(s);return out.join('\\n')}""",v))
    ctx.close(); b.close()
