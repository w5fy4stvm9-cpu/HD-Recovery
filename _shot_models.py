"""The model pick-list card, through the app's own list and its own selection rule."""
import json
import shutil
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

import app as A
import core as c
from app import ui_html

DATA_FILE = Path('/downloads/supported-models-24f9d39b.json')


def studio_with(data=True):
    tmp = tempfile.TemporaryDirectory()
    c.DATA = Path(tmp.name)
    if data:
        shutil.copy(DATA_FILE, c.DATA / 'supported-models.json')
    return A.Studio(), tmp


studio, tmp = studio_with(True)
listed = studio.models_list()
KEYS = ['iPhone XR|N841AP', 'iPad (9th generation)|J181AP/J182AP']
picks = {k: studio.model_select(k) for k in KEYS}

empty_studio, empty_tmp = studio_with(False)
empty_listed = empty_studio.models_list()

CASES = [
    ('models', listed, picks, 'iPhone XR|N841AP', 'ar'),
    ('models-ipad', listed, picks, 'iPad (9th generation)|J181AP/J182AP', 'ar'),
    ('models-en', listed, picks, 'iPhone XR|N841AP', 'en'),
    ('models-empty', empty_listed, {}, None, 'ar'),
]

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1400}, device_scale_factor=2, bypass_csp=True)
    for name, data, picks_for, choose, lang in CASES:
        p = ctx.new_page()
        p.set_content(ui_html())
        p.evaluate("""(data)=>{
          window.pywebview={api:{
            state:()=>null,
            models_list:()=>Promise.resolve(data.listed),
            model_select:(key)=>Promise.resolve(data.picks[key]||{ok:false,error:'unknown-model'})
          }};
          window.dispatchEvent(new Event('pywebviewready'));
        }""", {'listed': data, 'picks': picks_for})
        p.wait_for_timeout(300)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("()=>{page('diagnostics')}")
        p.evaluate("(l)=>{setLanguage(l)}", lang)
        p.evaluate("async()=>{await loadModels()}")
        p.wait_for_timeout(200)
        if choose:
            p.select_option('[data-model-pick]', choose)
            p.wait_for_timeout(250)
        p.evaluate("()=>{const s=document.querySelector('[data-model-pick]');if(s)s.closest('.card').id='md-target'}")
        p.evaluate("()=>{let n=document.getElementById('md-target');while(n){n.style.maxHeight='none';n.style.height='auto';n.style.overflow='visible';n=n.parentElement}document.documentElement.style.height='auto';document.body.style.height='auto';document.body.style.overflow='visible'}")
        p.wait_for_timeout(200)
        out = '/downloads/%s.png' % name
        p.locator('#md-target').screenshot(path=out)
        print(out, p.evaluate("()=>document.getElementById('md-target').innerText.replace(/\\s+/g,' ').slice(0,220)"))
        p.close()
    b.close()
