from playwright.sync_api import sync_playwright
from app import ui_html
import app as A
s=A.Studio()
fields={'product':'iPhone13,2','version':'27.2','build':'24B119','serial':'DNPDD2620F00','battery':'82','storage_total':'64000000000','storage_free':'1060000000','name':'iPhone 12'}
s._device_details={'fields':fields}
import diagnostics as D
s._diagnostics={'state':'done','total':8,'checks':D.run_all(fields,[{'name':'a'},{'name':'b'}])}
st=s.state()
CYR="()=>{const out=[];const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;while(n=w.nextNode()){const t=n.textContent.trim();if(/[А-Яа-яЁё]/.test(t)){const el=n.parentElement;if(el&&el.offsetParent!==null)out.push(t.slice(0,40))}}return out}"
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1400,'height':1100},device_scale_factor=2,bypass_csp=True)
    p=ctx.new_page(); p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null,backup_types:async()=>[],service_watch_start:async()=>({ok:false,error:'idevicesyslog.exe is not in the engine'})}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(200)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("()=>{setLanguage('en')}"); p.evaluate("()=>{page('diagnostics')}"); p.evaluate("(s)=>{render(s)}", st)
    p.evaluate("()=>{document.querySelectorAll('[data-console]').forEach(e=>e.replaceChildren())}")
    p.wait_for_timeout(250)
    print('cyrillic:', p.evaluate(CYR)[:6])
    print('cards:', p.evaluate("()=>{const f=document.querySelector('[data-face-card]'),w=document.querySelector('[data-watch-card]');return [!!f, f?f.offsetParent!==null:null, !!w, w?w.offsetParent!==null:null, document.querySelectorAll('.page:not([hidden])').length]}"))
    p.evaluate("()=>{const f=document.querySelector('[data-face-card]');if(f&&f.offsetParent===null){const sec=f.closest('.page');if(sec)sec.hidden=false}}")
    p.locator('[data-face-card]').screenshot(path='/downloads/face-card.png')
    p.locator('[data-watch-card]').screenshot(path='/downloads/watch-card.png')
    p.locator('[data-verdict-card]').screenshot(path='/downloads/verdict-card.png')
    p.locator('[data-face-verdict="pass"]').click(); p.wait_for_timeout(150)
    p.locator('[data-face-card]').screenshot(path='/downloads/face-card-recorded.png')
    b.close()
