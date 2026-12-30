import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c, devicestate as ds, ramdisk
from app import ui_html
tmp=tempfile.TemporaryDirectory(); c.DATA=Path(tmp.name)
studio=A.Studio(); state=studio.state(0)
state['ready']=True; state['engine_ready']=True
def payload(word):
    st=ds.from_reading(word,'',{'SRNM':'C39Q1234N72J','ECID':'0x1234567890ABCDEF','CPID':'0x8010','PRODUCT':'iPhone13,2','MODEL':'d53gap'})
    return {'capabilities':ramdisk.capabilities(),'state':st,'rows':ds.rows(st),'section':ramdisk.section(st)}
out=Path('/downloads')
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1400,'height':900},device_scale_factor=2,bypass_csp=True)
    p=ctx.new_page(); p.set_content(ui_html())
    p.evaluate("window.pywebview={api:new Proxy({},{get:(t,k)=>k==='state'?()=>null:()=>Promise.resolve(null)})};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(300)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(t)=>{document.documentElement.dataset.theme=t}",'violet')
    p.evaluate("(l)=>setLanguage(l)",'ar'); p.wait_for_timeout(250)
    p.evaluate("(v)=>page(v)",'ramdisk'); p.wait_for_timeout(250)
    for word,name in (('Booted','rd-booted-ar'),('Something New','rd-unknown-ar')):
        st=dict(state); st['ramdisk']=payload(word)
        p.evaluate("(s)=>render(s)",st); p.wait_for_timeout(250)
        p.locator('[data-view=ramdisk] .card.big').first.screenshot(path=str(out/(name+'.png')))
        print(name, p.locator('[data-view=ramdisk] .rd-line').first.inner_text())
    ctx.close(); b.close()
