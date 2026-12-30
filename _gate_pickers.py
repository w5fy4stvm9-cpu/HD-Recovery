"""Every picker in the app must still reach the bridge: the 1.24.0 break was one line lost."""
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c
from app import ui_html
tmp=tempfile.TemporaryDirectory(); c.DATA=Path(tmp.name)
st=A.Studio(); s=st.state(0)
s.update({'ready':True,'engine_ready':True,'busy':False,'device':{'name':'iPhone','product':'iPhone12,1','board':'N104AP'},
          'watch':{'mode':'booted'},'device_details':None})
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1280,'height':720},bypass_csp=True)
    p=ctx.new_page()
    p.set_content(ui_html())
    # every bridge method records its name and resolves to null
    p.evaluate("""()=>{window.__calls=[];
      window.pywebview={api:new Proxy({},{get:(t,k)=>{
        if(k==='state')return ()=>null;
        return (...a)=>{window.__calls.push(String(k));return Promise.resolve(null)}}})};
      window.dispatchEvent(new Event('pywebviewready'))}""")
    p.wait_for_timeout(250); p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(c)=>setLanguage(c)",'en'); p.evaluate("(s)=>render(s)",s); p.wait_for_timeout(200)
    pages=p.evaluate("()=>[...document.querySelectorAll('.side [data-page]')].map(b=>b.dataset.page)")
    results=[]
    for name in pages:
        p.evaluate("(n)=>page(n)", name); p.wait_for_timeout(80)
        count=p.evaluate("()=>{const b=[...document.querySelectorAll('.main [data-browse]')];return b.length}")
        if not count: continue
        for i in range(count):
            p.evaluate("()=>{window.__calls=[]}")
            p.evaluate("(i)=>{const b=[...document.querySelectorAll('.main [data-browse]')];b[i].click()}", i)
            p.wait_for_timeout(120)
            calls=p.evaluate("()=>window.__calls.slice()")
            kind=p.evaluate("(i)=>{const b=[...document.querySelectorAll('.main [data-browse]')];return b[i].dataset.browse}", i)
            results.append((name, kind, calls))
    b.close()
bad=[r for r in results if not any(x in ('browse','attachBoot') for x in r[2])]
print('pickers found:', len(results))
for r in results: print('  ', r[0], r[1], '->', r[2][:3])
print('pickers that did not reach the bridge:', bad)
