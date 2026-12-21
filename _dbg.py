from playwright.sync_api import sync_playwright
from app import ui_html
import extensions as x, _page_fixture as fx
FIELDS = dict(fx.FIELDS, password_protected='false')
STATE = {'device': {'name':'iPhone'}, 'device_details': {'state':'ok','message':'','udid':'u','fields':FIELDS,'closed':dict(x.CLOSED_FIELDS),'model_name':'iPhone 12'}}
SHOW = ("Array.from(document.querySelectorAll('.page')).forEach(e=>{e.hidden=(e.dataset.view!=='device')});"
        "document.querySelector('[data-details-panel]').hidden=false;")
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1400,'height':1000},bypass_csp=True); p=ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(200); p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(c)=>setLanguage(c)",'ar'); p.evaluate(SHOW)
    p.evaluate("(s)=>{renderIdentity(s);renderDetailsPanel(s)}",STATE); p.wait_for_timeout(250)
    print(p.evaluate("""()=>{const q=s=>document.querySelector(s);const m=e=>e?[Math.round(e.getBoundingClientRect().width),e.scrollWidth,e.clientWidth,getComputedStyle(e).overflowX,getComputedStyle(e).minWidth]:null;
      return {panel:m(q('[data-details-panel]')),card:m(q('[data-details-panel] .card')),body:m(q('[data-details-body]')),scroll:m(q('.idscroll')),table:m(q('.idtable')),main:m(q('.main')),grid:m(q('[data-view=device] .grid'))}}"""))
    ctx.close(); b.close()
