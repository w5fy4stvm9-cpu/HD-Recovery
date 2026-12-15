from pathlib import Path
from playwright.sync_api import sync_playwright
from app import Studio, ui_html

Path('/tmp/log-codeonly.txt').write_text('CHECKPOINT FAILURE: install_splat (error 1110)\n', encoding='utf-8')
s=Studio()
s._paths['log']='/tmp/log-codeonly.txt'
refused=s.flash_fix_check()
print('refused:', {k:refused.get(k) for k in ('ok','write_allowed','reason')})
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1400,'height':900},device_scale_factor=2,bypass_csp=True)
    p=ctx.new_page()
    p.expose_function('bridge', lambda m,a: refused)
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null,flash_fix_check:()=>window.bridge('flash_fix_check',[])}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(300)
    p.locator('[data-flash-check]').click(); p.wait_for_timeout(400)
    print('shown:', p.locator('[data-flash-result]').inner_text()[:160])
    p.locator('.card').filter(has=p.locator('[data-flash-check]')).first.screenshot(path='/downloads/flash-check-refused.png')
    b.close()
