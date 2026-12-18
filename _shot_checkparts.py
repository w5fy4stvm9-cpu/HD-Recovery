"""The check-parts screen, in Arabic and English, through the app's own read path.

Three runs: a phone that answers everything, a phone that answers nothing (a failure), and a
Wi-Fi-only model where the two cellular rows do not apply.
"""
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright

import app as A
import checkparts
import core as c
import iornodes
from app import ui_html

tmp = tempfile.TemporaryDirectory()
c.DATA = Path(tmp.name)
studio = A.Studio()

MG = {'PanelSerialNumber': 'G9N1042KKBPMRY1AD', 'BatterySerialNumber': 'F5D11530YVMQ4C09W',
      'RearFacingCameraModuleSerialNumber': 'DNB1046MXP6GH1HW3P',
      'FrontFacingCameraModuleSerialNumber': 'F0W10171RF1NDDP26',
      'MLBSerialNumber': 'F3X10260DTRPV1MC'}
LOCKDOWN = """WiFiAddress: 3c:2e:ff:11:22:33
BluetoothAddress: 3c:2e:ff:11:22:34
BasebandSerialNumber: C7K1023ABCD
BasebandVersion: 3.60.02
BasebandChipID: 50736
InternationalMobileEquipmentIdentity: 351232995714718
SIMStatus: kCTSIMSupportSIMStatusReady
IntegratedCircuitCardIdentity: 8921012345678901234
"""
HISTORY = {'seen': '2026-12-10', 'last': '2026-12-15',
           'serials': {'battery': 'F5D11530YVMQ4C09W', 'screen': 'G9N1042KKBPMRY1AD',
                       'rear_camera': 'DNB1046MXP6GH1HW3P', 'mlb': 'OLDMLB0000000001'}}
(c.DATA / 'parts-history.json').write_text(json.dumps({'udid': HISTORY}), encoding='utf-8')


def payload():
    with patch('extensions.normal_id', lambda root: 'udid'), \
            patch('extensions.part_serials', lambda root: ('udid', {'state': 'reported', 'values': MG})), \
            patch.object(checkparts.radiosrecord, 'info', lambda root: {'rc': 0, 'text': LOCKDOWN}), \
            patch.object(iornodes, 'display', lambda root: {'state': 'reported', 'node': 'AppleCLCD2',
                                                           'values': {'panel': 'G9N1042KKBPMRY1AD'}}), \
            patch.object(iornodes, 'entry', lambda root, node: {'state': 'reported',
                                                               'values': {'Serial': 'F5D11530YVMQ4C09W'}}), \
            patch.object(iornodes, 'cameras', lambda root: {'state': 'reported',
                                                           'values': {'Back': 'DNB1046MXP6GH1HW3P',
                                                                      'Front': 'F0W10171RF1NDDP26'}}):
        return studio.check_parts()


def nothing():
    """A phone that answers nothing: every row not reported, the raw table empty."""
    return checkparts.build({}, {}, {}, HISTORY)


def wifi_only():
    """A model with no cellular: modem and SIM do not apply, the rest still read."""
    return checkparts.build(MG, {'NoTelephonyCapabilty': 'true'}, {}, HISTORY)


import schematic

BOARD = schematic.load('/downloads/board-sample.png')          # picture plus its coordinate file
BARE = schematic.load('/downloads/board-sample-bare.png')       # picture with no coordinate file

CASES = [
    ('normal', payload(), ('ar', 'en'), None),
    ('failure', nothing(), ('ar', 'en'), None),
    ('wifionly', wifi_only(), ('ar',), None),
    ('board', payload(), ('ar', 'en'), BOARD),
    ('boardbare', payload(), ('ar',), BARE),
    ('boardfail', nothing(), ('ar',), BOARD),
]

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1400}, device_scale_factor=2, bypass_csp=True)
    for name, data, langs, sch in CASES:
        for lang in langs:
            p = ctx.new_page()
            p.set_content(ui_html())
            p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
            p.wait_for_timeout(250)
            p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
            p.evaluate("()=>{page('diagnostics')}")
            p.evaluate("(l)=>{setLanguage(l)}", lang)
            if sch is not None:
                p.evaluate("(s)=>{CP_SCHEMATIC=s}", sch)
            p.evaluate("(r)=>{renderCheckParts(r)}", data)
            p.evaluate("()=>{const c=document.querySelector('[data-checkparts-rows]');if(c)c.closest('.card').id='cp-target'}")
            p.evaluate("()=>{let n=document.getElementById('cp-target');while(n){n.style.maxHeight='none';n.style.height='auto';n.style.overflow='visible';n=n.parentElement}document.documentElement.style.height='auto';document.body.style.height='auto';document.body.style.overflow='visible'}")
            p.wait_for_timeout(200)
            out = '/downloads/checkparts-%s-%s.png' % (name, lang)
            p.locator('#cp-target').screenshot(path=out)
            print(out, p.evaluate("()=>document.getElementById('cp-target').innerText.replace(/\\s+/g,' ').slice(0,200)"))
            p.close()
    b.close()

# The click-to-place flow, driven through the real click handler: the app's api is stubbed to
# store what the page sends, so a click in the browser goes through the same path as a click at
# the bench, and the picture starts with no positions at all.
CLICKS = [(0.5, 0.15), (0.29, 0.36), (0.28, 0.555)]
with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1400}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("""()=>{
      window.__pts={};
      window.pywebview={api:{
        schematic_place:(part,x,y)=>{window.__pts[part]=[x,y];
          return Promise.resolve({ok:true,points:Object.assign({},window.__pts),source:'clicked'})},
        schematic_clear:()=>{window.__pts={};return Promise.resolve({ok:true,points:{},source:'clicked'})},
        check_parts:()=>Promise.resolve(null)
      }};
      window.dispatchEvent(new Event('pywebviewready'));
    }""")
    p.wait_for_timeout(250)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("()=>{page('diagnostics')}")
    p.evaluate("(l)=>{setLanguage(l)}", 'ar')
    p.evaluate("(s)=>{CP_SCHEMATIC=s}", BARE)
    p.evaluate("(r)=>{renderCheckParts(r)}", payload())
    p.click('[data-checkparts-place]')
    p.wait_for_timeout(150)
    for x, y in CLICKS:
        box = p.locator('[data-checkparts-canvas] img').bounding_box()
        p.mouse.click(box['x'] + box['width'] * x, box['y'] + box['height'] * y)
        p.wait_for_timeout(150)
    p.evaluate("()=>{const c=document.querySelector('[data-checkparts-rows]');if(c)c.closest('.card').id='cp-target'}")
    p.evaluate("()=>{let n=document.getElementById('cp-target');while(n){n.style.maxHeight='none';n.style.height='auto';n.style.overflow='visible';n=n.parentElement}document.documentElement.style.height='auto';document.body.style.height='auto';document.body.style.overflow='visible'}")
    p.wait_for_timeout(200)
    p.locator('#cp-target').screenshot(path='/downloads/checkparts-clickflow-ar.png')
    print('clickflow', p.evaluate("()=>document.querySelector('[data-checkparts-schematic-prompt]').textContent"),
          p.evaluate("()=>JSON.stringify(window.__pts)"))
    b.close()
