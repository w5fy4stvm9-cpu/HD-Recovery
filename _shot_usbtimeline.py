"""The USB timeline as it looks on the Device page, in Arabic, from a scripted run.

This is a build-machine script, not part of the app: it drives `usbtimeline.Timeline` - the
same writer the panel reads - through a scripted source with real waits between the events, so
every stamp in the picture is the moment the recorder was told, taken from the clock, and not
a number written into the fixture. What it is not is a real iPhone: the script says when the
device appeared and what the reading answered.
"""
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

import app as A
import core as c
import usbtimeline as u

DFU = {'mode': 'dfu', 'pwnd': '',
       'output': ('CPID: 0x8015\r\nCPRV: 0x11\r\nBDID: 0x0C\r\nECID: 0x0016691126F0802E\r\n'
                  'IBFL: 0x3C\r\nSRTG: [iBoot-6723.0.0]\r\nPRODUCT: iPhone13,2\r\n'
                  'MODEL: d53gAP\r\nSRNM: [CPID:8015 ECID:0016691126F0802E]\r\nMODE: DFU\r\n')}
RECOVERY = {'mode': 'recovery', 'pwnd': '',
            'output': ('CPID: 0x8015\r\nCPRV: 0x11\r\nBDID: 0x0C\r\nECID: 0x0016691126F0802E\r\n'
                       'IBFL: 0x3C\r\nSRTG: [iBoot-6723.0.0]\r\nPRODUCT: iPhone13,2\r\n'
                       'MODEL: d53gAP\r\nMODE: Recovery\r\n')}
DFU_NO_IDS = {'mode': 'dfu', 'pwnd': '', 'output': 'MODE: DFU\r\n'}


def run():
    """A phone that enumerates, answers DFU, drops after two and a half seconds, comes back and
    answers a reading that carries no identifiers, then comes back once more in Recovery. A
    mode change on a real phone is a removal and an arrival, so each one is written as both.
    Every wait here is real: the stamps in the picture are the moments the recorder was told."""
    timeline = u.Timeline()
    timeline.start()

    def read(reading, spent=0.21):
        started = time.monotonic()
        time.sleep(spent)
        timeline.note_reading(reading, gen=timeline.generation(),
                              read_ms=int(round((time.monotonic() - started) * 1000)))

    def plug_in(reading, spent=0.21):
        timeline.connect(pid='0x1281')
        read(reading, spent)

    plug_in(DFU)
    time.sleep(2.05)
    timeline.disconnect()

    time.sleep(0.9)
    plug_in(DFU_NO_IDS)
    time.sleep(0.45)
    timeline.disconnect()

    time.sleep(0.2)
    plug_in(RECOVERY)
    time.sleep(1.3)
    timeline.disconnect()
    return timeline


def main():
    tmp = tempfile.TemporaryDirectory()
    c.DATA = Path(tmp.name)
    studio = A.Studio()
    state = studio.state()
    state['usb_timeline'] = run().panel(source='usb')

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=['--no-sandbox'],
                                     executable_path='/usr/bin/google-chrome')
        for name, theme in (('ar', 'light'), ('ar-dark', 'violet')):
            # 1280x720 is the window the technician runs, so a row that only fits at a wider
            # window would not be seen here.
            ctx = browser.new_context(viewport={'width': 1280, 'height': 720},
                                      device_scale_factor=2, bypass_csp=True)
            page = ctx.new_page()
            page.set_content(A.ui_html())
            page.evaluate("""()=>{window.pywebview={api:new Proxy({},{get:(t,k)=>{
                if(k==='state')return ()=>null;return ()=>Promise.resolve(null)}})};
              window.dispatchEvent(new Event('pywebviewready'))}""")
            page.wait_for_timeout(250)
            page.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
            page.evaluate("(t)=>{document.documentElement.dataset.theme=t}", theme)
            page.evaluate("()=>{setLanguage('ar')}")
            page.evaluate("()=>{page('device')}")
            page.evaluate("(s)=>{render(s)}", state)
            page.wait_for_timeout(250)
            page.evaluate("()=>{const b=document.querySelector('[data-usb-timeline]');"
                          "if(b)b.scrollIntoView({block:'center'})}")
            page.wait_for_timeout(250)
            page.screenshot(path='/downloads/usbtimeline-%s.png' % name)
            print('==', name, page.evaluate("""()=>{
              const card=document.querySelector('[data-usb-timeline]');
              const rows=Array.from(card.querySelectorAll('[data-ut-list] li')).map(li=>({
                kind:li.dataset.kind,time:(li.querySelector('.ut-time')||{}).textContent,
                text:li.innerText.replace(/\\s+/g,' ').trim()}));
              const r=card.getBoundingClientRect();
              return {rows:rows,note:card.querySelector('[data-ut-note]').textContent.trim(),
                      count:card.querySelector('[data-ut-count]').textContent.trim(),
                      box:{x:Math.round(r.x),y:Math.round(r.y),w:Math.round(r.width),h:Math.round(r.height)},
                      overflow:document.documentElement.scrollWidth>document.documentElement.clientWidth}}"""))
            ctx.close()
        browser.close()
    print(u.text(state['usb_timeline']['events']))


if __name__ == '__main__':
    main()
