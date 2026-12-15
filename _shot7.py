from pathlib import Path
from playwright.sync_api import sync_playwright
from app import Studio, ui_html

Path('/tmp/log-codeonly.txt').write_text('CHECKPOINT FAILURE: install_splat (error 1110)\n', encoding='utf-8')
s=Studio()
states={}
s._paths['log']='tests/sample_log.txt'
states['applies']=s.flash_fix_check()
s._paths['log']='/tmp/log-codeonly.txt'
states['refused']=s.flash_fix_check()
for k,v in states.items(): print(k, {x:v.get(x) for x in ('ok','write_allowed','reason','numbers_contradict')})
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1400,'height':900},device_scale_factor=2,bypass_csp=True)
    p=ctx.new_page()
    p.expose_function('bridge', lambda m,a: states['applies'] if m=='flash_fix_check' else None)
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null,flash_fix_check:()=>window.bridge('flash_fix_check',[])}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(300)
    card=p.locator('.card').filter(has=p.locator('[data-flash-check]')).first
    p.locator('[data-flash-check]').click(); p.wait_for_timeout(400)
    print('applies text:', p.locator('[data-flash-result]').inner_text()[:120])
    card.screenshot(path='/downloads/flash-check-applies.png')
    p.evaluate("window.pywebview.api.flash_fix_check=()=>window.bridge('refused',[])")
    p.evaluate("(r)=>window.__r=r", states['refused'])
    b.close()
