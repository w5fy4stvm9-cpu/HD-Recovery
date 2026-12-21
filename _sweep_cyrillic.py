"""Every page, in every non-Russian language, read back for Cyrillic.

Two sweeps in one pass, because each one hides what the other finds:
  * the pages the markup draws by itself, from the state payload;
  * the pages that only paint from an API call (the bench card, the port list, Purple's
    boards), where the sentence is composed in Python and the page translates it later.
The API the page talks to is a stub that answers with real payloads built by Studio in the
language under test, so a page that loads its own data is swept too.
"""
import json, re, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import app as A, core as c, extensions as x
from app import ui_html
import _page_fixture as fx

CYR = re.compile(r'[\u0400-\u04FF]')
PAGES = ['dashboard', 'device', 'devicefull', 'nand', 'firmware', 'logs', 'recovery', 'ramdisk',
         'arduino', 'purple', 'settings', 'diagnostics', 'panic', 'errors', 'logcheck', 'boot',
         'console', 'toolbox', 'apps', 'backup', 'parts', 'center', 'history', 'updates',
         'standard', 'bench']
# The methods a page calls on open; each answer is built by the app in the language under test.
ANSWERS = ('bench_card', 'arduino_ports', 'arduino_state', 'purple_state', 'radios',
           'update_pending', 'panic_saved', 'boot_payload', 'state')

found = {}
for lang in ('ar', 'en', 'zh', 'es', 'pt', 'vi'):
    tmp = tempfile.TemporaryDirectory(); c.DATA = Path(tmp.name)
    studio = A.Studio(); studio.set_language(lang)
    state = studio.state(0)
    state['device'] = {'name': 'iPhone', 'product': 'iPhone13,2', 'board': 'd53gAP'}
    state['device_details'] = {'state': 'ok', 'message': '', 'udid': 'd1a6370eb3de48d687eaca244846923d88620000',
                               'fields': dict(fx.FIELDS, password_protected='false'),
                               'closed': dict(x.CLOSED_FIELDS), 'model_name': 'iPhone 12'}
    state['ready'] = True; state['engine_ready'] = True
    state['tools'] = dict(state.get('tools') or {})
    state['tools']['updates'] = {'status': 'ok', 'newer': True, 'latest': 'v1.23.16',
                                 'current': c.VERSION, 'page': 'https://example.invalid'}
    answers = {}
    for name in ANSWERS:
        fn = getattr(studio, name, None)
        if fn is None:
            continue
        try:
            answers[name] = state if name == 'state' else fn()
        except Exception:
            answers[name] = None
    answers['state'] = state
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
        ctx = b.new_context(viewport={'width': 1366, 'height': 768}, bypass_csp=True)
        p = ctx.new_page()
        p.set_content(ui_html())
        p.evaluate("""(answers)=>{
          window.pywebview={api:new Proxy({},{get:(t,k)=>{
            if(k==='state')return ()=>null;
            if(Object.prototype.hasOwnProperty.call(answers,k))return ()=>Promise.resolve(answers[k]);
            return ()=>Promise.resolve(null)}})};
          window.dispatchEvent(new Event('pywebviewready'))}""", answers)
        p.wait_for_timeout(300)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(c)=>setLanguage(c)", lang)
        p.evaluate("(s)=>render(s)", state)
        p.wait_for_timeout(120)
        for view in PAGES:
            p.evaluate("(v)=>page(v)", view); p.wait_for_timeout(140)
            text = p.evaluate("""()=>{const out=[];
              for(const n of document.querySelectorAll('body *')){
                if(n.closest('script,style'))continue;
                if(!n.children.length){const t=(n.textContent||'').trim(); if(t)out.push(t)}
                for(const a of ['title','placeholder','aria-label','alt']){
                  const v=n.getAttribute&&n.getAttribute(a); if(v&&v.trim())out.push(v.trim())}}
              if(document.title)out.push(document.title);
              return out.join('\\n')}""")
            for line in text.split('\n'):
                if CYR.search(line):
                    found.setdefault((lang, view), set()).add(line.strip()[:200])
        ctx.close(); b.close()

print('page/language pairs with Cyrillic outside ru:', len(found))
for (lang, view), lines in sorted(found.items()):
    print('==', lang, view)
    for line in sorted(lines):
        print('   ', line)
