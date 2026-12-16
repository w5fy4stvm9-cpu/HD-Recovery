"""Is «متفعّل» legible at the card's size? Render the word at several sizes and stack the crops."""
from playwright.sync_api import sync_playwright
from PIL import Image

WORD = 'متفعّل'        # with shadda, his spelling
PLAIN = 'متفعل'        # same word without the shadda
SIZES = [12, 13, 14, 16]
HTML = """<html><body style="margin:0;background:#1e1739;font-family:'Segoe UI',system-ui,sans-serif;color:#f4efff">
%s
</body></html>"""

def span(text, size):
    return ('<div style="padding:6px 10px"><span id="w%d_%d" style="font-size:%dpx">%s</span></div>'
            % (size, len(text), size, text))

rows = [(s, WORD) for s in SIZES] + [(12, PLAIN)]
body = ''.join(span(t, s) for s, t in rows)

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 900, 'height': 400}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(HTML % body)
    p.wait_for_timeout(200)
    shots = []
    for i, (size, text) in enumerate(rows):
        el = p.locator('span').nth(i)
        # The text's own box, not the padded line box.
        r = p.evaluate("""(i)=>{const el=document.querySelectorAll('span')[i];
          const rg=document.createRange();rg.selectNodeContents(el);
          const b=rg.getBoundingClientRect();return {x:b.x,y:b.y,w:b.width,h:b.height};}""", i)
        p.screenshot(path='/tmp/w%d.png' % i)
        im = Image.open('/tmp/w%d.png' % i)
        pad = 6
        x0 = int((r['x'] - pad) * 2); y0 = int((r['y'] - pad) * 2)
        x1 = int((r['x'] + r['w'] + pad) * 2); y1 = int((r['y'] + r['h'] + pad) * 2)
        crop = im.crop((x0, y0, x1, y1)).resize(((x1 - x0) * 4, (y1 - y0) * 4), Image.LANCZOS)
        shots.append((size, text, crop))
        print(size, text, 'crop', crop.size)
    W = max(s.width for _, _, s in shots)
    H = sum(s.height for _, _, s in shots) + 12 * len(shots)
    out = Image.new('RGB', (W + 24, H), (30, 23, 57))
    y = 6
    for _, _, s in shots:
        out.paste(s, (12, y)); y += s.height + 12
    out.save('/downloads/word-sizes.png')
    print('stacked', out.size, 'order: 12 13 14 16 then 12 without shadda')
    b.close()
