from playwright.sync_api import sync_playwright
from app import ui_html
import app as A
CYR="()=>{const out=[];const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;while(n=w.nextNode()){const t=n.textContent.trim();if(/[А-Яа-яЁё]/.test(t)){const el=n.parentElement;if(el&&el.offsetParent!==null)out.push(t.slice(0,50))}}return out}"
cases=[('nand-bare','K5A4'),('nand-12','K5A4CF0985TA'),('nand-apn','335S00542'),('nand-unknown','TSB9999')]
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1400,'height':1000},device_scale_factor=2,bypass_csp=True)
    p=ctx.new_page(); p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null,backup_types:async()=>[]}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(200)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    s=A.Studio(); st=s.state()
    for tag,code in cases:
        r=s.nand_lookup(code)
        print(tag, 'status=',r.get('status'),'gb=',r.get('capacity_gb'),'source=',r.get('capacity_source'))
        p.evaluate("()=>{setLanguage('en')}"); p.evaluate("()=>{page('nand')}"); p.evaluate("(s)=>{render(s)}", st)
        p.evaluate("(c)=>{document.getElementById('nand-input').value=c}", code)
        p.evaluate("(r)=>{renderNand(r)}", r)
        p.evaluate("()=>{document.querySelectorAll('[data-console]').forEach(e=>e.replaceChildren())}")
        p.wait_for_timeout(200)
        print('  cyrillic:',p.evaluate(CYR)[:5])
        p.locator('[data-view=nand]').screenshot(path='/downloads/%s.png'%tag)
    b.close()
