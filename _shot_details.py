"""Render the device details page with the About-screen rows, for the screenshot in the report.

The values are the ones Hamedo's own phone reported where he sent them (IMEI, modem firmware,
carrier Bell 73.0, network 602-01) and a sample ICCID/serial where he did not, so the rows can be
read next to his About screen. Nothing here touches a device.
"""
from playwright.sync_api import sync_playwright
from app import ui_html
import extensions as x
import i18n

FIELDS = {
    'name': 'iPhone', 'product': 'iPhone13,2', 'version': '27.2', 'build': '24B119',
    'serial': 'F17ABCDEFGHI', 'ecid': '8255219204468000', 'model_number': 'MGGM3',
    'region': 'en_EG', 'wifi': 'FC:66:CF:18:66:B7', 'bluetooth': 'C4:61:8B:34:00:00',
    'imei': '353045111597868', 'imei2': '353045111599999', 'baseband': '8.10.01',
    'activation': 'Activated', 'sim1': 'physical', 'sim2': 'esim',
    'timezone': 'Africa/Cairo', 'cpu': 'arm64', 'hardware': 'D53gAP',
    'password_protected': 'false', 'storage_total': '64000000000',
    'storage_free': '1060000000', 'battery': '82',
    # The rows this change adds, as ideviceinfo answers them.
    'iccid': '89012604123456789012', 'iccid2': '89012604123456789999', 'meid': '353045111597868',
    'network': '602-01', 'carrier': 'Bell 73.0', 'carrier_id': 'com.apple.Bell',
    'sim_status': 'Заблокирована оператором',
    'sim_status_code': 'kCTSIMSupportSIMStatusOperatorLocked',
    'carrier_lock': 'Заблокирован: телефон не принимает эту сим-карту',
}


def state():
    return {'device': {'name': 'iPhone', 'product': 'iPhone13,2', 'board': 'd53gAP'},
            'device_details': {'state': 'ok', 'message': '', 'udid': 'd1a6370eb3de48d687eaca244846923d88620000',
                               'fields': dict(FIELDS), 'closed': dict(x.CLOSED_FIELDS),
                               'model_name': 'iPhone 12'}}


SHOW = ("Array.from(document.querySelectorAll('.page')).forEach(e=>{e.hidden=(e.dataset.view!=='device')});"
        "document.querySelector('[data-details-panel]').hidden=false;")

for code in ('ar', 'ru'):
    i18n.set_language(code)
    for width, height, tag in ((1400, 900, 'wide'), (1050, 720, 'min')):
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, args=['--no-sandbox'],
                                         executable_path='/usr/bin/google-chrome')
            ctx = browser.new_context(viewport={'width': width, 'height': height},
                                      device_scale_factor=2, bypass_csp=True)
            page = ctx.new_page()
            page.set_content(ui_html())
            page.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
            page.wait_for_timeout(200)
            page.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
            page.evaluate("(c)=>{setLanguage(c)}", code)
            page.evaluate(SHOW)
            page.evaluate("(s)=>{renderIdentity(s);renderDetailsPanel(s)}", state())
            page.wait_for_timeout(250)
            over = page.evaluate("()=>{const bad=[];for(const el of document.querySelectorAll('[data-details-panel] *'))"
                                 "{const r=el.getBoundingClientRect();if(r.width>0&&r.right>window.innerWidth+1)"
                                 "bad.push((el.className||el.tagName)+':'+Math.round(r.right))}return bad.slice(0,5)}")
            rows = page.evaluate("()=>Array.from(document.querySelectorAll('[data-details-body] .idrow'))"
                                 ".map(f=>f.innerText.replace(/\\s+/g,' ').trim())")
            print(code, tag, 'overflow:', over)
            for row in rows:
                print('   ', row)
            page.locator('[data-details-panel]').screenshot(path='/downloads/details-%s-%s.png' % (code, tag))
            browser.close()
