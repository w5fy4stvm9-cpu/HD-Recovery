"""The USB timeline as it looks on the Device page, in English and Arabic, from a scripted run.

This is a build-machine script, not part of the app: it drives `usbtimeline.Timeline` - the
same writer the panel reads - through a scripted source with real waits between the events, so
every stamp in the picture is the moment the recorder was told, taken from the clock, and not a
number written into the fixture.

What it is not is a real iPhone. What it does do is take the Normal-mode identifiers the way the
app takes them: a realistic `ideviceinfo` answer goes through `extensions.device_details`, the
reader the device card fills its own identity rows from, with the spawn replaced by that answer.
So the CPID and the ECID on the Normal row are parsed by the production reader and printed by
the production timeline, not typed into the picture.
"""
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import sync_playwright

import app as A
import core as c
import extensions as x
import usbtimeline as u

# One chip, written the way each reader writes it: the bootloader prints hex, lockdown answers
# the same number in decimal. The panel shows one form for both rows.
NUMBER = 0x000E51441A40001E

RECOVERY = {'mode': 'recovery', 'pwnd': '',
            'output': ('CPID: 0x8015\r\nCPRV: 0x11\r\nBDID: 0x0C\r\nECID: 0x%016X\r\n'
                       'IBFL: 0x3C\r\nSRTG: [iBoot-6723.0.0]\r\nPRODUCT: iPhone13,2\r\n'
                       'MODEL: d53gAP\r\nSRNM: [CPID:8015 ECID:%016X]\r\n'
                       'MODE: Recovery\r\n') % (NUMBER, NUMBER)}

UDID = '00008101-000A1B2C3D4E5F6'

# What ideviceinfo answers for a booted iPhone 12, cut to the keys this reads. The chip id is
# the decimal form the phone publishes; the timeline prints it as the CPID the rest of the app
# uses, which is what the field table does with the same number.
ANSWER = """ProductType: iPhone13,2
ProductVersion: 17.1
BuildVersion: 21B74
SerialNumber: F17ABCD12345
UniqueDeviceID: %s
UniqueChipID: %s
ChipID: 32789
HardwareModel: D53gAP
HardwarePlatform: t8030
DeviceName: iPhone
DeviceClass: iPhone
CPUArchitecture: arm64e
""" % (UDID, NUMBER)


def fake_command(args, env=None, timeout=60):
    """The engine's spawn, answered from the text above: same argv, no process."""
    name = Path(str(args[0])).name
    if name.startswith('idevice_id'):
        return 0, UDID
    if name.startswith('ideviceinfo'):
        if '-k' in args:
            key = args[args.index('-k') + 1]
            for line in ANSWER.splitlines():
                found, _, value = line.partition(': ')
                if found == key:
                    return 0, value
            return 0, ''
        return 0, ANSWER
    return 1, ''


def normal_reading(studio):
    """One Normal-mode reading, its identity taken by the reader the card uses."""
    with patch.object(c, 'command', fake_command), \
         patch.object(x, 'normal_id', return_value=UDID), \
         patch.object(x, 'tool', return_value=Path('ideviceinfo.exe')):
        return {'mode': 'booted', 'pwnd': '', 'output': '',
                'identity': studio._usb_identity('/engine')}


def run(studio):
    """A phone that comes up in DFU, drops after two and a half seconds, comes back booted into
    iOS, and is unplugged. Every wait here is real: the stamps in the picture are the moments
    the recorder was told, and the reading time is the time the reading took."""
    timeline = u.Timeline()
    timeline.start()

    def read(reading, spent=0.21):
        started = time.monotonic()
        time.sleep(spent)
        timeline.note_reading(reading, gen=timeline.generation(),
                              read_ms=int(round((time.monotonic() - started) * 1000)))

    timeline.connect(pid='0x1281')
    read(RECOVERY)
    time.sleep(2.05)
    timeline.disconnect()

    time.sleep(0.9)
    # A booted phone answers nothing through irecovery: this reading is the one that carries
    # the identifiers from lockdown, and on a real machine it is the slow one.
    timeline.connect(pid='0x12A8')
    read(normal_reading(studio), spent=0.95)
    time.sleep(1.2)
    timeline.disconnect()
    return timeline


def main():
    tmp = tempfile.TemporaryDirectory()
    c.DATA = Path(tmp.name)
    studio = A.Studio()
    state = studio.state()
    state['usb_timeline'] = run(studio).panel(source='usb')

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=['--no-sandbox'],
                                     executable_path='/usr/bin/google-chrome')
        # 1280x720 is the window the technician runs.
        for code in ('en', 'ar'):
            ctx = browser.new_context(viewport={'width': 1280, 'height': 720},
                                      device_scale_factor=2, bypass_csp=True)
            page = ctx.new_page()
            page.set_content(A.ui_html())
            page.evaluate("""()=>{window.pywebview={api:new Proxy({},{get:(t,k)=>{
                if(k==='state')return ()=>null;return ()=>Promise.resolve(null)}})};
              window.dispatchEvent(new Event('pywebviewready'))}""")
            page.wait_for_timeout(250)
            page.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
            page.evaluate("(l)=>{setLanguage(l)}", code)
            page.evaluate("()=>{page('device')}")
            page.evaluate("(s)=>{render(s)}", state)
            page.wait_for_timeout(250)
            page.evaluate("()=>{const b=document.querySelector('[data-usb-timeline]');"
                          "if(b)b.scrollIntoView({block:'center'})}")
            page.wait_for_timeout(250)
            page.screenshot(path='/downloads/usbtimeline-%s.png' % code)
            print('==', code, page.evaluate("""()=>{
              const card=document.querySelector('[data-usb-timeline]');
              const rows=Array.from(card.querySelectorAll('[data-ut-list] li')).map(li=>({
                kind:li.dataset.kind,time:(li.querySelector('.ut-time')||{}).textContent,
                text:li.innerText.replace(/\\s+/g,' ').trim()}));
              const r=card.getBoundingClientRect();
              return {rows:rows,note:card.querySelector('[data-ut-note]').textContent.trim(),
                      box:{x:Math.round(r.x),y:Math.round(r.y),w:Math.round(r.width),h:Math.round(r.height)},
                      overflow:document.documentElement.scrollWidth>document.documentElement.clientWidth}}"""))
            ctx.close()
        browser.close()
    print(u.text(state['usb_timeline']['events']))


if __name__ == '__main__':
    main()
