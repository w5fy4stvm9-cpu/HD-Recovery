"""His session as closely as this harness can make it: a real iPhone 12 attached, the app open,
then every page in sidebar order. No page may fail and the log must stay empty."""
import json, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c, extensions as x
from app import ui_html
import _page_fixture as fx

tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
studio = A.Studio()
try:
    state = studio.state(0)
except TypeError:
    state = studio.state()

# the phone he has on the bench: an iPhone 12, attached, its details already read
state['device'] = {'name': 'iPhone', 'product': 'iPhone13,2', 'board': 'd53gAP'}
state['device_details'] = {'state': 'ok', 'message': '', 'udid': 'd1a6370eb3de48d687eaca244846923d88620000',
                           'fields': dict(fx.FIELDS, password_protected='false'),
                           'closed': dict(x.CLOSED_FIELDS), 'model_name': 'iPhone 12'}
state['ready'] = True
state['engine_ready'] = True

PAGES = ['dashboard','device','devicefull','nand','firmware','logs','recovery','ramdisk','arduino',
         'purple','settings','diagnostics','panic','errors','logcheck','boot','console','toolbox',
         'apps','backup','parts','center','history','updates','standard']

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1000}, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(200)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(c)=>setLanguage(c)", 'ar')
    out = p.evaluate("(s)=>{try{render(s);return 'ok'}catch(e){return 'threw: '+e.message}}", state)
    print('render(hisState) ->', out)
    print('%-12s %-30s %6s %8s' % ('page', 'heading', 'words', 'controls'))
    bad = []
    for page in PAGES:
        p.evaluate("(v)=>page(v)", page)
        p.wait_for_timeout(80)
        info = p.evaluate("""(v)=>{const s=document.querySelector('[data-view='+v+']');
            const vis=e=>{const st=getComputedStyle(e);const r=e.getBoundingClientRect();
              return st.display!=='none'&&st.visibility!=='hidden'&&r.width>0&&r.height>0};
            const words=Array.from(s.querySelectorAll('h2,p,span,div,button,label,li,td,th,pre'))
              .filter(e=>vis(e)&&e.children.length===0).map(e=>e.textContent.trim()).filter(Boolean)
              .join(' ').split(/\\s+/).filter(Boolean).length;
            const controls=Array.from(s.querySelectorAll('button,input,select,textarea')).filter(vis).length;
            return {t:((s.querySelector('h2')||{}).textContent||'').trim(),w:words,c:controls}}""", page)
        if info['w'] < 5 and info['c'] == 0:
            bad.append(page)
        print('%-12s %-30s %6d %8d' % (page, info['t'][:30], info['w'], info['c']))
    log = p.evaluate("()=>Array.from(document.querySelectorAll('.log div')).map(e=>e.textContent).filter(t=>t.indexOf('failed')>=0)")
    print('pages that painted nothing:', bad or 'none')
    print('render failures in the log:', log or 'none')
    ctx.close(); b.close()
