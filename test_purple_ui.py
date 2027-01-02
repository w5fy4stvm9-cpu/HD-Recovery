"""The Purple mode page, driven through the real ui.html in Chromium.

What it checks: a board with a complete set is a selectable row, a board with nothing in the
folder is a row that says so instead of disappearing, the sentence a technician reads is the
catalogue's own in the language on screen, and the bridge refuses a start for a set this
program cannot drive even when the button is pressed.

The page is the real ui.html with a stub bridge, so the assertions are about the JS that ships.
The state fed to it is the real `Studio.purple_state()` over a real folder on disk: only the
transport between the two is stubbed.
"""
import json
import plistlib
import tempfile
import time
import zipfile
from pathlib import Path

if __name__ != '__main__':
    # A browser test that runs on import; CI runs it as `python test_purple_ui.py`.
    import unittest
    raise unittest.SkipTest('run directly: python test_purple_ui.py')

from playwright.sync_api import sync_playwright

import app as A
import core as c
import purple

tmp = tempfile.TemporaryDirectory()
c.DATA = Path(tmp.name)
studio = A.Studio()
CATALOG = json.loads((c.BASE / 'translations.json').read_text(encoding='utf-8'))

SHOTS = Path('/downloads')


def img4(path, kind):
    head = b'0\x83\x01\x00\x00\x16\x04IM4P\x16\x04' + kind.encode() + b'\x16\x19'
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(head + b'x' * 64)


folder = Path(tmp.name) / 'Purple'
img4(folder / 'iBSS.N71.img4', 'ibss')
img4(folder / 'iBEC.N71.img4', 'ibec')
img4(folder / 'diag.N71.img4', 'diag')
img4(folder / 'iBSS.N61.img4', 'ibss')
img4(folder / 'diag.N61.img4', 'diag')
img4(folder / 'iBoot.D20.img4', 'none')
img4(folder / 'diag.D20.img4', 'diag')
img4(folder / 'iBSS.J71S.img4', 'ibss')
img4(folder / 'diag.J71S.img4', 'diag')
img4(folder / 'iBSS.J71T.img4', 'ibss')
img4(folder / 'diag.J71T.img4', 'diag')

def make_ipsw(path, board='d20ap', version='16.7.16', build='20H392'):
    manifest = {'ProductVersion': version, 'ProductBuildVersion': build,
                'SupportedProductTypes': ['iPhone10,1'],
                'BuildIdentities': [{'Info': {'DeviceClass': board, 'ProductType': 'iPhone10,1'},
                                     'Manifest': {'iBSS': {'Info': {'Path': 'Firmware/dfu/iBSS.d20.RELEASE.im4p'}},
                                                  'iBEC': {'Info': {'Path': 'Firmware/dfu/iBEC.d20.RELEASE.im4p'}}}}]}
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr('BuildManifest.plist', plistlib.dumps(manifest))
        archive.writestr('Firmware/dfu/iBSS.d20.RELEASE.im4p',
                         b'0\x83\x01\x00\x00\x16\x04IM4P\x16\x04ibss\x16\x19body')
        archive.writestr('Firmware/dfu/iBEC.d20.RELEASE.im4p',
                         b'0\x83\x01\x00\x00\x16\x04IM4P\x16\x04ibec\x16\x19body')
    return str(path)


def make_ipsw_banner(path, board, version, build, banner, date):
    """An IPSW whose own iBSS prints the build and date a real one does."""
    manifest = {'ProductVersion': version, 'ProductBuildVersion': build,
                'SupportedProductTypes': ['iPhone10,1'],
                'BuildIdentities': [{'Info': {'DeviceClass': board, 'ProductType': 'iPhone10,1'},
                                     'Manifest': {'iBSS': {'Info': {'Path': 'Firmware/dfu/iBSS.' + board + '.RELEASE.im4p'}},
                                                  'iBEC': {'Info': {'Path': 'Firmware/dfu/iBEC.' + board + '.RELEASE.im4p'}}}}]}
    body = (' %s %s ' % (banner, date)).encode()
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr('BuildManifest.plist', plistlib.dumps(manifest))
        archive.writestr('Firmware/dfu/iBSS.' + board + '.RELEASE.im4p',
                         b'0\x83\x01\x00\x00\x16\x04IM4P\x16\x04ibss\x16\x19' + body)
        archive.writestr('Firmware/dfu/iBEC.' + board + '.RELEASE.im4p',
                         b'0\x83\x01\x00\x00\x16\x04IM4P\x16\x04ibec\x16\x19' + body)
    return str(path)


