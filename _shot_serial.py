"""Four port-control states, driven through the app's own state, then read as pixels.

The port table is staged: this machine has no COM ports, and the page's job is to show a
Windows technician his own list, so serialport.ports/adapters are replaced with a table of
the shape Windows returns. Everything else is the app's own rendering path.
"""
from playwright.sync_api import sync_playwright
import app as A
import serialport
from app import ui_html

PORTS = ['COM3', 'COM5']
ADAPTERS = {'COM3': {'bridge': False, 'label': 'USB Serial Port (FTDI)'},
            'COM5': {'bridge': True, 'label': 'USB-UART CP2102'}}
LINES = {'dtr': False, 'rts': False}


def stage(state, port='', error='', bytes_read=0, seconds=None):
    s = A.Studio()
    s._serial_state = state
    s._serial_port = port
    s._serial_error = error
    s._serial_bytes = bytes_read
    s._serial_lines = LINES
    s._serial_since = None
    st = s.state()
    if seconds is not None:
        st['boot']['serial']['seconds'] = seconds
    return st


with sync_playwright() as pw:
    serialport.ports = lambda: list(PORTS)
    serialport.adapters = lambda max_age=2.0: dict(ADAPTERS)
    b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
    ctx = b.new_context(viewport={'width': 1920, 'height': 1800}, device_scale_factor=2, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(ui_html())
    p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(200)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")

    busy = A.Studio()._tr('Порт занят другой программой: закройте её и подключитесь снова.')
    gone = A.Studio()._tr('Порт закрылся: телефон или кабель отключились.')
    # Built inside the loop, after the port table is staged: the state carries a snapshot
    # of the list, so a state built earlier would show the previous case's ports.
    cases = [
        ('serial-no-port', lambda: stage('off')),
        ('serial-no-ports', lambda: stage('off')),
        ('serial-busy', lambda: stage('error', 'COM5', busy)),
        ('serial-gone', lambda: stage('closed', 'COM5', gone, bytes_read=18432)),
        ('serial-silent', lambda: stage('connected', 'COM5', '', bytes_read=0, seconds=12)),
    ]
    for name, make in cases:
        # The empty-list state is a machine with no COM ports at all, which is a
        # different sentence from "nothing is open".
        if name == 'serial-no-ports':
            serialport.ports = lambda: []
            serialport.adapters = lambda max_age=2.0: {}
        else:
            serialport.ports = lambda: list(PORTS)
            serialport.adapters = lambda max_age=2.0: dict(ADAPTERS)
        # A fresh page per state: the port select is built once per page, so a reused
        # page would show the previous case's list.
        p.set_content(ui_html())
        p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
        p.wait_for_timeout(150)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(l)=>{setLanguage(l)}", 'ru')
        p.evaluate("()=>{page('boot')}")
        st = make()
        p.evaluate("(s)=>{render(s)}", st)
        p.wait_for_timeout(200)
        # The port list is built once per page, so the chosen port is set after the render.
        p.evaluate("()=>{const s=document.getElementById('serial-port');if(s&&s.options.length)s.value='COM5'}")
        p.evaluate("()=>{const r=document.querySelector('[data-serial-state]');const c=r.closest('.card')||r.parentElement;c.setAttribute('data-shot','1')}")
        p.locator('[data-shot="1"]').screenshot(path='/downloads/%s.png' % name)
        print(name, '|', p.evaluate("()=>{const c=document.querySelector('[data-shot=\"1\"]');return c.innerText.replace(/\\s+/g,' ').slice(0,220)}"))
    b.close()
