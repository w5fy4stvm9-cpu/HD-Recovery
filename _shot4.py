from playwright.sync_api import sync_playwright
from app import Studio, ui_html
from test_panicread import HIS

s=Studio()
print('paste:', s.panic_paste(HIS))
r=s.state()['panic_reader']
print('verdict:', r['verdict'], '| action:', r.get('action'))
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1400,'height':1100},device_scale_factor=2,bypass_csp=True)
    p=ctx.new_page(); p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.locator('[data-page=panic]').click(); p.wait_for_timeout(300)
    p.evaluate("(s)=>renderPanicReader(s)", {'panic_reader': r}); p.wait_for_timeout(300)
    cards=p.locator('[data-view=panic] .card.big')
    n=cards.count()
    for i in range(n):
        if cards.nth(i).locator('[data-panic-paste]').count(): cards.nth(i).screenshot(path='/downloads/paste-card.png'); print('paste card', i)
        if cards.nth(i).locator('[data-panic-reader] .fact').count(): cards.nth(i).screenshot(path='/downloads/reader-action.png'); print('reader card', i)
    b.close()
