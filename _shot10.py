from pathlib import Path
from playwright.sync_api import sync_playwright
from app import Studio, ui_html

Path('/tmp/log-ok.txt').write_text(Path('tests/sample_log.txt').read_text(encoding='utf-8'), encoding='utf-8')
s=Studio()
s._paths['log']='/tmp/log-ok.txt'
cases={
 'applies_no_plan': dict(s.flash_fix_status()),
}
# pretend a verified plan exists
class P: device=type('D',(),{'name':'iPhone 12','product':'iPhone13,2','board':'D53GAP'})(); fw=type('F',(),{'version':'27.2','build':'24B119'})(); signing=type('S',(),{'label':'iOS 27.2','product':'iPhone13,2','signed':True})()
s._plan=P()
cases['applies_ready']=dict(s.flash_fix_status())
for k,v in cases.items(): print(k, {x:v.get(x) for x in ('applicable','write_allowed','plan_ready','reason')})
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1400,'height':900},device_scale_factor=2,bypass_csp=True)
    p=ctx.new_page()
    p.expose_function('bridge', lambda m,a: cases['applies_ready'] if m=='flash_fix_status' else {'version':'v1','text':'Текст соглашения'})
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null,flash_fix_status:()=>window.bridge('flash_fix_status',[]),agreement:()=>window.bridge('agreement',[])}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(300)
    p.locator('[data-flash-fix]').click(); p.wait_for_timeout(500)
    print('shown:', p.locator('[data-flash-result]').inner_text()[:120])
    print('typeof openAgreement:', p.evaluate("typeof openAgreement"))
    print('state ready:', p.evaluate("(typeof state!=='undefined'&&state)?state.ready:'no-state'"))
    p.evaluate("render({ready:true,standard_ready:false,busy:false,device:{name:'iPhone 12'},tools:{},lines:[],seq:0,logs:[],console:[]})")
    p.wait_for_timeout(200)
    print('state ready now:', p.evaluate("state&&state.ready"))
    p.evaluate("openAgreement(true)"); p.wait_for_timeout(400)
    print('dialog open after direct call:', p.evaluate("document.getElementById('agreement').open"))
    p.locator('.card').filter(has=p.locator('[data-flash-fix]')).first.screenshot(path='/downloads/flash-fix.png')
    b.close()
