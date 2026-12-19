"""Before and after the theme block's conflict markers, on the three surfaces they touch.

The markers sat around a block of the stylesheet. A browser swallows the marker lines and,
with them, two rules: .fact-k's colour and .phone{animation:none}. This renders the device
facts rows, the check-parts screen and the log panel in both themes from the page as it was
and the page as it is, hashes every image, and prints the colour .fact-k actually computes
to. Nothing here is a mock of the fix: it is the same ui.html text the app loads.
"""
import hashlib, json, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

import checkparts
import core as c
import i18n
from app import ui_html

BEFORE = Path('/tmp/ui-before.html').read_text(encoding='utf-8')
DATA = json.dumps(i18n.catalog().payload(), ensure_ascii=False).replace('</', '<\\/')
BEFORE = BEFORE.replace('/*__I18N__*/', 'window.__i18n=' + DATA + ';', 1)

FIELDS = {'chip_id': '0x8030', 'hardware_platform': 't8030', 'board_id': '0x0E', 'cpu': 'arm64e',
          'hardware': 'D321AP', 'product': 'iPhone12,3', 'ecid': '1234567890123456',
          'version': '17.3', 'build': '21D61'}
STATE = {
    'device': {'name': 'iPhone 11 Pro', 'product': 'iPhone12,3', 'board': 'D321AP'},
    'device_details': {'fields': FIELDS, 'state': 'complete'},
    'console': ['[12:01] Проверка завершена', '[12:01] Отчётов: 3', '[12:02] Телефон в Normal'],
    'lines': [{'id': 1, 'text': 'Проверка завершена', 'level': 'ok'},
              {'id': 2, 'text': 'Телефон в Normal', 'level': 'info'}],
    'language': 'en', 'busy': False, 'stage': 'Готово', 'logs': [], 'seq': 2, 'paths': {},
    'watch': {'mode': 'booted'}, 'tools': {'mode': {'mode': 'booted', 'text': 'Normal mode'}},
}
PARTS = checkparts.build({}, {}, {}, {})

with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = browser.new_context(viewport={'width': 1400, 'height': 1200}, device_scale_factor=2, bypass_csp=True)
    for tag, html in (('before', BEFORE), ('after', ui_html())):
        for theme in ('dark', 'light'):
            p = ctx.new_page()
            p.set_content(html)
            p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
            p.wait_for_timeout(250)
            p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
            p.evaluate("(t)=>{document.documentElement.dataset.theme=t}", theme)
            p.evaluate("(l)=>{setLanguage(l)}", 'en')
            p.evaluate("(s)=>{window.__st=s;render(s)}", STATE)
            shots = []
            p.evaluate("()=>{page('device')}")
            p.wait_for_timeout(200)
            out = '/downloads/markers-%s-%s-facts.png' % (tag, theme)
            p.screenshot(path=out); shots.append(out)
            colour = p.evaluate("()=>{const k=document.querySelector('.fact-k');return k?getComputedStyle(k).color:null}")
            p.evaluate("(r)=>{page('diagnostics');renderCheckParts(r)}", PARTS)
            p.wait_for_timeout(200)
            out = '/downloads/markers-%s-%s-checkparts.png' % (tag, theme)
            p.screenshot(path=out); shots.append(out)
            p.evaluate("()=>{page('dashboard');render(window.__st)}")
            p.wait_for_timeout(200)
            out = '/downloads/markers-%s-%s-log.png' % (tag, theme)
            p.screenshot(path=out); shots.append(out)
            for path in shots:
                digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]
                print('%-6s %-5s %-42s %s' % (tag, theme, Path(path).name, digest))
            print('%-6s %-5s .fact-k colour: %s' % (tag, theme, colour))
            p.close()
    browser.close()
