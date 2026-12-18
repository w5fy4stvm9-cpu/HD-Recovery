"""The radios card, in Arabic, through the app's own read path.

No iPhone here, so lockdown and the relay answer from recorded text of the shape they print: the
keys this card reads, and a Wi-Fi group plist."""
import tempfile
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright

import app as A
import core as c
import radiosrecord
from app import ui_html

tmp = tempfile.TemporaryDirectory()
c.DATA = Path(tmp.name)
studio = A.Studio()

CELLULAR = """DeviceName: bench phone
ProductType: iPhone14,2
SerialNumber: F17ABCDEFGHI
WiFiAddress: 3c:2e:ff:11:22:33
BluetoothAddress: 3c:2e:ff:11:22:34
BasebandVersion: 3.60.02
BasebandStatus: BBInfoAvailable
BasebandSerialNumber: 1234567890
BasebandChipID: 50736
SIMStatus: kCTSIMSupportSIMStatusReady
IntegratedCircuitCardIdentity: 8921012345678901234
InternationalMobileEquipmentIdentity: 356789012345678
"""
WIFI_ONLY = """DeviceName: bench pad
ProductType: iPhone14,4
WiFiAddress: 3c:2e:ff:aa:bb:cc
NoTelephonyCapabilty: true
"""
WIFI_PLIST = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Interface</key><dict><key>SSID</key><string>bench-net</string><key>RSSI</key><integer>-52</integer>
<key>Driver</key><string>AppleBCMWLAN</string></dict></dict></plist>
"""


def payload(text):
    with patch.object(radiosrecord, 'info', lambda root: {'rc': 0, 'text': text}), \
            patch.object(radiosrecord, 'wifi_group', lambda root: {'rc': 0, 'text': WIFI_PLIST}):
        return studio.radios_record()


cases = [('ar', payload(CELLULAR), '/downloads/radios-record-ar.png'),
         ('ar', payload(WIFI_ONLY), '/downloads/radios-wifionly-ar.png'),
         ('en', payload(CELLULAR), '/downloads/radios-record-en.png')]

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1000}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null,radios_record:async()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(250)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("()=>{page('diagnostics')}")
    for lang, data, out in cases:
        p.evaluate("(l)=>{setLanguage(l)}", lang)
        p.evaluate("(r)=>{renderRadiosRecord(r)}", data)
        p.evaluate("()=>{const c=document.querySelector('[data-radios-fields]');if(c)c.closest('.card').id='rd-target'}")
        p.evaluate("()=>{let n=document.getElementById('rd-target');while(n){n.style.maxHeight='none';n.style.height='auto';n.style.overflow='visible';n=n.parentElement}document.documentElement.style.height='auto';document.body.style.height='auto';document.body.style.overflow='visible'}")
        p.wait_for_timeout(200)
        p.locator('#rd-target').screenshot(path=out)
        print(out, 'text:', p.evaluate("()=>document.getElementById('rd-target').innerText.replace(/\\s+/g,' ').slice(0,300)"))
    b.close()
