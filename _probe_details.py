"""Dump every row the device pages paint, so a raw literal cannot hide behind a translation."""
import json, re
from playwright.sync_api import sync_playwright
from app import ui_html
import details, i18n, extensions as x
import _page_fixture as fx

BAD = re.compile(r'(?<![\w-])(true|false|True|False|None|null|NULL|undefined|NaN)(?![\w-])|\[\]|\{\}')

state = {
    'device': {'name': 'iPhone', 'product': 'iPhone13,2', 'board': 'd53gAP'},
    'device_details': {'state': 'ok', 'message': '', 'udid': 'd1a6370eb3de48d687eaca244846923d88620000',
                       'fields': dict(fx.FIELDS, password_protected='false'),
                       'closed': dict(x.CLOSED_FIELDS), 'model_name': 'iPhone 12'},
}
full = details.build(fields=fx.FIELDS, model_name='iPhone 12', chip='A14', battery=fx.BATTERY,
                     parts=fx.PARTS, udid='d1a6370eb3de48d687eaca244846923d88620000',
                     nodes=fx.NODES, mdm=fx.MDM, egypt={'status': 'registered'})

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1000}, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(200)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("(c)=>setLanguage(c)", 'ar')
    p.evaluate("(s)=>{renderIdentity(s);renderDetailsPanel(s)}", state)
    p.evaluate("(f)=>{renderDetailsPage(f)}", full)
    p.wait_for_timeout(300)
    for sel, name in (('[data-details-body]', 'compact device card'),
                      ('[data-view=devicefull]', 'details page groups')):
        rows = p.evaluate("(s)=>Array.from(document.querySelectorAll(s+' .idrow, '+s+' .fact')).map(e=>[e.querySelector('.idk,.fact-k')?.textContent||'',(e.querySelector('.idv,.fact-v')||e).textContent])", sel)
        print('==', name, len(rows), 'rows')
        for label, value in rows:
            flag = ' <<< RAW' if BAD.search(str(value)) else ''
            print('   %-32s %s%s' % (label[:32], value, flag))
    ctx.close(); b.close()
