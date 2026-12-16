from playwright.sync_api import sync_playwright
import app as A, devicefacts, types
from app import ui_html
s=A.Studio()
s._facts={'state':'ok', **devicefacts.facts(identity={'ProductType':'iPhone10,3','ActivationState':'Activated'},
    battery_fields={'level':43,'cycle_count':812,'design_capacity':2716,'full_charge_capacity':2310,'voltage':3812,'amperage':180},
    storage_free=500_000_000, storage_total=64_000_000_000)}
s._device=types.SimpleNamespace(name='iPhone10,3',product='iPhone10,3',board='d22ap')
st=s.state()
Q="()=>{const secs=[...document.querySelectorAll('[data-view]')].map(e=>[e.dataset.view,e.hidden]);const r=document.querySelector('[data-facts]');const b=r.getBoundingClientRect();return {secs:secs.filter(x=>!x[1]),facts:[Math.round(b.width),Math.round(b.height)],head:document.getElementById('heading').textContent}}"
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1920,'height':1400},bypass_csp=True); p=ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(150); p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(s)=>{render(s)}",st); p.wait_for_timeout(150)
    print('after render ', p.evaluate(Q))
    p.evaluate("()=>{page('device')}"); p.wait_for_timeout(100)
    print('after page() ', p.evaluate(Q))
    p.click('[data-page="device"]'); p.wait_for_timeout(150)
    print('after click  ', p.evaluate(Q))
    b.close()
