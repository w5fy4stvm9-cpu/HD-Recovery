from playwright.sync_api import sync_playwright
from app import Studio, ui_html
from test_panicread import HIS
s=Studio(); s.panic_paste(HIS); r=s.state()['panic_reader']
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1400,'height':900},device_scale_factor=2,bypass_csp=True)
    p=ctx.new_page(); p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.locator('[data-page=panic]').click(); p.wait_for_timeout(200)
    p.evaluate("(s)=>renderPanicReader(s)", {'panic_reader': r}); p.wait_for_timeout(300)
    over=p.evaluate("""()=>{const bad=[];for(const el of document.querySelectorAll('[data-view=panic] *')){const r=el.getBoundingClientRect();if(r.width>0&&r.right>window.innerWidth+1)bad.push((el.className||el.tagName)+':'+Math.round(r.right))}return bad.slice(0,6)}""")
    print('overflowing elements at 1400x900:', over)
    p.screenshot(path='/downloads/panic-page-1400.png', full_page=False)
    b.close()
