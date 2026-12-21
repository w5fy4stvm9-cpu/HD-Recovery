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
with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1000}, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:new Proxy({},{get:(t,k)=>k==='state'?()=>null:()=>Promise.resolve(null)})};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(300)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(c)=>setLanguage(c)", 'ar')
    p.evaluate("(v)=>page(v)", 'purple')
    p.wait_for_timeout(250)
    out = p.evaluate("""()=>{
      const s=document.querySelector('[data-view=purple]');
      const vis=e=>{const st=getComputedStyle(e);const r=e.getBoundingClientRect();
        return st.display!=='none'&&st.visibility!=='hidden'&&r.width>0&&r.height>0};
      const cards=Array.from(s.querySelectorAll('.card')).map(c=>{
        const r=c.getBoundingClientRect(), st=getComputedStyle(c);
        const kids=Array.from(c.children).map(k=>{
          const kr=k.getBoundingClientRect();
          return {tag:k.tagName.toLowerCase(), cls:k.className||'', h:Math.round(kr.height),
                  txt:(k.textContent||'').trim().slice(0,60)};});
        return {h:Math.round(r.height), w:Math.round(r.width), pad:st.padding,
                h2:(c.querySelector('h2')||{}).textContent||'', kids};
      });
      const h1=document.querySelector('.main h1, .top h1, h1');
      const head={h1:h1?h1.textContent.trim():null};
      const emptyP=Array.from(s.querySelectorAll('p')).filter(e=>vis(e)&&!e.textContent.trim())
        .map(e=>({cls:e.className,h:Math.round(e.getBoundingClientRect().height),attr:e.getAttributeNames().filter(a=>a.startsWith('data-')).join(',')}));
      return {cards, head, emptyP};
    }""")
    print(json.dumps(out, ensure_ascii=False, indent=1))
    b.close()
