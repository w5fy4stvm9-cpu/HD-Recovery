from playwright.sync_api import sync_playwright
from app import ui_html
import app as A

CYR = ("()=>{const out=[];const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;"
       "while(n=w.nextNode()){const t=n.textContent.trim();if(/[А-Яа-яЁё]/.test(t)){const el=n.parentElement;"
       "if(el&&el.offsetParent!==null)out.push(t.slice(0,40))}}return out}")
TEXT = "()=>{const c=document.querySelector('.iboot-card');return c?c.innerText.replace(/\\s+/g,' ').trim():''}"

REPLY = {'sent': 'getenv boot-args', 'mode': 'recovery', 'outcome': 'reply', 'reason': '',
         'reply': 'boot-args = -v keepsyms=1\n', 'drain_ms': 700, 'breq': False, 'limit': 256, 'exit': 0}
EMPTY = {'sent': 'bgcolor 0 0 0', 'mode': 'recovery', 'outcome': 'no_reply', 'reason': '',
         'reply': '', 'drain_ms': 700, 'breq': False, 'limit': 256, 'exit': 0}


def stage(mode, history=(), last=None, block=None):
    s = A.Studio()
    s._watch = {'mode': mode}
    s._iboot_history = list(history)
    s._iboot_block = block
    st = s.state()
    return st


with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1500}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null,backup_types:async()=>[],iboot_send:async()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(200)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")

    def shot(mode, history, last, name, lang='ru'):
        p.evaluate("(l)=>{setLanguage(l)}", lang)
        p.evaluate("()=>{page('boot')}")
        p.evaluate("(v)=>{window.__ibootLast=v}", last)
        p.evaluate("(s)=>{render(s)}", stage(mode, history, block=(last or {}).get('block')))
        p.evaluate("()=>{document.querySelectorAll('[data-console]').forEach(e=>e.replaceChildren())}")
        p.wait_for_timeout(200)
        p.locator('.iboot-card').screenshot(path='/downloads/%s.png' % name)
        print(name, '|', p.evaluate(TEXT)[:220])

    shot('absent', [], None, 'iboot-not-connected')
    shot('booted', [], None, 'iboot-normal')
    shot('dfu', [], None, 'iboot-dfu')
    shot('recovery', [REPLY], None, 'iboot-reply')
    shot('recovery', [EMPTY], None, 'iboot-empty')
    shot('recovery', [], {'sent': 'bgcolor', 'mode': 'recovery', 'outcome': 'blocked', 'reason': 'kis_mode', 'reply': '', 'block': {'reason': 'kis_mode', 'mode': 'recovery'}}, 'iboot-kis')
    print('cyrillic sample:', len(p.evaluate(CYR)))
    b.close()
