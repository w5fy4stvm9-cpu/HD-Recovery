import hashlib, io, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from app import ui_html
import app as A
import core as c
import selfupdate

CYR = ("()=>{const out=[];const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;"
       "while(n=w.nextNode()){const t=n.textContent.trim();if(/[А-Яа-яЁё]/.test(t)){const el=n.parentElement;"
       "if(el&&el.offsetParent!==null)out.push(t.slice(0,40))}}return out}")
UPD = "()=>{const c=document.querySelector('[data-view=updates] .card.big');return c?c.innerText.replace(/\\s+/g,' ').slice(0,320):''}"
PAN = "()=>{const c=document.querySelector('[data-view=panic]');return c?c.innerText.replace(/\\s+/g,' ').slice(0,240):''}"

GOOD = b'MZ staged installer bytes for the render'
SUMS = hashlib.sha256(GOOD).hexdigest() + '  HDRecovery_Setup.exe\n'

tmp = tempfile.TemporaryDirectory()
c.DATA = Path(tmp.name)

def state_with(check, staged=False, saved=0):
    import shutil
    shutil.rmtree(Path(tmp.name) / 'update', ignore_errors=True)
    s = A.Studio()
    s._tools['updates'] = check
    if staged:
        selfupdate.stage(c.DATA, 'v1.20.0', sums_reader=lambda t: (SUMS, 'primary'),
                         spool=lambda url, limit: (io.BytesIO(GOOD), hashlib.sha256(GOOD).hexdigest(), len(GOOD)))
    for i in range(saved):
        p = Path(tmp.name) / ('panic-report-%d.txt' % (i + 1))
        p.write_text('report', encoding='utf-8')
        s._record_panic_saved(p, 'report')
    return s.state()

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1700}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null,backup_types:async()=>[],update_stage:async()=>null,update_install:async()=>null,update_cancel:async()=>null,panic_clear:async()=>({ok:true,removed:2})}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(200)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")

    def shot(view, st, name, lang='ru'):
        p.evaluate("(l)=>{setLanguage(l)}", lang)
        p.evaluate("(v)=>{page(v)}", view)
        p.evaluate("(s)=>{render(s)}", st)
        p.evaluate("()=>{document.querySelectorAll('[data-console]').forEach(e=>e.replaceChildren())}")
        p.wait_for_timeout(200)
        if view == 'panic':
            p.evaluate("()=>{const b=document.querySelector('[data-panic-clear]');const c=b&&b.closest('.card');if(c)c.id='panic-target'}")
            p.locator('#panic-target').screenshot(path='/downloads/%s.png' % name)
        else:
            p.locator('[data-view=%s] .card.big' % view).first.screenshot(path='/downloads/%s.png' % name)
        return p.evaluate(UPD if view == 'updates' else PAN)

    print('BEFORE |', shot('updates', state_with({'newer': True, 'latest': 'v1.20.0', 'verified': True, 'signed_by': 'primary', 'status': 'update_available', 'page': 'https://github.com/w5fy4stvm9-cpu/HD-Recovery/releases/tag/v1.20.0'}), 'update-before'))
    print('STAGED |', shot('updates', state_with({'newer': True, 'latest': 'v1.20.0', 'verified': True, 'signed_by': 'primary', 'status': 'update_available'}, staged=True), 'update-staged'))
    print('UNVERIFIED |', shot('updates', state_with({'newer': True, 'latest': 'v1.20.0', 'verified': False, 'status': 'unverified_release', 'note': 'not verified'}), 'update-unverified'))
    print('NONE |', shot('updates', state_with({'newer': False, 'latest': 'v1.19.0', 'current': '1.19.0', 'verified': True, 'status': 'up_to_date'}), 'update-none'))
    print('PANIC |', shot('panic', state_with({'newer': False, 'current': '1.19.0', 'status': 'up_to_date'}, saved=2), 'panic-saved'))
    print('cyrillic:', len(p.evaluate(CYR)))
    b.close()
