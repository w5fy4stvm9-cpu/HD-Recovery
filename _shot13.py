from playwright.sync_api import sync_playwright
from app import ui_html
import diagnostics as D
fields={'product':'iPhone13,2','version':'27.2','build':'24B119','serial':'DNPDD2620F00',
        'battery':'82','storage_total':'64000000000','storage_free':'1060000000'}
done={'state':'done','total':8,'checks':D.run_all(fields,[{'name':'a'},{'name':'b'}])}
running={'state':'running','total':8,'checks':D.run_all(fields,[])[:3]}
SHOW="Array.from(document.querySelectorAll('.page')).forEach(e=>{e.hidden=(e.dataset.view!=='device')})"
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1400,'height':1000},device_scale_factor=2,bypass_csp=True)
    p=ctx.new_page(); p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(300)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate(SHOW)
    p.locator('[data-open-diag]').click(); p.wait_for_timeout(200)
    p.evaluate("(s)=>renderDiagnostics({diagnostics:s})", running); p.wait_for_timeout(200)
    p.locator('[data-diag-panel]').screenshot(path='/downloads/diag-running.png')
    p.evaluate("(s)=>renderDiagnostics({diagnostics:s})", done); p.wait_for_timeout(200)
    p.locator('[data-diag-panel]').screenshot(path='/downloads/diag-done.png')
    print('rows:', p.evaluate("document.querySelectorAll('[data-diag-results] .fact').length"))
    b.close()
