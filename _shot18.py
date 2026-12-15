from playwright.sync_api import sync_playwright
from app import ui_html
import app as A, glob
s=A.Studio(); cap=sorted(glob.glob('tests/boot_corpus/*.log'))[0]
s.boot_attach(cap); payload=s.state()['boot']
CYR="()=>{const out=[];const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;while(n=w.nextNode()){const t=n.textContent.trim();if(/[А-Яа-яЁё]/.test(t)){const el=n.parentElement;if(el&&el.offsetParent!==null)out.push(t.slice(0,60))}}return out}"
LANGS=['en','zh','ar','es','pt','vi']
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1400,'height':900},device_scale_factor=2,bypass_csp=True)
    p=ctx.new_page(); p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(200)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    for lang in LANGS:
        p.evaluate("(l)=>{setLanguage(l)}", lang)
        p.evaluate("()=>{page('boot')}")
        p.evaluate("(b)=>{renderBoot(b)}", payload)
        p.wait_for_timeout(150)
        bad=p.evaluate(CYR)
        print(lang, 'cyrillic:', bad[:6])
    p.evaluate("()=>{setLanguage('en')}"); p.evaluate("()=>{page('boot')}"); p.evaluate("(b)=>{renderBoot(b)}", payload)
    p.wait_for_timeout(150)
    p.locator('[data-view=boot]').screenshot(path='/downloads/boot-en.png')
    b.close()
