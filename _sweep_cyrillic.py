"""Every visible Russian string the Arabic UI still shows, page by page, as rendered."""
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

import app as A
import core as c
from app import ui_html

tmp = tempfile.TemporaryDirectory()
c.DATA = Path(tmp.name)
studio = A.Studio()
state = studio.state()
ramdisk_payload = studio.ramdisk_state()

CYR = ("()=>{const out=[];const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;"
       "while(n=w.nextNode()){const t=n.textContent.trim();if(/[А-Яа-яЁё]/.test(t)){const el=n.parentElement;"
       "if(el&&el.offsetParent!==null){out.push((el.id?'#'+el.id:'')+(el.className&&typeof el.className==='string'?'.'+el.className.split(' ')[0]:'')+' :: '+t.slice(0,90))}}}return out}")

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1000}, device_scale_factor=1, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null,ramdisk_state:async()=>null,backup_types:async()=>[]}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(300)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(l)=>{setLanguage(l)}", 'ar')
    p.evaluate("(s)=>{render(s)}", state)
    p.wait_for_timeout(300)
    pages = p.evaluate("()=>[...document.querySelectorAll('.side [data-page]')].map(b=>b.dataset.page)")
    total = []
    for name in pages:
        p.evaluate("(v)=>{page(v)}", name)
        if name == 'ramdisk':
            p.evaluate("(r)=>{renderRamdisk(r)}", ramdisk_payload)
        p.wait_for_timeout(120)
        found = p.evaluate(CYR)
        if found:
            print('==', name)
            for line in found:
                print('   ', line)
        total += [(name, line) for line in found]
    print('TOTAL visible Russian strings in the Arabic UI:', len(total))
    p.evaluate("()=>{page('dashboard')}")
    p.wait_for_timeout(150)
    p.screenshot(path='/downloads/arabic-chrome.png')
    b.close()
