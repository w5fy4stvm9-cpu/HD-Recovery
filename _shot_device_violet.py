"""The device page itself in the third theme: the card he opens in front of a customer."""
from playwright.sync_api import sync_playwright
from app import ui_html
import extensions as x
import _page_fixture as fx

FIELDS = dict(fx.FIELDS, password_protected='false', eid='', seid='',
              iccid='89012604123456789012', iccid2='89012604123456789999',
              meid='35304511159786', network='602-01',
              carrier_lock='Заблокирован: телефон не принимает эту сим-карту')
STATE = {'device': {'name': 'iPhone', 'product': 'iPhone13,2', 'board': 'd53gAP'},
         'device_details': {'state': 'ok', 'message': '',
                            'udid': 'd1a6370eb3de48d687eaca244846923d88620000',
                            'fields': FIELDS, 'closed': dict(x.CLOSED_FIELDS),
                            'model_name': 'iPhone 12'}}
SHOW = ("Array.from(document.querySelectorAll('.page')).forEach(e=>{e.hidden=(e.dataset.view!=='device')});"
        "document.querySelector('[data-details-panel]').hidden=false;")

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    for lang in ('ar', 'en'):
        ctx = b.new_context(viewport={'width': 1500, 'height': 1150}, device_scale_factor=2, bypass_csp=True)
        p = ctx.new_page()
        p.set_content(ui_html())
        p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
        p.wait_for_timeout(200)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(t)=>{document.documentElement.dataset.theme=t}", 'violet')
        p.evaluate("(c)=>setLanguage(c)", lang)
        p.evaluate(SHOW)
        p.evaluate("(s)=>{renderIdentity(s);renderDetailsPanel(s)}", STATE)
        p.wait_for_timeout(250)
        p.evaluate("()=>{document.documentElement.style.height='auto';document.body.style.height='auto';"
                   "document.body.style.overflow='visible';const m=document.querySelector('.main');"
                   "if(m){m.style.overflow='visible';m.style.height='auto'}}")
        p.wait_for_timeout(150)
        out = '/downloads/device-violet-%s.png' % lang
        p.screenshot(path=out, full_page=True)
        print(out, p.evaluate("()=>({theme:document.documentElement.dataset.theme,"
                              "bg:getComputedStyle(document.body).backgroundColor,"
                              "rows:document.querySelectorAll('[data-details-body] .idrow').length})"))
        ctx.close()
    b.close()
