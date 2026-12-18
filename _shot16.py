from playwright.sync_api import sync_playwright
from app import ui_html
import diagnostics as D
fields={'product':'iPhone13,2','version':'27.2','build':'24B119','serial':'DNPDD2620F00',
        'battery':'82','storage_total':'64000000000','storage_free':'1060000000','name':'iPhone 12','region':'en_EG','activation':'Activated'}
diag={'state':'done','total':8,'checks':D.run_all(fields,[{'name':'a'},{'name':'b'}])}
st={'device_details':{'fields':fields},'panic_list':[{'name':'a'},{'name':'b'}],'diagnostics':diag,'paths':{}}
CYR="()=>{const out=[];const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;while(n=w.nextNode()){const t=n.textContent.trim();if(/[А-Яа-яЁё]/.test(t)){const el=n.parentElement;if(el&&el.offsetParent!==null)out.push(t.slice(0,60))}}return out}"
def shot(p,tag,show,extra=None,size='[data-view=device]'):
    p.evaluate(show)
    if extra: p.evaluate(extra)
    p.wait_for_timeout(200)
    print(tag,'cyrillic:',p.evaluate(CYR)[:8])
    p.locator(size).screenshot(path='/downloads/%s.png'%tag)
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1400,'height':900},device_scale_factor=2,bypass_csp=True)
    p=ctx.new_page(); p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(200)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("()=>{setLanguage('en');updateButtons()}")
    DEV="Array.from(document.querySelectorAll('.page')).forEach(e=>{e.hidden=(e.dataset.view!=='device')})"
    DASH="Array.from(document.querySelectorAll('.page')).forEach(e=>{e.hidden=(e.dataset.view!=='dashboard')})"
    shot(p,'en-device',DEV,"(s)=>{renderIdentity(s);renderPower(s);renderCheckCard(s);renderChargeStrip(s)}")
    shot(p,'en-dash',DASH,"(s)=>{val('issue','Нет подтверждения');val('reason',T('Нужен журнал последнего сбоя'))}",'.main')
    b.close()
