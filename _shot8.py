from playwright.sync_api import sync_playwright
from app import Studio, ui_html
from test_panicread import HIS
s=Studio(); s.panic_paste(HIS.replace('watchdog timeout','bitmask 0x200000, watchdog timeout'))
r=s.state()['panic_reader']
print('codes:', [(c['status'], c.get('components')) for c in r['codes']])
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1400,'height':1000},device_scale_factor=2,bypass_csp=True)
    p=ctx.new_page(); p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.locator('[data-page=panic]').click(); p.wait_for_timeout(200)
    p.evaluate("(s)=>renderPanicReader(s)", {'panic_reader': r}); p.wait_for_timeout(300)
    card=p.locator('[data-view=panic] .card.big').filter(has=p.locator('[data-panic-reader] .fact')).first
    card.screenshot(path='/downloads/reader-codes.png')
    b.close()
