"""The diagnostics matrix card rendered through the app's own page, in Arabic, as pixels."""
from playwright.sync_api import sync_playwright
from app import ui_html
import diagnostics_matrix as dm
from PIL import Image

def split(path, out_prefix, parts):
    im = Image.open(path)
    w, h = im.size
    step = (h + parts - 1) // parts
    for i in range(parts):
        im.crop((0, i * step, w, min(h, (i + 1) * step))).save('%s-p%d.png' % (out_prefix, i + 1))

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1200}, device_scale_factor=2, bypass_csp=True)
    for name, mode, parts in (('matrix-unknown', '', 2), ('matrix-u', 'U', 2)):
        p = ctx.new_page()
        p.set_content(ui_html())
        p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
        p.wait_for_timeout(200)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(l)=>{setLanguage(l)}", 'ar')
        p.evaluate("(v)=>{page(v)}", 'diagnostics')
        payload = dm.view(mode)
        p.evaluate("(r)=>{renderMatrix(r)}", payload)
        p.evaluate("()=>{const c=document.querySelector('[data-matrix]');if(c)c.closest('.card').id='mx-target'}")
        # The app's own page scrolls inside a fixed-height shell; unclip it here so the whole card
        # can be photographed. Harness-only styling, never app code.
        p.evaluate("()=>{let n=document.getElementById('mx-target');while(n){n.style.maxHeight='none';n.style.height='auto';n.style.overflow='visible';n=n.parentElement}document.documentElement.style.height='auto';document.body.style.height='auto';document.body.style.overflow='visible'}")
        p.wait_for_timeout(250)
        box = p.evaluate("()=>{const r=document.getElementById('mx-target').getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height,doc:document.documentElement.scrollHeight}}")
        full = '/downloads/%s-full.png' % name
        p.screenshot(path=full, full_page=True)
        im = Image.open(full)
        scale = im.size[0] / 1400.0
        crop = im.crop((0, int(box['y'] * scale), im.size[0], int((box['y'] + box['h']) * scale)))
        crop.save('/downloads/%s.png' % name)
        split('/downloads/%s.png' % name, '/downloads/%s' % name, parts)
        print(name, '| mode', repr(mode), '| box', {k: round(v) for k, v in box.items()}, '| card px', crop.size)
        print('  diagnostics page cards:', p.evaluate("()=>document.querySelectorAll('[data-view=diagnostics] .card').length"),
              '| restore-error headings:', p.evaluate("()=>[...document.querySelectorAll('[data-view=diagnostics] h2')].filter(h=>h.textContent.includes('ошибок восстановления')).length"))
        print('  counts', {k: sum(c['counts'].get(k, 0) for c in payload['cards']) for k in ('measured', 'caveat', 'cannot', 'not-measurable', 'unknown-mode')})
        p.close()
    b.close()
