"""The NAND matrix: the sticky header under scroll, and a cell's own panel, in Arabic and Russian."""
import json
from playwright.sync_api import sync_playwright
from app import ui_html
import nandmatrix

payload = json.dumps(nandmatrix.payload(), ensure_ascii=False)

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    for lang in ('ar', 'ru'):
        ctx = b.new_context(viewport={'width': 1400, 'height': 950}, device_scale_factor=2, bypass_csp=True)
        p = ctx.new_page(); p.set_content(ui_html())
        p.evaluate("""(payload)=>{const data=JSON.parse(payload);
          window.pywebview={api:new Proxy({},{get:(t,k)=>{
            if(k==='state')return ()=>null;
            if(k==='nand_matrix')return async()=>data;
            if(k==='nand_packages')return async()=>({status:'ok',rows:[],total:0});
            return ()=>Promise.resolve(null)}})};
          window.dispatchEvent(new Event('pywebviewready'))}""", payload)
        p.wait_for_timeout(250)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("()=>{document.documentElement.dataset.theme='violet'}")
        p.evaluate("(c)=>setLanguage(c)", lang)
        p.evaluate("()=>page('nand')")
        p.wait_for_timeout(700)
        sticky = p.evaluate("""()=>{const wrap=document.querySelector('.nm-wrap');const head=wrap.querySelector('thead');
          wrap.scrollTop=600;
          const w=wrap.getBoundingClientRect(), h=head.getBoundingClientRect();
          return {stuck: Math.abs(h.top-w.top)<2, headTop:Math.round(h.top), wrapTop:Math.round(w.top)}}""")
        p.wait_for_timeout(200)
        p.screenshot(path='/downloads/nandsticky-%s.png' % lang)
        # open one cell
        cell = p.evaluate("""()=>{const td=document.querySelector('.nm-wrap tbody td.nm-gen[data-code]');
          if(!td)return null; td.click(); const box=document.querySelector('[data-nm-detail]');
          const r=box.getBoundingClientRect();
          return {hidden:box.hidden, text:box.textContent.slice(0,160), box:{x:Math.round(r.x),y:Math.round(r.y),w:Math.round(r.width),h:Math.round(r.height)}}}""")
        p.wait_for_timeout(250)
        p.evaluate("()=>{const b=document.querySelector('[data-nm-detail]');if(b)b.scrollIntoView({block:'center'})}")
        p.wait_for_timeout(200)
        p.screenshot(path='/downloads/nandcell-%s.png' % lang)
        print('==', lang, 'sticky', sticky, '| cell', cell)
        ctx.close()
    b.close()
