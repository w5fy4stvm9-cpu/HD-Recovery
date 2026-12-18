from playwright.sync_api import sync_playwright
from app import ui_html
import app as A
import diagnostics as D
import gauge

FIELDS = {'product': 'iPhone13,2', 'version': '27.2', 'build': '24B119',
          'serial': 'DNPDD2620F00', 'battery': '60',
          'storage_total': '64000000000', 'storage_free': '33400000000',
          'name': 'iPhone 12'}

IOS27 = {'state': 'reported', 'source': 'entry:AppleSmartBattery',
         'values': {'cycle_count': 709, 'design_capacity': 3254, 'full_charge_capacity': 3003,
                    'nominal_capacity': 2951, 'max_capacity_percent': 100,
                    'temperature_unit': 'unstated', 'layout': 'nested',
                    'source': 'entry:AppleSmartBattery',
                    'missing': ['temperature', 'voltage', 'amperage']}}

IOS27_NO_MAH = {'state': 'reported', 'source': 'entry:AppleSmartBattery',
                'values': {'cycle_count': 709, 'max_capacity_percent': 100,
                           'current_capacity_percent': 60, 'temperature_unit': 'unstated',
                           'layout': 'percent', 'source': 'entry:AppleSmartBattery',
                           'missing': ['design_capacity', 'full_charge_capacity',
                                       'temperature', 'voltage', 'amperage']}}

NODES = {'display': {'state': 'absent', 'node': '', 'values': {},
                     'tried': ['AppleCLCD2'], 'reason': 'no entry'},
         'cameras': {'state': 'absent', 'node': '', 'values': {},
                     'tried': ['AppleH13CamIn'], 'reason': 'no entry'}}
PANICS = [{'name': 'panic-full-1.ips'}]


def brief(answer):
    values = answer.get('values') or {}
    return {'state': answer.get('state', 'empty'),
            'cycle_count': values.get('cycle_count'),
            'design_capacity': values.get('design_capacity'),
            'full_charge_capacity': values.get('full_charge_capacity'),
            'capacity_ratio': gauge.capacity_ratio(values.get('design_capacity'),
                                                   values.get('full_charge_capacity')),
            'max_capacity_percent': values.get('max_capacity_percent'),
            'temperature': values.get('temperature'),
            'temperature_celsius': gauge.temperature_celsius(values, values.get('temperature_source', '')),
            'voltage': values.get('voltage'), 'amperage': values.get('amperage'),
            'source': values.get('source', ''), 'layout': values.get('layout', ''),
            'missing': values.get('missing') or list(gauge.WANTED)}


def stage(answer):
    s = A.Studio()
    card = {'state': 'ok', 'fields': dict(FIELDS), 'udid': '00008101-000A1B2C3D4E5F6G',
            'model_name': 'iPhone 12', 'chip': 'A14', 'battery': brief(answer)}
    card['fields']['cycles'] = str(brief(answer)['cycle_count'] or '')
    s._device_details = card
    s._diagnostics = {'state': 'done', 'total': len(D.CHECKS),
                      'checks': D.run_all(FIELDS, PANICS, NODES, answer)}
    return s.state()


CYR = ("()=>{const out=[];const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;"
       "while(n=w.nextNode()){const t=n.textContent.trim();if(/[А-Яа-яЁё]/.test(t)){const el=n.parentElement;"
       "if(el&&el.offsetParent!==null)out.push(t.slice(0,60))}}return out}")

COPY = """()=>{const old=document.getElementById('shotwrap');if(old)old.remove();
  const src=document.querySelector(%s);src.hidden=false;
  const wrap=document.createElement('div');wrap.id='shotwrap';
  wrap.style.cssText='position:absolute;left:0;top:0;width:%dpx;padding:18px;z-index:99999;background:#100c24';
  const clone=src.cloneNode(true);
  // The details block of a card is its last child, hidden until the button is pressed; a clone
  // carries no click handlers, so it is opened here instead of being clicked.
  clone.querySelectorAll('.card').forEach(c=>{const more=c.lastElementChild;if(more&&more.tagName==='DIV')more.hidden=false});
  wrap.append(clone);document.body.append(wrap);
  window.scrollTo(0,0);}"""

with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1400, 'height': 1600}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    errors = []
    p.on('pageerror', lambda e: errors.append(str(e)))
    p.on('console', lambda m: errors.append('console:' + m.text) if m.type == 'error' else None)
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null,backup_types:async()=>[]}};"
               "window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(200)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")

    def shoot(state, lang, view, selector, width, name):
        p.evaluate("(l)=>{setLanguage(l)}", lang)
        p.evaluate("(v)=>{page(v)}", view)
        # The page skips a re-render when the state signature is unchanged, and a language
        # switch keeps the signature: the marker is cleared so the text is rebuilt.
        p.evaluate("()=>{document.querySelectorAll('[data-sig]').forEach(e=>e.removeAttribute('data-sig'))}")
        p.evaluate("(s)=>{render(s)}", state)
        p.wait_for_timeout(250)
        p.evaluate(COPY % (selector, width))
        p.wait_for_timeout(150)
        p.locator('#shotwrap').screenshot(path='/downloads/%s.png' % name)
        return p.evaluate("()=>Array.from(document.querySelectorAll('#shotwrap .power-line,"
                          " #shotwrap .nand-row')).map(e=>e.innerText.replace(/\\s+/g,' ').trim())")

    for line in shoot(stage(IOS27), 'ar', 'dashboard', "'[data-power-cards]'", 820, 'battery-card-ar-ios27'):
        print('AR 27 card |', line)
    for line in shoot(stage(IOS27), 'en', 'dashboard', "'[data-power-cards]'", 820, 'battery-card-en-ios27'):
        print('EN 27 card |', line)
    for line in shoot(stage(IOS27_NO_MAH), 'ar', 'dashboard', "'[data-power-cards]'", 820, 'battery-card-ar-no-mah'):
        print('AR nomAh card |', line)
    print('cyrillic left in ar card:', p.evaluate(CYR)[:6])
    for line in shoot(stage(IOS27), 'ar', 'diagnostics', "'[data-verdict-card]'", 980, 'battery-verdicts-ar-ios27'):
        print('AR 27 verdict |', line)
    for line in shoot(stage(IOS27), 'en', 'diagnostics', "'[data-verdict-card]'", 980, 'battery-verdicts-en-ios27'):
        print('EN 27 verdict |', line)
    for line in shoot(stage(IOS27_NO_MAH), 'ar', 'diagnostics', "'[data-verdict-card]'", 980, 'battery-verdicts-ar-no-mah'):
        print('AR nomAh verdict |', line)
    print('cyrillic left in ar verdicts:', p.evaluate(CYR)[:6])
    print('page errors:', errors[:5])
    b.close()
