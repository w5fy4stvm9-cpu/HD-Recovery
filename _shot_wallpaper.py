"""The device card with a wallpaper on it, and without one, in Arabic and Russian."""
import base64, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image, ImageDraw
import app as A, core as c
from app import ui_html

# A wallpaper that is obviously a picture and not a flat colour: bands and a diagonal.
img = Image.new('RGB', (600, 700))
d = ImageDraw.Draw(img)
for y in range(700):
    d.line([(0, y), (600, y)], fill=(20 + y // 6, 60 + y // 10, 120 + y // 8))
d.ellipse([120, 200, 480, 560], fill=(240, 170, 60))
d.rectangle([0, 620, 600, 700], fill=(10, 12, 24))
img.save('/tmp/wallpaper-fixture.png')

tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
(tmp.name and Path(tmp.name, 'wallpaper-fixture.png').write_bytes(Path('/tmp/wallpaper-fixture.png').read_bytes()))
studio = A.Studio(); state = studio.state(0)
state['ready'] = True; state['engine_ready'] = True
state['watch'] = {'mode': 'booted'}
state['device'] = {'name': 'iPhone', 'product': 'iPhone13,2', 'board': 'd53gAP'}

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    for lang in ('ar', 'ru'):
        for with_wall in (True, False):
            ctx = b.new_context(viewport={'width': 1366, 'height': 768}, device_scale_factor=2, bypass_csp=True)
            p = ctx.new_page()
            answer = ({'state': 'ok', 'file': 'wallpaper-fixture.png', 'bytes': 12345} if with_wall
                      else {'state': 'none'})
            page_file = Path(tmp.name, 'ui-%s-a.html' % lang)
            page_file.write_text(ui_html(), encoding='utf-8')
            p.goto(page_file.as_uri())
            p.evaluate("""(answer)=>{
              window.pywebview={api:new Proxy({},{get:(t,k)=>{
                if(k==='state')return ()=>null;
                if(k==='wallpaper_card')return ()=>Promise.resolve(answer);
                return ()=>Promise.resolve(null)}})};
              window.dispatchEvent(new Event('pywebviewready'))}""", answer)
            p.wait_for_timeout(300)
            p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
            p.evaluate("(t)=>{document.documentElement.dataset.theme=t}", 'violet')
            p.evaluate("(c)=>setLanguage(c)", lang)
            p.evaluate("(s)=>render(s)", state)
            p.wait_for_timeout(200)
            p.evaluate("()=>page('dashboard')"); p.wait_for_timeout(400)
            out = '/downloads/wallpaper-%s-%s.png' % (lang, 'on' if with_wall else 'off')
            p.screenshot(path=out)
            print('==', lang, with_wall, p.evaluate("""()=>{const b=document.querySelector('[data-phone-art]');
              const i=b.querySelector('img');
              return {state:b.dataset.state, src:i?i.getAttribute('src'):null,
                      loaded:i?i.complete&&i.naturalWidth>0:null,
                      nat:i?[i.naturalWidth,i.naturalHeight]:null,
                      box:(()=>{const r=b.getBoundingClientRect();return [Math.round(r.width),Math.round(r.height)]})()}}"""))
            ctx.close()
    b.close()
