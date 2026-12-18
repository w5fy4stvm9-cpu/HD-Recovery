from playwright.sync_api import sync_playwright
from app import Studio, ui_html
from test_panicread import HIS

s=Studio(); s.panic_paste(HIS); r=s.state()['panic_reader']
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    p=b.new_page(viewport={'width':1400,'height':1000})
    p.set_content(ui_html())
    p.evaluate("window.__captured=null;window.pywebview={api:{state:()=>null,panic_export:(t)=>{window.__captured=t;return {ok:true}}}};window.dispatchEvent(new Event('pywebviewready'))")
    p.locator('[data-page=panic]').click(); p.wait_for_timeout(200)
    p.evaluate("(s)=>renderPanicReader(s)", {'panic_reader': r}); p.wait_for_timeout(200)
    p.locator('[data-panic-export]').click(); p.wait_for_timeout(400)
    text=p.evaluate("window.__captured")
    print('--- captured report ---')
    print(text[:700])
    print('--- ends ---')
    print('has path?', '/tmp/' in (text or ''), '| has file name row?', 'panic-full' in (text or ''))
    b.close()
