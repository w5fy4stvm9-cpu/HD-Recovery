"""Every page in Arabic, scanned for Cyrillic that reached the screen."""
import re, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c
from app import ui_html

PAGES = ['dashboard','device','devicefull','nand','mid','firmware','logs','recovery','ramdisk','arduino',
         'purple','syscfg','settings','diagnostics','panic','errors','boot','console','apps','backup',
         'parts','history','updates','standard','bench','applediag','forensics','files','records']
CYR = re.compile(r'[\u0400-\u04FF]')
ALLOW = re.compile(r'^(HD Recovery|iBoot.*|iOS.*)$')
tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
st = A.Studio(); base = st.state(0)
base.update({'ready': True, 'engine_ready': True, 'busy': False,
             'device': {'name': 'iPhone', 'product': 'iPhone12,1', 'board': 'N104AP'},
             'watch': {'mode': 'booted'},
             'device_details': {'state': 'ok', 'message': '', 'mode': 'booted', 'at': '2026-12-30T07:52:56',
                'fields': {'product': 'iPhone12,1', 'serial': 'DNPD2620F00', 'version': '18.3', 'name': 'iPhone 11',
                           'imei': '353061100000001', 'region': 'LL/A', 'activation': 'Activated', 'ecid': '1234ABCD',
                           'battery': '87', 'storage_total': '64000000000', 'storage_free': '21000000000'},
                'udid': '00008101-000C51441A40001E', 'model_name': 'iPhone 11', 'chip': {'name': 'A13'},
                'battery': {'cycle_count': 214, 'design_capacity': 3110}},
             'recovery': {'state': 'ok', 'fields': {'CPID': '0x8030', 'BDID': '0x0E', 'ECID': '1234ABCD', 'SRTG': '[iBoot-1]'}},
             'tools': {'catalog': [{'version': '18.3', 'build': '22D63', 'signed': True, 'size_text': '7.6 GB'}],
                       'inventory': [{'name': 'iPhone12,1_18.3.ipsw', 'size_text': '7.6 GB'}],
                       'verify_firmware': {'version': '18.3', 'build': '22D63', 'signing': {'signed': True, 'status': 'ok', 'message': 'OK', 'checked_at': '08:00'},
                                            'status': 'Хеш файла и строка каталога проверены.'},
                       'resume_ipsw': {'file': 'iPhone12,1_18.3.ipsw', 'status': 'Verified'},
                       'history': [{'when': '2026-12-30', 'what': 'restore', 'result': 'ok'}],
                       'panic': {'state': 'ok', 'format': 'iboot', 'iboot': {'identifiers': {'SRNM': 'DNPD2620F00'}}}},
             'panic_list': [{'name': 'panic-full.ips', 'date': '2026-12-29'}],
             'lines': [{'id': 1, 'level': 'warn', 'key': 'Требуется проверка', 'fields': {}, 'text': 'Требуется проверка'}]})
found = {}
with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1280, 'height': 720}, bypass_csp=True)
    p = ctx.new_page(); p.set_content(ui_html())
    p.evaluate("window.pywebview={api:new Proxy({},{get:(t,k)=>k==='state'?()=>null:()=>Promise.resolve(null)})};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(250)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(c)=>setLanguage(c)", 'ar')
    p.evaluate("(s)=>render(s)", base); p.wait_for_timeout(200)
    for name in PAGES:
        p.evaluate("(n)=>page(n)", name); p.wait_for_timeout(120)
        txt = p.evaluate("()=>{const m=document.querySelector('.main');return m?m.innerText:''}")
        hits = [ln.strip() for ln in txt.split('\n') if CYR.search(ln) and not ALLOW.match(ln.strip())]
        if hits: found[name] = hits[:6]
    b.close()
print('pages with Cyrillic:', len(found))
for k, v in found.items():
    print('==', k)
    for line in v: print('   ', line[:160])
