"""Crop the activation value out of the card at 4x so the glyph can be read as pixels."""
from playwright.sync_api import sync_playwright
from PIL import Image
import app as A
import devicefacts
from app import ui_html
import types

def stage(identity, battery_fields, free, total):
    s = A.Studio()
    s._facts = {'state': 'ok', **devicefacts.facts(identity=identity, battery_fields=battery_fields,
                                                  storage_free=free, storage_total=total)}
    s._device_details = {'state': 'ok', 'fields': {'name': identity.get('ProductType', ''),
        'product': identity.get('ProductType', ''), 'serial': 'F17XABC12345', 'version': '16.7.2',
        'build': identity.get('BuildVersion', ''), 'activation': identity.get('ActivationState', '')}}
    s._device = types.SimpleNamespace(name=identity.get('ProductType', ''),
                                      product=identity.get('ProductType', ''), board='d22ap')
    return s.state()

CASES = [
    ('low', stage({'ProductType': 'iPhone10,3', 'BuildVersion': '20B101', 'ActivationState': 'Activated',
         'PasswordProtected': 'true'},
        {'level': 43, 'cycle_count': 812, 'design_capacity': 2716, 'full_charge_capacity': 2310,
         'voltage': 3812, 'amperage': 180}, 500_000_000, 64_000_000_000)),
    ('bootloop', stage({'ProductType': 'iPhone12,1', 'BuildVersion': '24B156', 'ActivationState': 'Unactivated',
         'PasswordProtected': 'false'},
        {'level': 12, 'cycle_count': 1043, 'design_capacity': 3110, 'full_charge_capacity': 2240,
         'voltage': 3502, 'amperage': -640}, 120_000_000, 64_000_000_000)),
]

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1920, 'height': 1600}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    for name, st in CASES:
        p.set_content(ui_html())
        p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
        p.wait_for_function("()=>typeof setLanguage==='function'&&typeof render==='function'")
        p.wait_for_timeout(150)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(l)=>{setLanguage(l)}", 'ar')
        p.evaluate("(s)=>{render(s)}", st)
        p.wait_for_timeout(250)
        p.evaluate("()=>{const r=document.querySelector('[data-facts]');const c=r.closest('.card');c.setAttribute('data-shot','1')}")
        p.wait_for_timeout(100)
        card = p.locator('[data-shot="1"]')
        card.screenshot(path='/tmp/card-%s.png' % name)
        # The value the technician reads, plus the font the browser actually used for it.
        info = p.evaluate("""()=>{
          const out=[];
          document.querySelectorAll('[data-facts] *').forEach(el=>{
            if(el.children.length) return;
            const t=(el.textContent||'').trim();
            if(/[\\u0600-\\u06FF]/.test(t)) out.push({t:t, rect:el.getBoundingClientRect().toJSON(),
              font:getComputedStyle(el).fontFamily, size:getComputedStyle(el).fontSize});
          });
          const c=document.querySelector('[data-shot="1"]').getBoundingClientRect();
          return {card:{x:c.x,y:c.y}, items:out};
        }""")
        print('==', name)
        for it in info['items']:
            print('  %-22r %s %s' % (it['t'], it['size'], it['font'][:40]))
            if 'متفع' in it['t'] or 'مش' in it['t']:
                print('     codepoints', [hex(ord(ch)) for ch in it['t']])
        # Crop the activation value at 4x.
        im = Image.open('/tmp/card-%s.png' % name)
        for it in info['items']:
            if 'متفع' in it['t'] or it['t'].startswith('مش'):
                r = it['rect']
                x = int((r['x'] - info['card']['x']) * 2); y = int((r['y'] - info['card']['y']) * 2)
                w = int(r['width'] * 2); h = int(r['height'] * 2)
                pad = 8
                crop = im.crop((max(0, x - pad), max(0, y - pad), x + w + pad, y + h + pad))
                big = crop.resize((crop.width * 4, crop.height * 4), Image.LANCZOS)
                out = '/downloads/zoom-%s-%s.png' % (name, it['t'].strip().replace(' ', '_'))
                big.save(out)
                print('     saved', out, big.size)
    b.close()
