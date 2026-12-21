"""The device details table, in both languages and in all three themes.

The fixture is the phone the details screenshots have always used; nothing here touches a
device. The table is the card a technician reads in front of a customer, so every shot is of
the card itself, at its own height, not of the window around it."""
from playwright.sync_api import sync_playwright
from app import ui_html
import extensions as x
import _page_fixture as fx

FIELDS = dict(fx.FIELDS)
FIELDS.update({'password_protected': 'false', 'eid': '', 'seid': '',
               'iccid': '89012604123456789012', 'iccid2': '89012604123456789999',
               'meid': '35304511159786', 'network': '602-01',
               'carrier_lock': 'Заблокирован: телефон не принимает эту сим-карту'})

STATE = {'device': {'name': 'iPhone', 'product': 'iPhone13,2', 'board': 'd53gAP'},
         'device_details': {'state': 'ok', 'message': '',
                            'udid': 'd1a6370eb3de48d687eaca244846923d88620000',
                            'fields': FIELDS, 'closed': dict(x.CLOSED_FIELDS),
                            'model_name': 'iPhone 12'}}

SHOW = ("Array.from(document.querySelectorAll('.page')).forEach(e=>{e.hidden=(e.dataset.view!=='device')});"
        "document.querySelector('[data-details-panel]').hidden=false;")

SHOTS = [('ar', 'light'), ('ar', 'dark'), ('ar', 'violet'),
         ('en', 'light'), ('en', 'dark'), ('en', 'violet')]

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    for lang, theme in SHOTS:
        ctx = b.new_context(viewport={'width': 1400, 'height': 1000}, device_scale_factor=2, bypass_csp=True)
        p = ctx.new_page()
        p.set_content(ui_html())
        p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
        p.wait_for_timeout(200)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(t)=>{document.documentElement.dataset.theme=t}", theme)
        p.evaluate("(c)=>{setLanguage(c)}", lang)
        p.evaluate(SHOW)
        p.evaluate("(s)=>{renderIdentity(s);renderDetailsPanel(s)}", STATE)
        p.wait_for_timeout(250)
        card = p.locator('[data-details-panel]')
        out = '/downloads/table-%s-%s.png' % (lang, theme)
        card.screenshot(path=out)
        info = p.evaluate("()=>{const t=document.querySelector('[data-details-body] table');"
                          "const rows=document.querySelectorAll('[data-details-body] .idrow').length;"
                          "const cols=document.querySelectorAll('[data-details-body] th').length;"
                          "const sc=document.querySelector('[data-details-body] .idscroll');"
                          "const cells=Array.from(document.querySelectorAll('[data-details-body] td')).map(td=>td.dataset.col+':'+td.querySelectorAll('.idrow').length);"
                          "const panel=document.querySelector('[data-details-panel]');const card=panel.querySelector('.card');"
                          "return {cols:cols,rows:rows,panel:Math.round(panel.getBoundingClientRect().width),card:card?Math.round(card.getBoundingClientRect().width):null,body:Math.round(document.querySelector('[data-details-body]').getBoundingClientRect().width),scroll:sc?sc.scrollWidth+'>'+sc.clientWidth:'none',cells:cells,"
                          "firstTh:(document.querySelector('[data-details-body] th')||{}).textContent}}")
        print(out, info)
        ctx.close()
    b.close()
