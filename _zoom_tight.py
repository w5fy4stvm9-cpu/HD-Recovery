"""Tight 6x crop of the two activation values, stacked, from the real card render."""
from playwright.sync_api import sync_playwright
from PIL import Image
import app as A, devicefacts, types
from app import ui_html

def stage(identity, bf, free, total):
    s = A.Studio()
    s._facts = {'state': 'ok', **devicefacts.facts(identity=identity, battery_fields=bf,
                                                  storage_free=free, storage_total=total)}
    s._device_details = {'state': 'ok', 'fields': {'name': identity.get('ProductType',''),
        'product': identity.get('ProductType',''), 'serial': 'F17XABC12345', 'version': '16.7.2',
        'build': identity.get('BuildVersion',''), 'activation': identity.get('ActivationState','')}}
    s._device = types.SimpleNamespace(name=identity.get('ProductType',''), product=identity.get('ProductType',''), board='d22ap')
    return s.state()

CASES = [
    ('Activated', stage({'ProductType':'iPhone10,3','BuildVersion':'20B101','ActivationState':'Activated','PasswordProtected':'true'},
        {'level':43,'cycle_count':812,'design_capacity':2716,'full_charge_capacity':2310,'voltage':3812,'amperage':180},500_000_000,64_000_000_000)),
    ('Unactivated', stage({'ProductType':'iPhone12,1','BuildVersion':'24B156','ActivationState':'Unactivated','PasswordProtected':'false'},
        {'level':12,'cycle_count':1043,'design_capacity':3110,'full_charge_capacity':2240,'voltage':3502,'amperage':-640},120_000_000,64_000_000_000)),
]
crops=[]
with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width':1920,'height':1600}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    for name, st in CASES:
        p.set_content(ui_html())
        p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
        p.wait_for_function("()=>typeof setLanguage==='function'&&typeof render==='function'")
        p.wait_for_timeout(150)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(l)=>{setLanguage(l)}",'ar'); p.evaluate("(s)=>{render(s)}",st)
        p.wait_for_timeout(250)
        r = p.evaluate("""()=>{
          let hit=null;
          document.querySelectorAll('[data-facts] *').forEach(el=>{
            if(el.children.length) return;
            const t=(el.textContent||'').trim();
            if(t==='متفعل'||t==='مش متفعل'){
              const rg=document.createRange();rg.selectNodeContents(el);
              const b=rg.getBoundingClientRect();hit={t:t,x:b.x,y:b.y,w:b.width,h:b.height,size:getComputedStyle(el).fontSize};
            }});
          return hit;}""")
        print(name, r)
        p.screenshot(path='/tmp/full-%s.png'%name)
        im=Image.open('/tmp/full-%s.png'%name); pad=5
        box=(int((r['x']-pad)*2),int((r['y']-pad)*2),int((r['x']+r['w']+pad)*2),int((r['y']+r['h']+pad)*2))
        c=im.crop(box); c=c.resize((c.width*6,c.height*6),Image.LANCZOS); crops.append((r['t'],c)); print(' crop',c.size)
    W=max(c.width for _,c in crops); H=sum(c.height for _,c in crops)+14*len(crops)
    out=Image.new('RGB',(W+28,H),(30,23,57)); y=8
    for _,c in crops: out.paste(c,(14,y)); y+=c.height+14
    out.save('/downloads/zoom-after.png'); print('saved /downloads/zoom-after.png',out.size)
    b.close()
