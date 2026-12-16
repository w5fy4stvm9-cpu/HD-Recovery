from playwright.sync_api import sync_playwright
from app import ui_html
import app as A
s=A.Studio()
import os
path=os.path.abspath('tests/panic-full-ios11.ips')
s._panic_files=[path]
s._panic_list=[{'name':'panic-full-ios11.ips','path':path,'date':'2019-01-13','kind':'panic-full','build':'15E302'}]
r=s.panic_open('panic-full-ios11.ips')
print('open ok:', r.get('ok'), str(r.get('error',''))[:80])
st=s.state(); pr=st.get('panic_reader') or {}
print('reader keys:', sorted(pr)[:14])
print('cpu/caller:', pr.get('cpu'), pr.get('caller'), 'build:', pr.get('build'), 'verdict:', (pr.get('verdict') or {}).get('kind'))
CYR="()=>{const out=[];const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;while(n=w.nextNode()){const t=n.textContent.trim();if(/[А-Яа-яЁё]/.test(t)){const el=n.parentElement;if(el&&el.offsetParent!==null)out.push(t.slice(0,40))}}return out}"
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1400,'height':1100},device_scale_factor=2,bypass_csp=True)
    p=ctx.new_page(); p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null,backup_types:async()=>[]}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(200)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("()=>{setLanguage('en')}"); p.evaluate("()=>{page('panic')}"); p.evaluate("(s)=>{render(s)}", st)
    p.evaluate("()=>{document.querySelectorAll('[data-console]').forEach(e=>e.replaceChildren())}")
    p.wait_for_timeout(250)
    print('cyrillic:', p.evaluate(CYR)[:5])
    p.locator('[data-panic-reader]').screenshot(path='/downloads/panic-reader-real.png')
    b.close()
