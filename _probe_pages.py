"""Every sidebar page, rendered with a phone attached, measured: does it paint content or a title?"""
import json
from playwright.sync_api import sync_playwright
from app import ui_html
import extensions as x
import _page_fixture as fx

STATE = {
    'device': {'name': 'iPhone', 'product': 'iPhone13,2', 'board': 'd53gAP'},
    'device_details': {'state': 'ok', 'message': '', 'udid': 'd1a6370e',
                       'fields': dict(fx.FIELDS, password_protected='false'),
                       'closed': dict(x.CLOSED_FIELDS), 'model_name': 'iPhone 12'},
    'tools': {}, 'engine_ready': True, 'busy': False,
}
PAGES = ['dashboard', 'device', 'devicefull', 'nand', 'firmware', 'logs', 'recovery', 'ramdisk',
         'arduino', 'purple', 'settings', 'diagnostics', 'panic', 'errors', 'logcheck', 'boot',
         'console', 'toolbox', 'apps', 'backup', 'parts', 'center', 'history', 'updates', 'standard']

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1000}, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(200)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(c)=>setLanguage(c)", 'ar')
    rows = []
    for page in PAGES:
        p.evaluate("(v)=>page(v)", page)
        p.wait_for_timeout(120)
        info = p.evaluate("""(v)=>{const s=document.querySelector('[data-view='+v+']');
            if(!s)return {missing:true};
            const vis=e=>{const st=getComputedStyle(e);const r=e.getBoundingClientRect();
              return st.display!=='none'&&st.visibility!=='hidden'&&r.width>0&&r.height>0};
            const texts=Array.from(s.querySelectorAll('h2,p,span,div,button,label,li,td,th,pre'))
              .filter(e=>vis(e)&&e.children.length===0).map(e=>e.textContent.trim()).filter(Boolean);
            const controls=Array.from(s.querySelectorAll('button,input,select,textarea')).filter(vis).length;
            const title=(s.querySelector('h2')||{}).textContent||'';
            return {title:title.trim(), words:texts.join(' ').split(/\\s+/).filter(Boolean).length,
                    distinct:texts.length, controls:controls, height:Math.round(s.getBoundingClientRect().height)}}""", page)
        rows.append((page, info))
    print('%-12s %-34s %6s %8s %8s %7s' % ('page', 'first heading', 'words', 'texts', 'controls', 'height'))
    for page, i in rows:
        if i.get('missing'):
            print('%-12s %-34s %s' % (page, '-', 'NO SECTION'))
            continue
        print('%-12s %-34s %6d %8d %8d %7d' % (page, (i['title'] or '-')[:34], i['words'], i['distinct'], i['controls'], i['height']))
    ctx.close(); b.close()
