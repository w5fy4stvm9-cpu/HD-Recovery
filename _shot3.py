import json
from pathlib import Path
from playwright.sync_api import sync_playwright
from app import Studio, ui_html

from test_panicread import HIS
path=Path('/tmp/panic-full-2026-12-14-070416.50.ips')
path.write_text(HIS, encoding='utf-8')
s=Studio(); s._panic_files=[str(path)]
print('open:', s.panic_open(path.name))
st=s.state()
r=st['panic_reader']
print('keys:', sorted(k for k in r))
print('blob chars:', len(r.get('blob') or ''))
print('verdict:', r.get('verdict'))
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1400,'height':1000},device_scale_factor=2,bypass_csp=True)
    p=ctx.new_page(); p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.locator('[data-page=panic]').click(); p.wait_for_timeout(300)
    p.evaluate("(s)=>renderPanicReader(s)", {'panic_reader': r})
    p.wait_for_timeout(300)
    pre=p.locator('[data-panic-reader] pre').inner_text()
    print('panel text:', repr(pre[:160]))
    card=p.locator('[data-view=panic] .card.big').filter(has=p.locator('[data-panic-reader] .fact')).first
    card.screenshot(path='/downloads/panic-reader-real.png')
    b.close()
