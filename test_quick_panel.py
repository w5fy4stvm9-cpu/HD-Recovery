"""The two new panels on a rendered page: what they print, and what they refuse to print.

These are the checks a screenshot cannot keep making by hand. The charging card must show the
four numbers with their units and the moment they were read, must leave a number the phone did
not send as a dash with the reason beside it, and must never print the tool's own words on the
reading line. The DFU panel must show the span, the interruptions and the two observed intervals,
must say how often the probe ran, and must name no part and no cause. Both must be legible in
Arabic and English with no Russian left on screen.
"""
import re
import unittest

import app as A
from app import ui_html

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover - the build image has it
    sync_playwright = None

FIELDS = {'product': 'iPhone13,2', 'version': '27.2', 'build': '24B119', 'serial': 'DNPDD2620F00',
          'battery': '87', 'storage_total': '64000000000', 'storage_free': '21000000000',
          'name': 'iPhone 12'}

POWER = {'state': 'reported', 'mode': 'booted', 'at': '2026-12-30T09:41:12',
         'fields': {'current_ma': {'value': -412, 'unit': 'mA', 'key': 'InstantAmperage',
                                   'source': 'entry:AppleSmartBattery'},
                    'voltage_mv': {'value': 4013, 'unit': 'mV', 'key': 'Voltage',
                                   'source': 'entry:AppleSmartBattery'},
                    'temperature_c': {'value': 30.12, 'unit': 'C', 'key': 'Temperature',
                                      'source': 'entry:IOPMPowerSource'},
                    'cycle_count': {'value': 214, 'unit': '', 'key': 'CycleCount',
                                    'source': 'entry:AppleSmartBattery'}},
         'missing_fields': [], 'charging': False, 'external': True, 'fully_charged': False,
         'direction': 'discharging', 'charge_percent': 87, 'cycle_count': 214,
         'design_capacity': 3110, 'full_charge_capacity': 2960, 'capacity_ratio': 95,
         'temperature': 3012, 'temperature_celsius': 30.12, 'voltage': 4013, 'amperage': -412,
         'source': 'entry:AppleSmartBattery', 'layout': 'flat', 'missing': []}

POWER_THIN = dict(POWER, fields={'cycle_count': {'value': 709, 'unit': '', 'key': 'CycleCount',
                                                'source': 'entry:AppleSmartBattery'}},
                  missing_fields=[{'name': 'current_ma', 'key': 'InstantAmperage', 'reason': 'not_in_entry'},
                                  {'name': 'voltage_mv', 'key': 'Voltage', 'reason': 'not_in_entry'}],
                  direction='', charging=None, cycle_count=709, missing=['design_capacity',
                  'full_charge_capacity', 'temperature', 'voltage', 'amperage'])

POWER_SILENT = {'state': 'empty', 'mode': 'booted', 'at': '2026-12-30T09:41:12', 'fields': {},
                'missing_fields': [{'name': 'current_ma', 'key': 'InstantAmperage', 'reason': 'no_answer'}],
                'reason': 'idevicediagnostics exit 1', 'charge_percent': 87, 'missing': []}

DFU = {'mode': 'dfu', 'in_dfu': True, 'elapsed': 5.0, 'stale': False, 'interruptions': 2,
       'spans_seen': 2, 'shortest': 1.0, 'longest': 8.0, 'last_span': 1.0, 'gaps': 0,
       'gap_at': '', 'started_at': '2026-12-30T09:40:00', 'since': '2026-12-30T09:41:00',
       'last_at': '2026-12-30T09:41:05', 'sample_seconds': 1.0, 'samples': 5}

CYR = re.compile(r'[\u0400-\u04FF]')
# Words that would turn a reading into a diagnosis. The panel says what it saw, nothing else.
PARTS = ('NAND', 'PMIC', 'Tristar', 'Hydra', 'U2', 'battery', 'Batterie', 'Batería', 'البطارية')


def state(mode='booted', power=None, dfu=None):
    studio = A.Studio()
    if mode == 'booted':
        studio._device_details = {'state': 'ok', 'fields': dict(FIELDS), 'mode': 'booted',
                                  'at': '2026-12-30T09:41:10', 'model_name': 'iPhone 12',
                                  'chip': 'A14'}
    value = studio.state()
    value['watch'] = {'mode': mode}
    value['power'] = power
    if dfu:
        value['dfu'] = dfu
    return value


