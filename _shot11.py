from playwright.sync_api import sync_playwright
from app import ui_html
st={'device_details':{'fields':{'battery':'82','storage_total':'64000000000','storage_free':'1060000000','cycles':''}}}
SHOW = "Array.from(document.querySelectorAll('.page')).forEach(e=>{e.hidden=(e.dataset.view!=='dashboard')})"
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1400,'height':1000},device_scale_factor=2,bypass_csp=True)
    p=ctx.new_page(); p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(300)
    p.evaluate(SHOW)
    p.evaluate("(s)=>renderPower(s)", st)
    p.evaluate("window.tick=()=>{}")
    print('host hidden:', p.evaluate("document.querySelector('[data-power-cards]').hidden"))
    print('cards:', p.evaluate("document.querySelector('[data-power-cards]').children.length"))
    print('page hidden:', p.evaluate("document.querySelector('[data-view=dashboard]').hidden"))
    print('rect:', p.evaluate("JSON.stringify(document.querySelector('[data-power-cards]').getBoundingClientRect())"))
    host=p.locator('[data-power-cards]')
    host.screenshot(path='/downloads/power-cards.png')
    print('rings:', p.locator('[data-power-cards] .mini-ring span').all_inner_texts())
    p.locator('[data-power-cards] button.ghost').first.click(); p.wait_for_timeout(200)
    host.screenshot(path='/downloads/power-cards-details.png')
    b.close()
