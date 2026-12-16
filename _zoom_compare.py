"""Which mark turns ع into something that reads as غ? Compare the three spellings at 16px."""
from playwright.sync_api import sync_playwright
from PIL import Image

VARIANTS = ['متفعل', 'متفعّل', 'متفغل']   # no shadda / with shadda / with a real ghain
HTML = """<html><body style="margin:0;background:#1e1739;font-family:'Segoe UI',system-ui,sans-serif;color:#f4efff">%s</body></html>"""
body = ''.join('<div style="padding:8px 12px"><span style="font-size:16px">%s</span></div>' % v for v in VARIANTS)

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 900, 'height': 400}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page(); p.set_content(HTML % body); p.wait_for_timeout(200)
    shots = []
    for i, v in enumerate(VARIANTS):
        r = p.evaluate("""(i)=>{const el=document.querySelectorAll('span')[i];
          const rg=document.createRange();rg.selectNodeContents(el);const b=rg.getBoundingClientRect();
          return {x:b.x,y:b.y,w:b.width,h:b.height};}""", i)
        p.screenshot(path='/tmp/c%d.png' % i)
        im = Image.open('/tmp/c%d.png' % i); pad = 6
        box = (int((r['x']-pad)*2), int((r['y']-pad)*2), int((r['x']+r['w']+pad)*2), int((r['y']+r['h']+pad)*2))
        crop = im.crop(box); crop = crop.resize((crop.width*6, crop.height*6), Image.LANCZOS)
        shots.append(crop); print(v, [hex(ord(ch)) for ch in v], crop.size)
    W = max(s.width for s in shots); H = sum(s.height for s in shots) + 12*len(shots)
    out = Image.new('RGB', (W+24, H), (30, 23, 57)); y = 6
    for s in shots: out.paste(s, (12, y)); y += s.height + 12
    out.save('/downloads/word-compare.png'); print('order: no-shadda, shadda, ghain', out.size)
    b.close()
