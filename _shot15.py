from playwright.sync_api import sync_playwright
from app import ui_html
import diagnostics as D
fields={'product':'iPhone13,2','version':'27.2','build':'24B119','serial':'DNPDD2620F00',
        'battery':'82','storage_total':'64000000000','storage_free':'1060000000','name':'iPhone 12','region':'en_EG','activation':'Activated'}
diag={'state':'done','total':8,'checks':D.run_all(fields,[{'name':'a'},{'name':'b'}])}
st={'device_details':{'fields':fields},'panic_list':[{'name':'a'},{'name':'b'}],'diagnostics':diag}
SHOW="Array.from(document.querySelectorAll('.page')).forEach(e=>{e.hidden=(e.dataset.view!=='device')})"
for w,h,tag in ((1400,900,'wide'),(1050,720,'min')):
    with sync_playwright() as pw:
        b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
        ctx=b.new_context(viewport={'width':w,'height':h},device_scale_factor=2,bypass_csp=True)
        p=ctx.new_page(); p.set_content(ui_html())
        p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
        p.wait_for_timeout(200)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate(SHOW)
        p.evaluate("(s)=>{renderIdentity(s);renderPower(s);renderCheckCard(s);renderChargeStrip(s)}", st)
        p.wait_for_timeout(250)
        over=p.evaluate("()=>{const bad=[];for(const el of document.querySelectorAll('[data-view=device] *')){const r=el.getBoundingClientRect();if(r.width>0&&r.right>window.innerWidth+1)bad.push((el.className||el.tagName)+':'+Math.round(r.right))}return bad.slice(0,5)}")
        print(tag, 'overflow:', over)
        p.locator('[data-view=device]').screenshot(path='/downloads/device-%s.png'%tag)
        b.close()