IPSW = make_ipsw(Path(tmp.name) / 'iPhone10,1_16.7.16_20H392_Restore.ipsw')
studio._purple['folder'] = str(folder)
studio._purple['scan'] = purple.scan(str(folder))
studio._purple['selected'] = 'n71ap'
PURPLE_STATE = studio.purple_state()

STUB = """(a)=>{
  window.__calls=[];
  window.pywebview={api:{
    state:()=>null,
    purple_open:async()=>({ok:true}),
    purple_state:async()=>a.purple,
    purple_read:async()=>{window.__calls.push(['read']);return {ok:false,reason:'absent'}},
    purple_folder:async()=>{window.__calls.push(['folder']);return {ok:false}},
    purple_rescan:async()=>({ok:true}),
    purple_select:async(k)=>{window.__calls.push(['select',k]);return {ok:true}},
    purple_pick_device:async(k)=>{window.__calls.push(['pick',k]);return {ok:true}},
    purple_start:async(b)=>{window.__calls.push(['start',b]);return {ok:true}},
    purple_cancel:async()=>{window.__calls.push(['cancel']);return {ok:true}},
    set_language:async()=>({ok:true})}};
}"""


def shot_exit_card(page, name):
    """The exit card itself: a viewport shot kept landing on the boards above it."""
    page.locator('[data-purple-exit-card]').screenshot(path=str(SHOTS / name))

failures = []
checks = []


def check(name, ok, detail=''):
    checks.append(name)
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else ' :: ' + str(detail)))
    if not ok:
        failures.append(name)


