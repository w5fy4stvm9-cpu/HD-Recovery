"""The panel in the app's own page: one component per state, and the write lock's four stages.

The payloads come from `ibootenv` through its read path (the console's runner stubbed, because
there is no iPhone here), and the page is `ui.html` exactly as the app ships it. Each state is
asserted to switch to its own component and to leave nothing empty, because "it shows a
sentence" and "the area is not a blank box" are different claims.
"""
import tempfile
import unittest
from pathlib import Path

import app as A
import core as c
import ibootenv

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # a machine without the browser package still runs the rest of the suite
    sync_playwright = None

GETENV = """\
] getenv
 config_board = 'd53gAP'
 loadaddr = '0x80000000'
 boot-command = 'fsboot'
P auto-boot = 'false'
P boot-args = '-v keepsyms=1 debug=0x2014e'
 boot-breadcrumbs = '0x1f'
"""

IDENTITY = {'CPID': '0x8030', 'BDID': '0x0C', 'ECID': '0x0016691126F0802E', 'CPRV': '0x11',
            'CPFM': '0x03', 'SCEP': '0x01', 'IBFL': '0x3C', 'SRTG': 'IBOOT-4479.0.0.100.4',
            'NONC': 'aabbccdd' * 8, 'SNON': 'N/A', 'SRNM': 'F17ABCDEFGHI',
            'PRODUCT': 'iPhone13,2', 'MODEL': 'd53gAP', 'NAME': 'iPhone 12'}


def runner(reply, rc=0):
    return lambda tool, args, timeout: (rc, reply, 'STATUS: sent:plain received:yes window:1500')


# One engine root, as the app has: both tools are spawned from the same folder, so both
# commands carry the same path shape. Nothing in the code normalises a path for display.
ENGINE = 'C:/Users/bench/AppData/Local/HDRecovery/engine'


def read(reply=GETENV, identity=IDENTITY, mode='recovery', rc=0):
    return ibootenv.read(ENGINE, mode=mode, runner=runner(reply, rc), identity=identity,
                         identity_argv=[ENGINE + '/deps/bin/irecovery.exe', '-q'])


def payloads():
    """One panel per state, built by the same functions the app calls."""
    ok = read()
    document = ibootenv.document(ok, when=None)
    # The earlier read differs in two ways: a boot-args value that changed, and an AP nonce
    # that changed - the two things the diff strip and the nonce line report.
    earlier = ibootenv.document(read(GETENV.replace("boot-args = '-v keepsyms=1 debug=0x2014e'",
                                                    "boot-args = '-v'"),
                                     identity={**IDENTITY, 'NONC': '11223344' * 8}), when=None)
    change = ibootenv.diff(document, earlier, '20261230-073004.json')
    panel_ok = ibootenv.panel(ok, change, ibootenv.nonce_change(earlier, document, 'C:/x/20261230-073004.json'))
    panel_ok['gate'] = ibootenv.gate(document, earlier)

    def named_but_silent(tool, args, timeout):
        if args[1] in ('getenv', 'printenv'):
            return 0, '] getenv\n auto-boot\n boot-args\n', 'STATUS: received:yes'
        return 0, 'getenv: not allowed\n', 'STATUS: received:yes'

    empty = ibootenv.read('/engine', mode='recovery', runner=named_but_silent, identity=IDENTITY)
    restricted = read('getenv: not allowed\n')
    failed = read('', rc=3)
    # A phone in Normal mode answers nothing: the identity block has no rows to show.
    blocked = read(mode='booted', identity={})
    return {
        'ok': panel_ok,
        'restricted': ibootenv.panel(restricted),
        'empty': ibootenv.panel(empty),
        'failed': ibootenv.panel(failed),
        'blocked': ibootenv.panel(blocked),
    }


