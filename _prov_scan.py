"""Repository-shaped strings on a reading line, scanned across every page."""
import re, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c
from app import ui_html
PAGES=['dashboard','device','devicefull','nand','mid','firmware','logs','recovery','ramdisk','arduino','purple',
       'syscfg','settings','diagnostics','panic','errors','boot','console','apps','backup','parts','history',
       'updates','standard','bench','applediag','forensics','files','records']
PAT=re.compile(r'(docs/[\w./-]+|\b[\w-]+\.(?:md|py|sh|cmd|iss)\b|\bgit\s+(?:clone|log|show|checkout)\b|branch\s+[\w/-]+|\b[0-9a-f]{12,40}\b)')
tmp=tempfile.TemporaryDirectory(); c.DATA=Path(tmp.name)
st=A.Studio(); s=st.state(0)
s.update({'ready':True,'engine_ready':True,'busy':False,'device':None,'watch':{'mode':'absent'},'device_details':None})
hits={}
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1280,'height':720},bypass_csp=True)
    p=ctx.new_page(); p.set_content(ui_html())
    p.evaluate("window.pywebview={api:new Proxy({},{get:(t,k)=>k==='state'?()=>null:()=>Promise.resolve(null)})};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(250); p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(c)=>setLanguage(c)",'en'); p.evaluate("(s)=>render(s)",s); p.wait_for_timeout(150)
    for n in PAGES:
        p.evaluate("(n)=>page(n)",n); p.wait_for_timeout(90)
        t=p.evaluate("()=>{const m=document.querySelector('.main');return m?m.innerText:''}")
        got=[ln.strip() for ln in t.split('\n') if PAT.search(ln)]
        if got: hits[n]=got[:4]
    # the ram disk page with its capabilities filled
    p.evaluate("()=>page('ramdisk')")
    b.close()
print('pages with repository-shaped text:',len(hits))
for k,v in hits.items():
    print('==',k)
    for line in v: print('   ',line[:140])