with sync_playwright() as pw:
    launch = {'headless': True, 'args': ['--no-sandbox']}
    if Path('/usr/bin/google-chrome').exists():
        launch['executable_path'] = '/usr/bin/google-chrome'
    b = pw.chromium.launch(**launch)
    ctx = b.new_context(viewport={'width': 1600, 'height': 1500}, device_scale_factor=1, bypass_csp=True)
    p = ctx.new_page()
    p.set_content(A.ui_html())
    p.evaluate(STUB, {'purple': PURPLE_STATE})
    p.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
    p.wait_for_timeout(300)
    p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
    p.evaluate("()=>{page('purple')}")
    p.evaluate("(l)=>{setLanguage(l)}", 'ar')
    p.evaluate("(s)=>{renderPurple(s)}", PURPLE_STATE)
    p.wait_for_timeout(200)

    rows = p.evaluate("()=>[...document.querySelectorAll('[data-purple-boards] .chiprow')].map(r=>r.dataset.board)")
    check('the table carries every board, including the ones with nothing',
          'n71ap' in rows and 'd321ap' in rows, rows)
    check('the complete board is selected',
          p.evaluate("()=>document.querySelector('[data-purple-boards] .chiprow[data-board=n71ap]').dataset.on") == '1')

    full = p.evaluate("()=>document.querySelector('[data-purple-boards] .chiprow[data-board=n71ap] span[data-key]').textContent")
    check('the complete row is the catalogue sentence in Arabic',
          full == CATALOG['strings']['Набор полный: {files}.']['ar'].replace('{files}', 'iBSS, iBEC, diag'), full)

    none = p.evaluate("()=>document.querySelector('[data-purple-boards] .chiprow[data-board=d321ap] span[data-key]').textContent")
    check('a board with no image says so in Arabic',
          none == CATALOG['strings']['В этой папке нет образов для этой платы.']['ar'], none)
    check('a board with no image is not selectable as complete',
          p.evaluate("()=>document.querySelector('[data-purple-boards] .chiprow[data-board=d321ap]').dataset.full") == '0')

    partial = p.evaluate("()=>document.querySelector('[data-purple-boards] .chiprow[data-board=d20ap] span[data-key]').textContent")
    check('a partial set names the file it is missing',
          'iBSS' in partial, partial)

    p.click('[data-purple-boards] .chiprow[data-board=d321ap]')
    p.wait_for_timeout(120)
    calls = p.evaluate("()=>window.__calls")
    check('pressing a row asks the bridge to select that board',
          ['select', 'd321ap'] in calls, calls)

    p.click('[data-purple-start]')
    p.wait_for_timeout(120)
    calls = p.evaluate("()=>window.__calls")
    start = [call for call in calls if call[0] == 'start']
    check('the start call carries the boot-args choice', bool(start) and start[0][1] is True, calls)

    studio._purple['selected'] = 'd321ap'
    refused = studio.purple_start()
    check('the bridge refuses a start for the board with no images',
          not refused['ok'] or (studio._purple['run'] or {}).get('reason') in ('no-ibss', 'no-diag'),
          refused)
    studio._purple['selected'] = 'n71ap'

    # A run that failed on the phone's mode: the step's own sentence is what the page shows.
    studio._purple['run'] = {'state': 'failed', 'board': 'n71ap',
                             'steps': [{'key': 'ibss', 'state': 'fail', 'reason': 'upload-failed',
                                        'fields': {'rc': 1, 'detail': 'no device'}}]}
    p.evaluate("(s)=>{renderPurple(s)}", studio.purple_state())
    p.wait_for_timeout(120)
    line = p.evaluate("()=>document.querySelector('[data-purple-state]').textContent")
    check('a failed run says why in Arabic',
          line == CATALOG['strings']['irecovery вернул код {rc}. {detail}']['ar']
          .replace('{rc}', '1').replace('{detail}', 'no device'), line)

    steps = p.evaluate("()=>[...document.querySelectorAll('[data-purple-steps] .fact-k')].map(n=>n.textContent)")
    check('the step is named in Arabic', steps and steps[0] == CATALOG['strings']['iBSS: отправка']['ar'], steps)

    # A language switch re-reads the row sentences, because each row carries its catalogue key.
    p.evaluate("(l)=>{setLanguage(l)}", 'en')
    p.evaluate("(s)=>{renderPurple(s)}", PURPLE_STATE)
    p.wait_for_timeout(150)
    en = p.evaluate("()=>document.querySelector('[data-purple-boards] .chiprow[data-board=n71ap] span[data-key]').textContent")
    check('the row sentence follows the language',
          en == CATALOG['strings']['Набор полный: {files}.']['en'].replace('{files}', 'iBSS, iBEC, diag'), en)

    # The device picker: names a technician uses, grouped, and an iPad with no row still listed.
    # It is redrawn by the language switch like every other card: it used to keep the language it
    # was built in, so an English page carried an Arabic picker until the page was left and
    # entered again. The groups are read here in the page's own language, which is English now.
    groups = p.evaluate("()=>[...document.querySelectorAll('[data-purple-device-pick] optgroup')].map(g=>g.label)")
    check('the picker is grouped into phones and iPads, in the page language',
          len(groups) == 2 and groups[0] == CATALOG['strings']['Телефоны']['en'], groups)
    options = p.evaluate("()=>[...document.querySelectorAll('[data-purple-device-pick] option')].map(o=>o.textContent)")
    check('an iPhone is listed with its board and chip',
          any(o.startswith('iPhone 8') and 'D201AP' in o and 'A11' in o for o in options), options[:4])
    check('the two dies of the 5th Gen iPad are two entries, each saying its die',
          any('J71S' in o and 'Samsung S8000' in o for o in options)
          and any('J71T' in o and 'TSMC S8003' in o for o in options),
          [o for o in options if 'J71' in o])
    check('the iPad he named carries its model numbers and chip',
          any('iPad 5th Gen (2017)' in o and 'J71S' in o and 'iPad6,11 / iPad6,12' in o and 'A9' in o
              for o in options), [o for o in options if 'iPad 5th' in o])
    check('an iPad with no row is listed and marked unsupported',
          any('iPad mini 2' in o and CATALOG['strings']['нет в таблице']['en'] in o for o in options),
          [o for o in options if 'iPad mini 2' in o])
    picked = p.evaluate("()=>{const s=document.querySelector('[data-purple-device-pick]');"
                        "const o=[...s.querySelectorAll('option')].find(x=>x.textContent.startsWith('iPhone 8'));"
                        "s.value=o.value;s.onchange();return o.textContent}")
    p.wait_for_timeout(150)
    check('choosing a device asks the bridge to pick it',
          any(call[0] == 'pick' for call in p.evaluate("()=>window.__calls")), picked)
    studio._purple['selected'] = 'n71ap'
    chosen = studio.purple_pick_device('phone:iPhone10,1')
    check('the bridge selects the board the device stands for',
          chosen['ok'] and chosen['board'] in ('d20ap', 'd201ap'), chosen)
    # An iPad whose board is in no row is listed and refused with that reason.
    ipad = studio.purple_pick_device('ipad:j85')
    check('an iPad whose board is in no row is refused as unsupported',
          not ipad['ok'] and ipad.get('reason') == 'unsupported', ipad)
    named = studio.purple_pick_device('ipad:j71s')
    check('the iPad he named is selectable and lands on its board',
          named['ok'] and named.get('board') in ('j71s', 'j71t'), named)
    refused_device = studio.purple_pick_device('ipad:j85')
    check('the bridge refuses an iPad whose board has no row',
          not refused_device['ok'] and refused_device.get('reason') == 'unsupported', refused_device)

    # The IPSW path: a board whose folder has no iBSS takes stage 1 from the file he chooses.
    p.evaluate("(l)=>{setLanguage(l)}", 'ar')
    studio._purple['ipsw'] = IPSW
    studio._purple['selected'] = 'd20ap'
    studio._purple_check_ipsw('d20ap')
    IP = studio.purple_state()
    p.evaluate("(s)=>{renderPurple(s)}", IP)
    p.wait_for_timeout(150)
    ipsw_line = p.evaluate("()=>document.querySelector('[data-purple-ipsw-line]').textContent")
    check('the chosen IPSW is named with its version',
          '16.7.16' in ipsw_line and '20H392' in ipsw_line, ipsw_line)
    status = p.evaluate("()=>document.querySelector('[data-purple-boards] .chiprow[data-board=d20ap] span[data-key]').textContent")
    check('a board whose iBSS comes from the IPSW says so in Arabic',
          status == CATALOG['strings']['В папке нет: {missing}. Из IPSW будут взяты: {from}.']['ar']
          .replace('{missing}', 'iBSS').replace('{from}', 'iBSS'), status)
    pills = p.evaluate("()=>[...document.querySelectorAll('[data-purple-boards] .chiprow[data-board=d20ap] .pill')].map(n=>n.textContent)")
    check('the row carries the iBSS-from-IPSW pill',
          CATALOG['strings']['iBSS из IPSW']['ar'] in pills, pills)
    started = studio.purple_start()
    time.sleep(0.4)
    stage = (studio._purple['run'] or {}).get('stage') or {}
    check('the start takes stage 1 from the IPSW and records the version',
          started['ok'] and stage.get('kind') == 'ipsw' and stage.get('version') == '16.7.16', stage)

    # The Arabic screen: the IPSW board selected, a complete board, and a board with nothing.
    # The run is cleared first: the start above ran against a machine with no engine, and that
    # refusal is not what this screenshot is about.
    studio._purple['run'] = None
    studio._purple['device'] = None
    IP = studio.purple_state()
    p.evaluate("(l)=>{setLanguage(l)}", 'ar')
    p.evaluate("(s)=>{renderPurple(s)}", IP)
    p.evaluate("()=>window.scrollTo(0,0)")
    p.wait_for_timeout(250)
    p.screenshot(path=str(SHOTS / 'purple-mode-ar.png'))
    check('the Arabic screenshot was written', (SHOTS / 'purple-mode-ar.png').is_file())

    # The iPad he named, selected: its name, board, model numbers and chip on the page.
    studio._purple['selected'] = 'j71s'
    IPAD = studio.purple_state()
    p.evaluate("(s)=>{renderPurple(s)}", IPAD)
    p.evaluate("()=>window.scrollTo(0,0)")
    p.wait_for_timeout(200)
    note = p.evaluate("()=>document.querySelector('[data-purple-device-note]').textContent")
    check('the selected iPad shows his name, its models and its chip',
          'iPad 5th Gen (2017)' in note and 'iPad6,11 / iPad6,12' in note and 'A9' in note, note)
    p.screenshot(path=str(SHOTS / 'purple-mode-ipad-ar.png'))
    check('the iPad screenshot was written', (SHOTS / 'purple-mode-ipad-ar.png').is_file())


    # Exit: the record lives on disk, so a run this program never made is not cleared by guesswork.
    studio._purple_record_write('1234', 'n71ap')
    REC = studio.purple_state()
    check('the boot-args record survives on disk for a later run',
          REC['record']['set'] and REC['record']['ecid'] == '1234', REC['record'])
    studio._purple_record_clear()
    check('with no record the page knows it changed nothing',
          studio.purple_state()['record']['set'] is False)

    studio._purple['selected'] = 'n71ap'
    BEFORE = studio.purple_state()
    p.evaluate("(s)=>{renderPurple(s)}", BEFORE)
    p.wait_for_timeout(150)
    check('the purple page carries an exit control',
          p.evaluate("()=>!!document.querySelector('[data-purple-exit]')"))
    check('the exit button is the catalogue sentence in Arabic',
          p.evaluate("()=>document.querySelector('[data-purple-exit]').textContent")
          == CATALOG['strings']['Выйти из purple mode']['ar'])
    check('before an exit the page says the program changed no boot-args',
          p.evaluate("()=>document.querySelector('[data-purple-record]').textContent")
          == CATALOG['strings']['Приложение не меняло boot-args: выход их не трогает.']['ar'])
    p.wait_for_timeout(150)
    shot_exit_card(p, 'purple-exit-before-ar.png')
    check('the before screenshot was written', (SHOTS / 'purple-exit-before-ar.png').is_file())

    AFTER = dict(BEFORE, exit={'state': 'done', 'reason': '', 'acknowledged': True, 'manual': 'power-home',
                               'steps': [{'key': 'read', 'state': 'ok', 'reason': '', 'fields': {}},
                                         {'key': 'bootargs', 'state': 'ok', 'reason': '', 'fields': {}},
                                         {'key': 'autoboot', 'state': 'ok', 'reason': '', 'fields': {}},
                                         {'key': 'reboot', 'state': 'ok', 'reason': '', 'fields': {}},
                                         {'key': 'after', 'state': 'ok', 'reason': 'not-confirmed', 'fields': {}}]})
    p.evaluate("(s)=>{renderPurple(s)}", AFTER)
    p.wait_for_timeout(150)
    steps = p.evaluate("()=>[...document.querySelectorAll('[data-purple-exit-steps] .fact')].length")
    check('the exit shows every step it ran', steps == 5, steps)
    verdict = p.evaluate("()=>document.querySelector('[data-purple-exit-state]').textContent")
    check('a finished exit says what was confirmed and what was not',
          verdict == CATALOG['strings']['Перезагрузка принята. Не подтверждено: что телефон вернулся в обычный режим — это видно только по его экрану.']['ar'], verdict)
    check('a confirmed reboot alone does not put the manual combination on the page',
          p.evaluate("()=>document.querySelector('[data-purple-manual]').textContent") == '')
    p.wait_for_timeout(150)
    shot_exit_card(p, 'purple-exit-after-ar.png')
    check('the after screenshot was written', (SHOTS / 'purple-exit-after-ar.png').is_file())

    ABSENT = dict(BEFORE, exit={'state': 'failed', 'reason': 'absent', 'acknowledged': False,
                                'manual': 'power-home', 'steps': []})
    p.evaluate("(s)=>{renderPurple(s)}", ABSENT)
    p.wait_for_timeout(150)
    manual = p.evaluate("()=>document.querySelector('[data-purple-manual]').textContent")
    check('a phone that does not answer gets the manual way out for its own board',
          manual == CATALOG['strings']['Выход вручную: ']['ar'] + CATALOG['strings']['Зажмите Power и Home и держите около 10 секунд, пока экран не погаснет.']['ar'], manual)

    studio._purple['selected'] = 'd321ap'
    UNKNOWN = studio.purple_state()
    UNKNOWN['exit'] = {'state': 'failed', 'reason': 'absent', 'acknowledged': False, 'manual': '', 'steps': []}
    p.evaluate("(s)=>{renderPurple(s)}", UNKNOWN)
    p.wait_for_timeout(150)
    manual = p.evaluate("()=>document.querySelector('[data-purple-manual]').textContent")
    check('a board with no recorded combination is told so, never given a generic hold',
          manual == CATALOG['strings']['Для этой платы комбинация не записана: приложение её не показывает.']['ar'], manual)


    # The bridge itself, not only the renderer: exit with no phone answering, and the record
    # that a real run leaves behind for a later exit.
    import unittest.mock as M

    def wait_exit(s):
        for _ in range(60):
            state = s.purple_state()['exit']
            if state and state['state'] != 'running':
                return state
            time.sleep(0.05)
        return s.purple_state()['exit']

    studio._purple['selected'] = 'n71ap'
    studio._purple['exit'] = None
    with M.patch.object(purple, 'read_device', return_value={'ok': False, 'reason': 'absent'}):
        started = studio.purple_exit()
        OUT = wait_exit(studio)
    check('an exit with no phone answering fails with the reason and the manual way out',
          started.get('ok') and OUT['state'] == 'failed' and OUT['reason'] == 'absent'
          and OUT['manual'] == 'power-home', OUT)

    studio._purple['exit'] = None
    studio._purple_record_clear()
    plan_ok = {'ok': True, 'reason': '', 'steps': [{'key': 'bootargs', 'commands': [['-c', 'setenvnp boot-args usbserial=enable']]}]}
    with M.patch.object(purple, 'read_device', return_value={'ok': True, 'mode': 'DFU', 'board': 'N71AP', 'ecid': '4242'}), \
         M.patch.object(purple, 'plan', return_value=plan_ok), \
         M.patch.object(purple, 'run', side_effect=lambda root, steps, emit, **kw: (emit('step', {'key': 'bootargs', 'state': 'ok', 'reason': '', 'fields': {}}), {'ok': True, 'reason': '', 'steps': []})[1]):
        studio.purple_start()
        for _ in range(60):
            if studio.purple_state()['record']['set']:
                break
            time.sleep(0.05)
    REC2 = studio.purple_state()['record']
    check('a run that writes boot-args leaves the record a later exit reads',
          REC2['set'] and REC2['ecid'] == '4242', REC2)
    studio._purple_record_clear()


    # A borrowed diag: the chain picks the die match, and the pair on the page comes from the
    # IPSW the run would actually use, read out of the payloads themselves.
    import shutil
    gen = Path(tmp.name) / 'gen'
    gen.mkdir(exist_ok=True)
    shutil.copy(folder / 'iBSS.N71.img4', gen / 'iBSS.N69.img4')
    for name in ('diag.N71m.img4', 'diag.N66m.img4'):
        head = b'0\x83\x01\x00\x00\x16\x04IM4P\x16\x04diag\x16\x19'
        (gen / name).write_bytes(head + b' factory_n71_pvt N71Casaval17C315aa EFI BuildEng 2015/08/14 0' + b'x' * 64)
    old_ipsw = make_ipsw_banner(Path(tmp.name) / 'iPhone8,4_9.3.5_13G36_Restore.ipsw', 'n69ap',
                                '9.3.5', '13G36', 'iBoot-2817.60.2', '2016/08/10')
    new_ipsw = make_ipsw_banner(Path(tmp.name) / 'iPhone8,4_15.7.9_19H365_Restore.ipsw', 'n69ap',
                                '15.7.9', '19H365', 'iBoot-7459.202.8', '2023/04/01')

    def set_ipsws(paths):
        studio._purple_ipsws_path().write_text(json.dumps(paths), encoding='utf-8')
        studio._purple['gen_cache'] = {}
        studio._purple['choice_cache'] = {}

    studio._purple['folder'] = str(gen)
    studio._purple['scan'] = purple.scan(str(gen))
    studio._purple['selected'] = 'n69ap'
    studio._purple['ipsw'] = new_ipsw
    studio._purple['ipsw_info'] = None
    set_ipsws([old_ipsw, new_ipsw])
    GEN = studio.purple_state()
    row = [r for r in GEN['boards'] if r['board'] == 'n69ap'][0]
    check('a board with no diag borrows the die match first',
          row.get('diag_from') == 'n71m' and row.get('diag_why') == 'same-die', row.get('diag_from'))
    check('the borrowed row still says it was not tested',
          'На телефоне не проверено' in row.get('status_key', ''), row.get('status_key'))
    check('the run states the oldest IPSW for the board, with how many were compared',
          (GEN['ipsw_choice'] or {}).get('version') == '9.3.5' and (GEN['ipsw_choice'] or {}).get('count') == 2,
          GEN['ipsw_choice'])
    stage1 = (GEN['generation'] or {}).get('stage1') or {}
    check('the stage 1 build beside the diag is the one from the IPSW the run would use',
          stage1.get('build') == 'iBoot-2817.60.2' and stage1.get('date') == '2016-08-10', stage1)
    check('the diag side carries its own build and date',
          (GEN['generation'] or {}).get('diag', {}).get('tag') == 'N71Casaval17C315aa'
          and (GEN['generation'] or {}).get('diag', {}).get('date') == '2015-08-14', GEN['generation'])
    check('a one-year gap is measured and is not a warning',
          (GEN['generation'] or {}).get('gap', {}).get('known') is True
          and (GEN['generation'] or {}).get('gap', {}).get('far') is False, GEN['generation'])

    p.evaluate("(l)=>{setLanguage(l)}", 'ar')
    p.evaluate("(s)=>{renderPurple(s)}", GEN)
    p.wait_for_timeout(200)
    line = p.evaluate("()=>document.querySelector('[data-purple-generation]').textContent")
    check('the page puts the two builds side by side, from the same pair',
          'N71Casaval17C315aa' in line and '2015-08-14' in line
          and 'iBoot-2817.60.2' in line and '2016-08-10' in line, line)
    check('no warning when the two are close', p.evaluate("()=>document.querySelector('[data-purple-generation-warn]').textContent") == '')
    pick = p.evaluate("()=>document.querySelector('[data-purple-ipsw-choice]').textContent")
    want = CATALOG['strings']['Из {count} IPSW для этой платы взят самый старый: iOS {version} ({build}).']['ar']
    check('the page says which IPSW it chose and why',
          pick == want.replace('{count}', '2').replace('{version}', '9.3.5').replace('{build}', '13G36'), pick)

    # One IPSW only, and it is much newer than the diag: the pair is real and the gap is a warning.
    set_ipsws([new_ipsw])
    ONLY = studio.purple_state()
    only_stage1 = (ONLY['generation'] or {}).get('stage1') or {}
    check('with one IPSW the stage 1 shown is that IPSW\'s own build',
          only_stage1.get('build') == 'iBoot-7459.202.8' and only_stage1.get('date') == '2023-04-01', only_stage1)
    check('an eight-year gap is far', (ONLY['generation'] or {}).get('gap', {}).get('far') is True, ONLY['generation'])
    p.evaluate("(s)=>{renderPurple(s)}", ONLY)
    p.wait_for_timeout(200)
    warn = p.evaluate("()=>document.querySelector('[data-purple-generation-warn]').textContent")
    check('a wide gap is warned about, not hidden',
          warn == CATALOG['strings']['Поколения далеко друг от друга: между diag и iBSS {years} лет. DeviceTree может не подойти.']['ar'].replace('{years}', '8'), warn)
    p.locator('[data-purple-start]').locator('xpath=ancestor::div[contains(@class,"card")][1]').screenshot(
        path=str(SHOTS / 'purple-generation-ar.png'))
    check('the generation screenshot was written', (SHOTS / 'purple-generation-ar.png').is_file())

    # A payload with no date is unmeasurable, and the page says so instead of calling it aligned.
    nodate = make_ipsw(Path(tmp.name) / 'iPhone8,4_15.7.9_nodate.ipsw', board='n69ap',
                       version='15.7.9', build='19H365')
    set_ipsws([nodate])
    NODATE = studio.purple_state()
    check('a stage 1 with no date makes the gap unmeasurable',
          (NODATE['generation'] or {}).get('gap', {}).get('known') is False, NODATE['generation'])
    p.evaluate("(s)=>{renderPurple(s)}", NODATE)
    p.wait_for_timeout(150)
    said = p.evaluate("()=>document.querySelector('[data-purple-generation-warn]').textContent")
    check('an unreadable date is said out loud, never passed as aligned',
          said == CATALOG['strings']['Поколения не измерены: в одном из образов нет даты.']['ar'], said)

    # The bridge: a run on a borrowed row takes stage 1 from the oldest IPSW, not from the folder.
    set_ipsws([nodate])
    studio._purple['run'] = None
    with M.patch.object(purple, 'read_device', return_value={'ok': True, 'mode': 'DFU', 'board': 'N69AP', 'ecid': '778'}), \
         M.patch.object(purple, 'plan', return_value={'ok': True, 'reason': '', 'steps': [{'key': 'ibss'}]}), \
         M.patch.object(purple, 'run', return_value={'ok': True, 'reason': '', 'steps': []}), \
         M.patch.object(studio, '_write') as wrote:
        studio.purple_start()
        for _ in range(60):
            if (studio.purple_state()['run'] or {}).get('state') in ('done', 'failed'):
                break
            time.sleep(0.05)
    lines = [str(call.args[0]) if call.args else '' for call in wrote.call_args_list]
    check('a run whose dates cannot be read says so in the log, never as aligned',
          any('Поколения не измерены' in line or 'cannot be measured' in line for line in lines), lines)

    set_ipsws([old_ipsw, new_ipsw])
    studio._purple['ipsw'] = new_ipsw
    studio._purple['exit'] = None
    studio._purple['run'] = None
    plan_ok2 = {'ok': True, 'reason': '', 'steps': [{'key': 'ibss'}, {'key': 'diag'}]}
    with M.patch.object(purple, 'read_device', return_value={'ok': True, 'mode': 'DFU', 'board': 'N69AP', 'ecid': '777'}), \
         M.patch.object(purple, 'plan', return_value=plan_ok2), \
         M.patch.object(purple, 'run', return_value={'ok': True, 'reason': '', 'steps': []}):
        started = studio.purple_start()
        for _ in range(60):
            if (studio.purple_state()['run'] or {}).get('state') in ('done', 'failed'):
                break
            time.sleep(0.05)
    RUN = studio.purple_state()['run'] or {}
    check('a borrowed run takes stage 1 from the oldest IPSW and records which one',
          (RUN.get('ipsw_choice') or {}).get('version') == '9.3.5'
          and (RUN.get('stage') or {}).get('version') == '9.3.5', {'choice': RUN.get('ipsw_choice'), 'stage': RUN.get('stage')})
    check('the run pairs the diag with the iBSS of the IPSW it actually used',
          ((RUN.get('generation') or {}).get('stage1') or {}).get('build') == 'iBoot-2817.60.2', RUN.get('generation'))

    b.close()

print('\n%d checks, %d failed' % (len(checks), len(failures)))
if failures:
    raise SystemExit('failed: ' + ', '.join(failures))
