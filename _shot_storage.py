"""The storage and SoC cards, in Arabic and English, through the app's own read paths."""
import tempfile
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright

import app as A
import core as c
import matrix_readings
import storagerecord
from app import ui_html

tmp = tempfile.TemporaryDirectory()
c.DATA = Path(tmp.name)
studio = A.Studio()

DISK = """TotalDataCapacity: 127845212160
TotalDataAvailable: 41123456000
TotalDiskCapacity: 127845212160
AmountDataAvailable: 41123456000
"""
NAND = """<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict><key>NANDInfo</key><dict><key>pagesPerBlock</key><integer>256</integer>
<key>blocksPerZone</key><integer>1024</integer></dict></dict></plist>
"""
FIELDS = {'chip_id': '0x8030', 'hardware_platform': 't8030', 'board_id': '0x0E',
          'cpu': 'arm64e', 'hardware': 'D321AP', 'product': 'iPhone12,3',
          'ecid': '1234567890123456', 'version': '17.3', 'build': '21D61'}


def storage():
    with patch.object(matrix_readings, 'read',
                      lambda root: {'disk': DISK, 'battery': '', 'problems': []}), \
            patch.object(storagerecord, 'nand_group', lambda root: {'rc': 0, 'text': NAND}):
        return studio.storage_record()


def soc():
    studio._device_details = {'fields': FIELDS, 'state': 'complete'}
    return studio.soc_record()


with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1200}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(250)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("()=>{page('diagnostics')}")
    cases = (('ar', 'storage', storage, '[data-storage-fields]', 'renderStorageRecord', '/downloads/storage-record-ar.png'),
             ('en', 'storage', storage, '[data-storage-fields]', 'renderStorageRecord', '/downloads/storage-record-en.png'),
             ('ar', 'soc', soc, '[data-soc-fields]', 'renderSocRecord', '/downloads/soc-record-ar.png'),
             ('en', 'soc', soc, '[data-soc-fields]', 'renderSocRecord', '/downloads/soc-record-en.png'))
    for lang, name, maker, sel, renderer, out in cases:
        p.evaluate("(l)=>{setLanguage(l)}", lang)
        p.evaluate("([fn,data])=>{window[fn](data)}", [renderer, maker()])
        p.evaluate("(sel)=>{const c=document.querySelector(sel);if(c)c.closest('.card').id='tgt'}", sel)
        p.evaluate("()=>{let n=document.getElementById('tgt');while(n){n.style.maxHeight='none';n.style.height='auto';n.style.overflow='visible';n=n.parentElement}document.documentElement.style.height='auto';document.body.style.height='auto';document.body.style.overflow='visible'}")
        p.wait_for_timeout(200)
        p.locator('#tgt').screenshot(path=out)
        print(out, p.evaluate("()=>document.getElementById('tgt').innerText.replace(/\\s+/g,' ').slice(0,200)"))
        p.evaluate("()=>{document.getElementById('tgt').removeAttribute('id')}")
    b.close()
