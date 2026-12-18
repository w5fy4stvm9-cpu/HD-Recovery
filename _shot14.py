from playwright.sync_api import sync_playwright
from app import ui_html
st={'device_details':{'fields':{'version':'27.2','serial':'DNPDD2620F00'},'stale':True,'stale_message':'The phone disconnected during the read.'},'panic_list':[]}
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    p=b.new_page(); p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(200)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(s)=>renderIdentity(s)", st); p.wait_for_timeout(150)
    el=p.locator('[data-stale-line]')
    print('hidden:', el.get_attribute('hidden') is not None)
    print('text:', el.inner_text()[:140])
    b.close()