@unittest.skipIf(sync_playwright is None, 'needs a browser')
class OneComponentPerState(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        c.DATA = Path(cls.tmp.name)
        cls.studio = A.Studio()
        cls.base = cls.studio.state()
        cls.panels = payloads()
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(headless=True, args=['--no-sandbox'],
                                             executable_path='/usr/bin/google-chrome')
        cls.ctx = cls.browser.new_context(viewport={'width': 1400, 'height': 1400}, bypass_csp=True)
        cls.page = cls.ctx.new_page()
        cls.page.set_content(A.ui_html())
        cls.page.evaluate("window.pywebview={api:{state:()=>null,iboot_env:async()=>null,"
                          "iboot_env_export:async()=>null,iboot_env_open:async()=>null}};"
                          "window.dispatchEvent(new Event('pywebviewready'))")
        cls.page.wait_for_timeout(200)
        cls.page.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        cls.page.evaluate("()=>{page('boot')}")

    @classmethod
    def tearDownClass(cls):
        cls.ctx.close()
        cls.browser.close()
        cls.pw.stop()
        cls.tmp.cleanup()

    def render(self, state, mode='recovery'):
        payload = dict(self.base)
        payload['watch'] = {'mode': mode}
        payload['iboot_env'] = self.panels[state]
        self.page.evaluate("()=>{window.__envLast=null}")
        self.page.evaluate("(s)=>{render(s)}", payload)
        return self.page.evaluate(
            "()=>{const seen=[];for(const el of document.querySelectorAll('[data-env-view]'))"
            "{if(!el.hidden)seen.push({view:el.dataset.envView,text:el.innerText.replace(/\\s+/g,' ').trim()})}"
            "return {seen:seen,state:document.querySelector('[data-env-state]').innerText.trim()}}")

    def test_each_state_switches_to_its_own_component_and_leaves_nothing_empty(self):
        for state in ('ok', 'restricted', 'empty', 'failed', 'blocked'):
            with self.subTest(state=state):
                got = self.render(state, 'booted' if state == 'blocked' else 'recovery')
                self.assertEqual(len(got['seen']), 1, got['seen'])
                self.assertEqual(got['seen'][0]['view'], state)
                self.assertTrue(got['seen'][0]['text'], 'the %s component is empty' % state)
                self.assertTrue(got['state'], 'the state line is empty')

    def test_a_refusal_shows_the_phones_own_line_in_its_own_box(self):
        got = self.render('restricted')
        text = self.page.evaluate(
            "()=>{const b=document.querySelector('[data-env-said]');"
            "return b&&!b.hidden?b.textContent:''}")
        self.assertEqual(text.strip(), 'getenv: not allowed')
        self.assertIn('getenv: not allowed', got['seen'][0]['text'])

    def test_the_ok_state_carries_the_three_layers(self):
        got = self.render('ok')
        text = got['seen'][0]['text']
        self.assertIn('CPID', self.page.evaluate(
            "()=>document.querySelector('[data-env-identity]').innerText"))
        self.assertIn('auto-boot', text)
        self.assertIn('boot-breadcrumbs', text)
        self.assertIn('20261230-073004.json', text)

    def test_the_commands_are_shown_as_the_engine_ran_them(self):
        self.render('ok')
        shown = self.page.evaluate(
            "()=>{const el=document.querySelector('[data-env-cmd]');return el&&!el.hidden?el.textContent:''}")
        self.assertIn('irecovery.exe -q', shown)
        self.assertIn('-c getenv', shown)
        self.assertEqual(len(shown.splitlines()), 2)

    def test_the_identity_block_copies_its_rows_as_label_equals_value(self):
        self.render('ok')
        text = self.page.evaluate(
            "()=>Array.from(document.querySelectorAll('[data-env-identity] .env-pair .env-text'))"
            ".map(el=>el.textContent.replace(' = ','=')).join('\\n')")
        self.assertIn('CPID=0x8030', text)
        self.assertIn('ECID=0x0016691126F0802E', text)
        self.assertNotIn(' = ', text)
        self.assertFalse(self.page.evaluate(
            "()=>document.querySelector('[data-env-copy-identity]').disabled"))

    def test_a_changed_nonce_says_so_with_the_time_of_the_earlier_read(self):
        self.render('ok')
        line = self.page.evaluate(
            "()=>{const el=document.querySelector('[data-env-nonce]');return el&&!el.hidden?el.innerText.replace(/\\s+/g,' ').trim():''}")
        self.assertTrue(line, 'the nonce change line is hidden')
        self.assertIn('2026-12-30', line)
        self.assertNotIn('random', line.lower())
        self.assertNotIn('RNG', line)
        self.assertFalse(self.page.evaluate(
            "()=>document.querySelector('[data-env-nonce-open]').hidden"))

    def test_the_write_lock_shows_its_four_stages_and_stays_shut(self):
        self.render('ok')
        stages = self.page.evaluate(
            "()=>Array.from(document.querySelectorAll('[data-gate-stage]')).map("
            "el=>({stage:el.dataset.gateStage,state:el.dataset.state,"
            "text:el.innerText.replace(/\\s+/g,' ').trim()}))")
        self.assertEqual([row['stage'] for row in stages],
                         ['ecid', 'confirm', 'write', 'readback'])
        self.assertTrue(all(row['text'] for row in stages), stages)
        self.assertEqual(stages[0]['state'], 'ok')
        self.assertIn('0016691126F0802E', stages[0]['text'])
        locked = self.page.evaluate(
            "()=>({field:document.getElementById('gate-confirm').disabled,"
            "button:document.querySelector('[data-gate-write]').disabled})")
        self.assertEqual(locked, {'field': True, 'button': True})


if __name__ == '__main__':
    unittest.main()
