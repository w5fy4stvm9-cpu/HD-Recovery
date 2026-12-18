"""The battery card, in Arabic and English, through the app's own read path.

No iPhone here: the gauge and the battery domain answer from recorded shapes of what they print."""
import tempfile
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright

import app as A
import batteryrecord
import core as c
import matrix_readings
from app import ui_html

tmp = tempfile.TemporaryDirectory()
c.DATA = Path(tmp.name)
studio = A.Studio()

GAUGE = {'state': 'reported', 'source': 'entry:AppleSmartBattery',
         'answered': ['entry:AppleSmartBattery', 'entry:IOPMPowerSource'],
         'values': {'design_capacity': 3200, 'full_charge_capacity': 2950,
                    'nominal_capacity': 3040, 'cycle_count': 412, 'amperage': -320,
                    'voltage': 3980, 'temperature': 2850, 'battery_serial': 'F8Y1234567AB',
                    'trusted_battery': 0, 'auth_pass': 0,
                    'keys': {'design_capacity': 'DesignCapacity',
                             'full_charge_capacity': 'FullChargeCapacity',
                             'nominal_capacity': 'NominalChargeCapacity',
                             'cycle_count': 'CycleCount', 'amperage': 'InstantAmperage',
                             'voltage': 'Voltage', 'temperature': 'Temperature',
                             'battery_serial': 'Serial', 'trusted_battery': 'TrustedBatteryEnabled'},
                    'sources': {'design_capacity': 'entry:AppleSmartBattery',
                                'full_charge_capacity': 'entry:AppleSmartBattery',
                                'nominal_capacity': 'entry:AppleSmartBattery',
                                'cycle_count': 'entry:AppleSmartBattery',
                                'amperage': 'entry:AppleSmartBattery',
                                'voltage': 'entry:AppleSmartBattery',
                                'temperature': 'entry:IOPMPowerSource',
                                'battery_serial': 'entry:AppleSmartBattery',
                                'trusted_battery': 'entry:AppleSmartBattery'},
                    'temperature_unit': 'celsius_hundredths'},
         'problems': []}

DOMAIN = """BatteryCurrentCapacity: 64
BatteryIsCharging: true
ExternalConnected: true
FullyCharged: false
ExternalChargeCapable: true
"""


def payload():
    with patch.object(matrix_readings, 'read',
                      lambda root: {'disk': '', 'battery': DOMAIN, 'problems': []}), \
            patch('gauge.read', lambda root: GAUGE):
        return studio.battery_record()


with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1200}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null,battery_record:async()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(250)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("()=>{page('diagnostics')}")
    for lang, out in (('ar', '/downloads/battery-record-ar.png'),
                      ('en', '/downloads/battery-record-en.png')):
        p.evaluate("(l)=>{setLanguage(l)}", lang)
        p.evaluate("(r)=>{renderBatteryRecord(r)}", payload())
        p.evaluate("()=>{const c=document.querySelector('[data-battery-fields]');if(c)c.closest('.card').id='bt-target'}")
        p.evaluate("()=>{let n=document.getElementById('bt-target');while(n){n.style.maxHeight='none';n.style.height='auto';n.style.overflow='visible';n=n.parentElement}document.documentElement.style.height='auto';document.body.style.height='auto';document.body.style.overflow='visible'}")
        p.wait_for_timeout(200)
        p.locator('#bt-target').screenshot(path=out)
        print(out, p.evaluate("()=>document.getElementById('bt-target').innerText.replace(/\\s+/g,' ').slice(0,240)"))
    b.close()
