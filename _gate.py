"""The 1.26.0 gate: every page opens by click, and every page with a list exercises its controls."""
import re, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c
from app import ui_html

tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
st = A.Studio(); s = st.state(0)
ROWS=[{'version':'18.3','build':'22D63','signed':True,'size_text':'7.6 GB'},
      {'version':'17.7','build':'21H16','signed':False,'size_text':'7.1 GB'}]
s.update({'ready': True, 'engine_ready': True, 'busy': False,
          'device': {'name': 'iPhone', 'product': 'iPhone12,1', 'board': 'N104AP'},
          'watch': {'mode': 'booted'},
          'device_details': {'state': 'ok', 'message': '', 'mode': 'booted', 'at': '2026-12-30T07:52:56',
                             'fields': {'product': 'iPhone12,1', 'serial': 'DNPD2620F00', 'version': '18.3',
                                        'name': 'iPhone 11', 'imei': '353061100000001', 'region': 'LL/A',
                                        'activation': 'Activated', 'ecid': '1234ABCD', 'battery': '87'},
                             'udid': '00008101-000C51441A40001E', 'model_name': 'iPhone 11',
                             'chip': {'name': 'A13'}, 'battery': {'cycle_count': 214}},
          'tools': {'catalog': ROWS, 'inventory': [{'name': 'iPhone12,1_18.3.ipsw', 'size_text': '7.6 GB'}],
                    'history': [{'when': '2026-12-30', 'what': 'restore', 'result': 'ok'}]},
          'fw_builds_at': '2026-12-30T08:12:00', 'panic_list': [{'name': 'panic-full.ips', 'date': '2026-12-29'}]})
errors=[]; report={}
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path='/usr/bin/google-chrome')
    ctx=b.new_context(viewport={'width':1280,'height':720},bypass_csp=True)
    p=ctx.new_page()
    p.on('pageerror', lambda e: errors.append(str(e)[:200]))
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:new Proxy({},{get:(t,k)=>k==='state'?()=>null:()=>Promise.resolve(null)})};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(250); p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(c)=>setLanguage(c)", 'en'); p.evaluate("(s)=>render(s)", s); p.wait_for_timeout(200)
    nav = p.evaluate("()=>[...document.querySelectorAll('.side [data-page]')].map(b=>b.dataset.page)")
    opened=[]
    for name in nav:
        p.evaluate("(n)=>{const b=[...document.querySelectorAll('.side [data-page]')].find(x=>x.dataset.page===n);b.click()}", name)
        p.wait_for_timeout(120)
        vis = p.evaluate("(n)=>{const sec=document.querySelector('[data-view=\"'+n+'\"]');return !!sec && !sec.hidden}", name)
        opened.append((name, vis))
    # every control on a page that has one, pressed with the page's own inputs
    def press(page, sel):
        p.evaluate("(n)=>page(n)", page); p.wait_for_timeout(100)
        n = p.evaluate("(s)=>{const b=document.querySelector(s);if(!b)return 0;b.click();return 1}", sel)
        p.wait_for_timeout(150)
        return n
    checks = {}
    p.evaluate("()=>page('firmware')"); p.wait_for_timeout(150)
    checks['firmware row select'] = p.evaluate("""()=>{const rows=document.querySelectorAll('.fw-row');if(!rows.length)return 0;
      rows[0].click();return document.querySelectorAll('.fw-row[data-selected]').length}""")
    for page, sel in [('firmware','[data-utility="verify_firmware"]'), ('firmware','[data-utility="resume_ipsw"]'),
                      ('firmware','[data-utility-export="center"]'), ('firmware','[data-fw-download]'),
                      ('device','[data-open-details]'), ('device','[data-open-diag]'),
                      ('panic','[data-panic-copy]'), ('apps','[data-apps-load]'),
                      ('logs','[data-log-check]'), ('backup','[data-browse="backupfolder"]')]:
        checks['%s %s' % (page, sel)] = press(page, sel)
    b.close()
missing=[n for n,v in opened if not v]
print('pages opened by click:', sum(1 for _,v in opened if v), 'of', len(opened))
print('pages that did not open:', missing)
print('controls pressed:', {k:v for k,v in checks.items()})
print('js errors:', errors[:3], 'count', len(errors))
