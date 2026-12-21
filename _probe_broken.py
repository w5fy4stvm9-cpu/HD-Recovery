"""Every page against a state with deliberate holes: does it still paint?"""
import json
from playwright.sync_api import sync_playwright
from app import ui_html

BAD = {'device': None, 'device_details': None, 'evidence': None, 'paths': None,
       'tools': None, 'firmware': None, 'signing': None, 'boot': None, 'update_check': None,
       'lines': 'not-an-array', 'logs': None, 'progress': None, 'seq': None, 'result': None,
       'stage': None, 'ready': None, 'engine_ready': None, 'version': None}
PAGES = ['dashboard','device','devicefull','nand','firmware','logs','recovery','ramdisk','arduino',
         'purple','settings','diagnostics','panic','errors','logcheck','boot','console','toolbox',
         'apps','backup','parts','center','history','updates','standard']

with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1400,'height':1000},bypass_csp=True); p=ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(200)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(c)=>setLanguage(c)",'ar')
    err = p.evaluate("(bad)=>{try{render(bad);return 'no throw'}catch(e){return 'THREW: '+e.message}}", BAD)
    print('render(badState) ->', err)
    logged = p.evaluate("()=>Array.from(document.querySelectorAll('.log div')).map(e=>e.textContent).filter(t=>t.indexOf('failed')>=0).slice(0,8)")
    print('logged failures:', logged)
    print('%-12s %-30s %6s %8s %7s' % ('page','heading','words','controls','height'))
    empty=[]
    for page in PAGES:
        p.evaluate("(v)=>page(v)", page); p.wait_for_timeout(90)
        i = p.evaluate("""(v)=>{const s=document.querySelector('[data-view='+v+']');
            const vis=e=>{const st=getComputedStyle(e);const r=e.getBoundingClientRect();
              return st.display!=='none'&&st.visibility!=='hidden'&&r.width>0&&r.height>0};
            const texts=Array.from(s.querySelectorAll('h2,p,span,div,button,label,li,td,th,pre'))
              .filter(e=>vis(e)&&e.children.length===0).map(e=>e.textContent.trim()).filter(Boolean);
            const controls=Array.from(s.querySelectorAll('button,input,select,textarea')).filter(vis).length;
            return {title:((s.querySelector('h2')||{}).textContent||'').trim(),
                    words:texts.join(' ').split(/\\s+/).filter(Boolean).length,controls:controls,
                    height:Math.round(s.getBoundingClientRect().height)}}""", page)
        if i['words'] < 5 and i['controls'] == 0: empty.append(page)
        print('%-12s %-30s %6d %8d %7d' % (page, i['title'][:30], i['words'], i['controls'], i['height']))
    print('pages with nothing:', empty or 'none')
    ctx.close(); b.close()
