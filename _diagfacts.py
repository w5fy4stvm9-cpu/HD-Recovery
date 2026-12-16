from playwright.sync_api import sync_playwright
import app as A, devicefacts, types
from app import ui_html
s=A.Studio()
s._facts={'state':'ok', **devicefacts.facts(identity={'ProductType':'iPhone10,3','ActivationState':'Activated'},
    battery_fields={'level':43,'cycle_count':812,'design_capacity':2716,'full_charge_capacity':2310,'voltage':3812,'amperage':180},
    storage_free=500_000_000, storage_total=64_000_000_000)}
s._device=types.SimpleNamespace(name='iPhone10,3',product='iPhone10,3',board='d22ap')
st=s.state()
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1920,'height':1400},bypass_csp=True); p=ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(150); p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(l)=>{setLanguage(l)}",'ar')
    p.evaluate("()=>{page('device')}"); p.evaluate("(s)=>{render(s)}",st); p.wait_for_timeout(200)
    print(p.evaluate("""()=>{const r=document.querySelector('[data-facts]');let out=[];let e=r;while(e&&e!==document.documentElement){const cs=getComputedStyle(e);out.push([e.tagName+'.'+(e.className||''),e.hidden,cs.display,cs.visibility,Math.round(e.getBoundingClientRect().width)]);e=e.parentElement}return out.slice(0,8)}"""))
    b.close()
