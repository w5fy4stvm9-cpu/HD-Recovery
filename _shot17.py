from playwright.sync_api import sync_playwright
from app import ui_html
import app as A
st=A.Studio().state()
CYR="()=>{const out=[];const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;while(n=w.nextNode()){const t=n.textContent.trim();if(/[А-Яа-яЁё]/.test(t)){const el=n.parentElement;if(el&&el.offsetParent!==null)out.push(t.slice(0,50))}}return out}"
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1400,'height':900},device_scale_factor=2,bypass_csp=True)
    p=ctx.new_page(); p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(200)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("()=>{setLanguage('en')}")
    p.evaluate("(s)=>{render(s)}",st)
    p.wait_for_timeout(250)
    print('device page cyrillic:',p.evaluate(CYR)[:10])
    p.locator('[data-view=dashboard]').screenshot(path='/downloads/en-dash.png')
    p.evaluate("()=>{page('device')}")
    p.evaluate("(s)=>{render(s)}",st)
    p.wait_for_timeout(250)
    print('device view cyrillic:',p.evaluate(CYR)[:10])
    p.locator('[data-view=device]').screenshot(path='/downloads/en-device.png')
    b.close()
