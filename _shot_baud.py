"""The rate control and the search, four states, driven through the app's own state."""
from playwright.sync_api import sync_playwright
import app as A
import serialport
from app import ui_html

PORTS = ['COM3', 'COM5']
ADAPTERS = {'COM3': {'bridge': False, 'label': 'USB Serial Port (FTDI)'},
            'COM5': {'bridge': True, 'label': 'USB-UART CP2102'}}
LINES = {'dtr': False, 'rts': False}


def stage(auto, state='off', port='COM5', baud=115200, source='manual', bytes_read=0, seconds=None):
    s = A.Studio()
    s._serial_state = state
    s._serial_port = port
    s._serial_baud = baud
    s._serial_rate_source = source
    s._serial_bytes = bytes_read
    s._serial_lines = LINES
    s._serial_auto = auto
    st = s.state()
    if seconds is not None:
        st['boot']['serial']['seconds'] = seconds
    return st


SCORES = [{'rate': r, 'score': 0.4, 'markers': [], 'printable': 0.6, 'garbage': 0.2, 'chars': 64}
          for r in serialport.BAUD_RATES]
SCORES[4] = {'rate': 115200, 'score': 0.9, 'markers': [], 'printable': 0.7, 'garbage': 0.1, 'chars': 64}
SCORES[6] = {'rate': 460800, 'score': 11.4, 'markers': ['iboot', 'board tag', 'cpid'],
             'printable': 0.98, 'garbage': 0.0, 'chars': 2100}

CASES = [
    ('baud-list', lambda: stage({'state': 'idle', 'best': None, 'scores': []})),
    ('baud-probing', lambda: stage({'state': 'probing', 'best': None, 'scores': []})),
    ('baud-found', lambda: stage({'state': 'found', 'best': 460800, 'scores': SCORES, 'best_score': 11.4},
                                 state='connected', baud=460800, source='auto', bytes_read=2112, seconds=4)),
    ('baud-none', lambda: stage({'state': 'none', 'best': None, 'scores': SCORES, 'best_score': 0.9},
                                state='off', baud=115200)),
    ('baud-cancelled', lambda: stage({'state': 'cancelled', 'best': None, 'scores': SCORES[:3]},
                                     state='off', baud=115200)),
]

with sync_playwright() as pw:
    serialport.ports = lambda: list(PORTS)
    serialport.adapters = lambda max_age=2.0: dict(ADAPTERS)
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1920, 'height': 1400}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    for name, make in CASES:
        p.set_content(ui_html())
        p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
        p.wait_for_timeout(150)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(l)=>{setLanguage(l)}", 'ru')
        p.evaluate("()=>{page('boot')}")
        p.evaluate("(s)=>{render(s)}", make())
        p.wait_for_timeout(200)
        p.evaluate("()=>{const s=document.getElementById('serial-port');if(s&&s.options.length)s.value='COM5'}")
        if name == 'baud-list':
            p.evaluate("()=>{const i=document.getElementById('serial-baud');i.focus();i.click()}")
            p.wait_for_timeout(400)
        p.evaluate("()=>{const r=document.querySelector('[data-serial-auto-state]');const c=r.closest('.card');c.setAttribute('data-shot','1')}")
        p.locator('[data-shot="1"]').screenshot(path='/downloads/%s.png' % name)
        print(name, '|', p.evaluate("()=>{const c=document.querySelector('[data-shot=\"1\"]');return c.innerText.replace(/\\s+/g,' ').slice(0,300)}"))
    b.close()
