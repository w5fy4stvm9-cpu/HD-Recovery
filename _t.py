from playwright.sync_api import sync_playwright
from app import Studio, ui_html
s=Studio(); st=dict(s.state())
st['tools']={'mode':{'mode':'recovery','text':'Телефон в Recovery.','need':'Переведите телефон в Normal.'}}
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    p=b.new_page(); p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(300)
    p.evaluate("(s)=>{state=s;updateButtons()}", st)
    p.wait_for_timeout(200)
    print('title:', repr(p.evaluate("document.querySelector('[data-utility=panic_pull]').getAttribute('title')")))
    print('aria:', p.evaluate("document.querySelector('[data-utility=panic_pull]').getAttribute('aria-disabled')"))
    print('disabled:', p.evaluate("document.querySelector('[data-utility=panic_pull]').disabled"))
    b.close()