@unittest.skipIf(sync_playwright is None, 'needs a browser')
class Panels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(headless=True, args=['--no-sandbox'],
                                             executable_path='/usr/bin/google-chrome')

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def setUp(self):
        self.ctx = self.browser.new_context(viewport={'width': 1400, 'height': 1200}, bypass_csp=True)
        self.page = self.ctx.new_page()
        self.errors = []
        self.page.on('pageerror', lambda e: self.errors.append(str(e)))
        self.page.set_content(ui_html())
        self.page.evaluate("window.pywebview={api:{state:()=>null,power_watch:async()=>null,"
                           "power_read:async()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
        self.page.wait_for_timeout(150)
        self.page.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")

    def tearDown(self):
        self.ctx.close()

    def paint(self, value, lang, view):
        self.page.evaluate("(l)=>setLanguage(l)", lang)
        self.page.evaluate("(v)=>page(v)", view)
        self.page.evaluate("()=>{document.querySelectorAll('[data-sig]').forEach(e=>e.removeAttribute('data-sig'))}")
        self.page.evaluate("(s)=>render(s)", value)
        self.page.wait_for_timeout(150)

    def text(self, selector):
        return ' '.join(self.page.evaluate("(sel)=>{const e=document.querySelector(sel);"
                                           "return e?e.innerText:''}", selector).split())

    def test_the_charging_card_prints_the_four_numbers_with_units_and_its_moment(self):
        self.paint(state('booted', POWER), 'en', 'device')
        card = self.text('[data-power-cards]')
        self.assertIn('-412 mA', card)
        self.assertIn('discharging', card)
        self.assertIn('30.12 °C', card)
        self.assertIn('214', card)
        self.assertIn('4013 mV', card)
        self.assertIn('09:41:12', card)
        self.assertIn('Normal mode', card)

    def test_a_number_the_phone_did_not_send_is_a_dash_with_its_reason(self):
        self.paint(state('booted', POWER_THIN), 'en', 'device')
        card = self.text('[data-power-cards]')
        self.assertIn('Current —', card)
        self.assertIn('Voltage —', card)
        self.assertIn('709', card)
        self.assertIn('did not report', card)
        self.assertIn('current', card.split('did not report')[1])

    def test_a_phone_that_did_not_answer_says_so_without_the_tools_words(self):
        self.paint(state('booted', POWER_SILENT), 'en', 'device')
        card = self.text('[data-power-cards]')
        self.assertIn('did not answer the battery request', card)
        self.assertNotIn('idevicediagnostics', card)
        # The tool's own words are still reachable, in the tooltip where identifiers belong.
        title = self.page.evaluate("()=>{const p=document.querySelector('[data-power-cards] p.small');"
                                   "return p?p.title:''}")
        self.assertIn('idevicediagnostics', title)

    def test_the_dfu_panel_counts_what_the_probe_saw_and_says_how_often_it_ran(self):
        self.paint(state('dfu', None, DFU), 'en', 'dashboard')
        panel = self.text('[data-dfu-timer]')
        self.assertIn('DFU stability', panel)
        self.assertIn('5 s', panel)
        self.assertIn('2', panel)
        self.assertIn('1 s', panel)
        self.assertIn('8 s', panel)
        self.assertIn('every 1 s', panel)
        self.assertIn('no cause is named', panel)
        self.assertTrue(self.page.evaluate("()=>!document.querySelector('[data-dfu-timer]').hidden"))

    def test_the_dfu_panel_names_no_part(self):
        for lang in ('en', 'ar'):
            self.paint(state('dfu', None, DFU), lang, 'dashboard')
            panel = self.text('[data-dfu-timer]')
            for word in PARTS:
                self.assertNotIn(word, panel, f'{word} on the DFU panel in {lang}')

    def test_the_dfu_panel_is_absent_in_every_other_mode(self):
        for mode in ('booted', 'recovery', 'absent'):
            self.paint(state(mode, POWER if mode == 'booted' else None, DFU), 'en', 'dashboard')
            hidden = self.page.evaluate("()=>document.querySelector('[data-dfu-timer]').hidden")
            self.assertTrue(hidden, f'the DFU panel is on screen in {mode}')

    def test_no_russian_is_left_on_either_panel(self):
        for lang in ('ar', 'en'):
            self.paint(state('dfu', None, DFU), lang, 'dashboard')
            self.assertFalse(CYR.search(self.text('[data-dfu-timer]')), lang)
            self.paint(state('booted', POWER), lang, 'device')
            self.assertFalse(CYR.search(self.text('[data-power-cards]')), lang)

    def test_the_refresh_button_asks_for_a_reading(self):
        # The only new control on either panel. Pressed, it must reach the bridge; a button that
        # does nothing is the dead control this program has shipped before.
        self.page.evaluate("()=>{window.__asked=0;window.pywebview.api.power_read=async()=>{window.__asked++}}")
        self.paint(state('booted', POWER), 'en', 'device')
        pressed = self.page.evaluate("()=>{const b=[...document.querySelectorAll('[data-power-cards] button')]"
                                     ".find(x=>x.textContent.trim()==='Refresh');if(!b)return 0;b.click();return 1}")
        self.assertEqual(pressed, 1, 'no Refresh button on the charging card')
        self.page.wait_for_timeout(150)
        self.assertEqual(self.page.evaluate("()=>window.__asked"), 1)

    def test_the_live_reading_runs_only_where_it_is_shown(self):
        asked = []
        self.page.evaluate("()=>{window.__watch=[];window.pywebview.api.power_watch=async(on)=>{window.__watch.push(on)}}")
        for view in ('dashboard', 'device', 'firmware'):
            self.page.evaluate("(v)=>page(v)", view)
        # The card is on the device page; the dashboard shows the DFU panel, not this one.
        self.assertEqual(self.page.evaluate("()=>window.__watch"), [False, True, False])

    def test_the_page_reports_no_script_error(self):
        self.paint(state('booted', POWER), 'en', 'device')
        self.paint(state('dfu', None, DFU), 'en', 'dashboard')
        self.assertEqual([e for e in self.errors if 'render' in e], [])


if __name__ == '__main__':
    unittest.main()
