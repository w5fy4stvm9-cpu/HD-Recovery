"""What the panic page shows for a real .ips, before and after the reader fix."""
import sys, types
from playwright.sync_api import sync_playwright
import app as A
from app import ui_html

PATH = '/downloads/panic-full-2026-10-11-032433.0002-b4fa4618.ips'
TAG = sys.argv[1] if len(sys.argv) > 1 else 'before'

s = A.Studio.__new__(A.Studio)
s._panic_reader = s._panic_read(path=PATH)
print('reader state:', repr(s._panic_reader.get('state')), 'kexts:', len(s._panic_reader.get('kexts') or []))

class Fake:
    _language = 'ru'
    def state(self): return {'panic_reader': {k: v for k, v in s._panic_reader.items() if k != 'raw'},
                             'language': 'ru', 'lines': [], 'seq': 0, 'tools': {}, 'logs': [],
                             'paths': {}, 'device': None, 'version': '1.20.0'}
st = Fake().state()

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1920, 'height': 1600}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_function("()=>typeof render==='function'")
    p.wait_for_timeout(200)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(l)=>{setLanguage(l)}", 'ru')
    p.evaluate("(s)=>{render(s)}", st)
    p.evaluate("()=>{page('panic')}")
    p.wait_for_timeout(300)
    print('reader text:', p.evaluate("()=>{const b=document.querySelector('[data-panic-reader]');return b?b.innerText.slice(0,300):'NO BOX'}"))
    p.evaluate("()=>{const b=document.querySelector('[data-panic-reader]');b.closest('.card').setAttribute('data-shot','1')}")
    p.wait_for_timeout(100)
    p.locator('[data-shot="1"]').screenshot(path='/downloads/realpanic-%s.png' % TAG)
    b.close()
