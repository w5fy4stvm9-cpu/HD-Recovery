"""Battery and storage rows, driven through the app's state and render path."""
from playwright.sync_api import sync_playwright
import app as A
import devicefacts
from app import ui_html


def stage(identity, battery_fields, free, total):
    s = A.Studio()
    s._facts = {'state': 'ok', **devicefacts.facts(identity=identity, battery_fields=battery_fields,
                                                  storage_free=free, storage_total=total)}
    import types
    s._device_details = {'state': 'ok', 'fields': {'name': identity.get('ProductType', ''),
        'product': identity.get('ProductType', ''), 'serial': 'F17XABC12345', 'version': '16.7.2',
        'build': identity.get('BuildVersion', ''), 'activation': identity.get('ActivationState', '')}}
    s._device = types.SimpleNamespace(name=identity.get('ProductType', ''),
                                      product=identity.get('ProductType', ''), board='d22ap')
    return s.state()


CASES = [
    ('facts-low-current', stage(
        {'ProductType': 'iPhone10,3', 'BuildVersion': '20B101', 'ActivationState': 'Activated',
         'PasswordProtected': 'true'},
        {'level': 43, 'cycle_count': 812, 'design_capacity': 2716, 'full_charge_capacity': 2310,
         'voltage': 3812, 'amperage': 180}, 500_000_000, 64_000_000_000)),
    ('facts-bootloop', stage(
        {'ProductType': 'iPhone12,1', 'BuildVersion': '24B156', 'ActivationState': 'Unactivated',
         'PasswordProtected': 'false'},
        {'level': 12, 'cycle_count': 1043, 'design_capacity': 3110, 'full_charge_capacity': 2240,
         'voltage': 3502, 'amperage': -640}, 120_000_000, 64_000_000_000)),
]

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1920, 'height': 1600}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    for name, st in CASES:
        p.set_content(ui_html())
        p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
        p.wait_for_function("()=>typeof setLanguage==='function'&&typeof render==='function'")
        p.wait_for_timeout(150)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(l)=>{setLanguage(l)}", 'ar')
        p.evaluate("(s)=>{render(s)}", st)
        # The card lives on the dashboard, which is where render() leaves the window.
        p.wait_for_timeout(100)
        p.wait_for_timeout(250)
        print('   visible:', p.evaluate("()=>{const r=document.querySelector('[data-facts]');const c=r.closest('.card');return [!!r, r.hidden, c.hidden, getComputedStyle(c).display, document.querySelector('[data-view=device]').hidden]}"))
        p.evaluate("()=>{const r=document.querySelector('[data-facts]');const c=r.closest('.card');c.setAttribute('data-shot','1')}")
        p.evaluate("()=>{document.querySelector('[data-shot=\"1\"]').scrollIntoView({block:'center'})}")
        p.wait_for_timeout(150)
        p.locator('[data-shot="1"]').screenshot(path='/downloads/%s.png' % name)
        print('   box:', p.evaluate("()=>{const r=document.querySelector('[data-shot=\"1\"]').getBoundingClientRect();return [Math.round(r.width),Math.round(r.height)]}"))
    b.close()
