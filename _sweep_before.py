"""Russian left visible in the Arabic UI before the first state render, page by page."""
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c
from app import ui_html

tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
CYR = ("()=>{const out=[];const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;"
       "while(n=w.nextNode()){const t=n.textContent.trim();if(/[А-Яа-яЁё]/.test(t)){const el=n.parentElement;"
       "if(el&&el.offsetParent!==null){out.push((el.id?'#'+el.id:'')+(el.className&&typeof el.className==='string'?'.'+el.className.split(' ')[0]:'')+' :: '+t.slice(0,80))}}}return out}")
with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    p = b.new_context(viewport={'width':1400,'height':1000}, bypass_csp=True).new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null,backup_types:async()=>[]}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(250)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(l)=>{setLanguage(l)}", 'ar')
    pages = p.evaluate("()=>[...document.querySelectorAll('.side [data-page]')].map(b=>b.dataset.page)")
    total = 0
    for name in pages:
        p.evaluate("(v)=>{page(v)}", name)
        p.wait_for_timeout(80)
        found = p.evaluate(CYR)
        if found:
            print('==', name, len(found))
            for line in found: print('   ', line)
        total += len(found)
    print('TOTAL before first render:', total)
    b.close()
