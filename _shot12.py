from playwright.sync_api import sync_playwright
from app import ui_html
st={'device_details':{'fields':{'name':'iPhone 12','product':'iPhone13,2','version':'27.2','build':'24B119',
     'serial':'DNPDD2620F00','imei':'35304511597868','region':'en_EG','activation':'Activated',
     'battery':'82','storage_total':'64000000000','storage_free':'1060000000','ecid':'000C51441A40001E',
     'wifi':'FC:66:CF:18:66:B7','baseband':'8.10.01','stale':True,'stale_message':'The phone disconnected during the read.'}},
    'panic_list':[{'name':'a'},{'name':'b'}],
}
SHOW="Array.from(document.querySelectorAll('.page')).forEach(e=>{e.hidden=(e.dataset.view!=='device')})"
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1400,'height':1000},device_scale_factor=2,bypass_csp=True)
    p=ctx.new_page(); p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(300)
    p.evaluate(SHOW)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(s)=>{renderIdentity(s);renderPower(s);renderDetailsPanel(s);renderChargeStrip(s)}", st)
    p.wait_for_timeout(300)
    print('rows:', p.evaluate("document.querySelectorAll('[data-identity-rows] .fact').length"))
    print('crash:', p.locator('[data-crash-logs]').inner_text())
    p.locator('[data-view=device]').screenshot(path='/downloads/information-page.png')
    p.locator('[data-open-details]').click(); p.wait_for_timeout(200)
    p.locator('[data-details-panel]').screenshot(path='/downloads/details-panel.png')
    b.close()
