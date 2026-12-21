"""The device details panel: four named groups of rows, every field still there, no sentence in a cell.

He shows this card to a customer, so the rules here are the ones that would embarrass him:
a boolean is a word in the reader's language and never `true`/`false`, nothing a read did not
produce is printed as though it were a reading, and a value cell holds a value or a dash - never
a sentence about the app. The panel's shape is checked too: it is stacked group tables, not four
equal columns of label/value pairs, which reads as a form rather than a bench tool's report.
"""
import json
import unittest

import core as c
import extensions as x
from app import ui_html

try:
    from playwright.sync_api import sync_playwright
except ImportError:                                    # the suite still runs without a browser
    sync_playwright = None

CATALOG = json.loads((c.BASE / 'translations.json').read_text(encoding='utf-8'))['strings']

FIELDS = {
    'name': 'iPhone', 'product': 'iPhone13,2', 'version': '27.2', 'build': '24B119',
    'serial': 'DNPDD2620F00', 'ecid': '8255219204468000', 'model_number': 'MGHN3',
    'region': 'VC/A', 'locale': 'en_EG', 'timezone': 'Africa/Cairo',
    'wifi': 'FC:66:CF:18:66:B7', 'bluetooth': 'FC:66:CF:10:AD:63',
    'imei': '353045111597868', 'imei2': '353045112130651', 'meid': '35304511159786',
    'iccid': '89012604123456789012', 'iccid2': '89012604123456789999',
    'baseband': '8.10.01', 'activation': 'Activated', 'network': '602-01',
    'carrier': 'Bell 73.0', 'carrier_id': 'com.apple.Bell_ca',
    'sim_status': 'Готова', 'carrier_lock': 'Заблокирован: телефон не принимает эту сим-карту',
    'cpu': 'arm64', 'hardware': 'D53gAP', 'password_protected': 'false',
    'storage_total': '64000000000', 'storage_free': '1060000000', 'battery': '82',
}
STATE = {'device': {'name': 'iPhone'},
         'device_details': {'state': 'ok', 'message': '', 'udid': 'd1a6370e', 'fields': FIELDS,
                            'closed': dict(x.CLOSED_FIELDS), 'model_name': 'iPhone 12'}}
SHOW = ("Array.from(document.querySelectorAll('.page')).forEach(e=>{e.hidden=(e.dataset.view!=='device')});"
        "document.querySelector('[data-details-panel]').hidden=false;")
FIELDS_ON_THE_PAGE = {'name', 'model_name', 'product', 'model_number', 'serial', 'ecid',
                      'imei', 'imei2', 'meid', 'iccid', 'iccid2', 'sim_status',
                      'carrier_lock', 'carrier', 'network', 'wifi', 'bluetooth', 'baseband',
                      'activation', 'region', 'timezone', 'password_protected', 'version',
                      'build', 'cpu', 'hardware', 'storage_total', 'storage_free', 'battery'}
GROUPS = ['Опознание', 'Радио и сеть', 'Активация и регион', 'Оборудование и память']
RAW = ('true', 'false', 'True', 'False', 'None', 'null', '[]', '{}', 'NaN')


@unittest.skipIf(sync_playwright is None, 'needs a browser')
class DeviceTable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(headless=True, args=['--no-sandbox'],
                                             executable_path='/usr/bin/google-chrome')

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def page(self, language, fields=None, state_extra=None):
        ctx = self.browser.new_context(viewport={'width': 1400, 'height': 1000}, bypass_csp=True)
        p = ctx.new_page()
        p.set_content(ui_html())
        p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
        p.wait_for_timeout(150)
        p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        p.evaluate("(c)=>setLanguage(c)", language)
        p.evaluate(SHOW)
        state = json.loads(json.dumps(STATE))
        state['device_details']['fields'] = dict(fields if fields is not None else FIELDS)
        if state_extra:
            state.update(state_extra)
        p.evaluate("(s)=>{renderIdentity(s);renderDetailsPanel(s)}", state)
        p.wait_for_timeout(200)
        return ctx, p

    def test_the_panel_is_four_named_groups_of_rows(self):
        for language in ('ar', 'en'):
            ctx, p = self.page(language)
            try:
                info = p.evaluate("()=>{const g=Array.from(document.querySelectorAll('[data-details-body] .dtable-group'));"
                                  "return {groups:g.length,"
                                  "heads:g.map(e=>e.querySelector('.dtable-head').textContent),"
                                  "tables:document.querySelectorAll('[data-details-body] table.dtable-body').length,"
                                  "rows:document.querySelectorAll('[data-details-body] tr[data-key]').length}}")
                self.assertEqual(info['groups'], 4)
                self.assertEqual(info['tables'], 4)
                self.assertEqual(info['heads'], [CATALOG[k][language] for k in GROUPS])
                self.assertGreaterEqual(info['rows'], 25)
            finally:
                ctx.close()

    def test_every_field_that_was_on_the_page_is_still_on_it(self):
        ctx, p = self.page('ar')
        try:
            keys = set(p.evaluate("()=>Array.from(document.querySelectorAll('[data-details-body] tr[data-key]'))"
                                  ".map(e=>e.dataset.key)"))
        finally:
            ctx.close()
        self.assertEqual(sorted(FIELDS_ON_THE_PAGE - keys), [])

    def test_eid_and_seid_are_not_rows(self):
        # Neither is in any source this program reads: no lockdown domain carries them and the
        # eUICC/Secure Element is not a service libimobiledevice speaks. A field that can never
        # be filled is a dash he has to explain, so it is not a field here.
        ctx, p = self.page('en')
        try:
            keys = p.evaluate("()=>Array.from(document.querySelectorAll('[data-details-body] tr[data-key]'))"
                              ".map(e=>e.dataset.key)")
            card = p.evaluate("()=>document.querySelector('[data-identity-rows]').textContent")
        finally:
            ctx.close()
        self.assertNotIn('eid', keys)
        self.assertNotIn('seid', keys)
        self.assertNotIn('EID', card)
        self.assertNotIn('SEID', card)

    def test_a_boolean_is_a_word_in_the_readers_language(self):
        for language, yes, no in (('ar', CATALOG['Да']['ar'], CATALOG['Нет']['ar']),
                                  ('en', 'Yes', 'No')):
            for raw, expected in (('true', yes), ('false', no)):
                fields = dict(FIELDS, password_protected=raw)
                ctx, p = self.page(language, fields)
                try:
                    value = p.evaluate("()=>document.querySelector('[data-details-body] "
                                       "tr[data-key=password_protected] .dtable-v bdi').textContent")
                finally:
                    ctx.close()
                self.assertEqual(value, expected, (language, raw))

    def test_a_boolean_the_phone_did_not_answer_is_a_dash(self):
        for raw in ('', None, 'unknown'):
            fields = dict(FIELDS, password_protected=raw)
            ctx, p = self.page('ar', fields)
            try:
                value = p.evaluate("()=>document.querySelector('[data-details-body] "
                                   "tr[data-key=password_protected] .dtable-v bdi').textContent")
            finally:
                ctx.close()
            self.assertEqual(value, '\u2014', raw)

    def test_no_value_cell_holds_a_sentence(self):
        # The complaint that started this: thirty cells all reading «غير متاح في هذا الوضع».
        # A value column carries values or dashes; the reason belongs in the tooltip and the log.
        for language in ('ar', 'en'):
            for fields in (FIELDS, {}, {'name': 'iPhone'}):
                ctx, p = self.page(language, fields)
                try:
                    cells = p.evaluate("()=>Array.from(document.querySelectorAll('[data-details-body] .dtable-v'))"
                                       ".map(e=>({text:(e.querySelector('bdi')||e).textContent.trim(), title:e.getAttribute('title')||''}))")
                finally:
                    ctx.close()
                for cell in cells:
                    text = cell['text']
                    self.assertTrue(text == '\u2014' or ' ' not in text or len(text.split()) <= 4,
                                    (language, text))
                    self.assertNotIn('وضع', text)
                    self.assertNotIn('режим', text)
                    if text == '\u2014':
                        self.assertTrue(cell['title'], (language, 'a dash with no reason behind it'))

    def test_every_field_answered_is_a_dashless_table(self):
        ctx, p = self.page('ar')
        try:
            dashes = p.evaluate("()=>Array.from(document.querySelectorAll('[data-details-body] .dtable-v'))"
                                ".filter(e=>(e.querySelector('bdi')||e).textContent.trim()==='\u2014').length")
        finally:
            ctx.close()
        self.assertEqual(dashes, 0)

    def test_the_panel_takes_the_whole_page_when_it_is_open(self):
        # It used to sit in the narrow column and leave an empty 250px band down one side, which
        # reads as a page that failed to lay out rather than as a margin.
        for language in ('ar', 'en'):
            ctx, p = self.page(language)
            try:
                box = p.evaluate("()=>{const panel=document.querySelector('[data-details-panel]');"
                                 "const main=document.querySelector('.main');"
                                 "const pr=panel.getBoundingClientRect(),mr=main.getBoundingClientRect();"
                                 "const pad=parseFloat(getComputedStyle(main).paddingLeft)"
                                 "+parseFloat(getComputedStyle(main).paddingRight);"
                                 "return {panel:Math.round(pr.width), content:Math.round(mr.width-pad)}}")
            finally:
                ctx.close()
            self.assertGreaterEqual(box['panel'], box['content'] - 2, (language, box))

    def test_the_value_starts_next_to_its_label(self):
        # A label hard right and a value hard left turns every row into a line the eye crosses
        # the screen to read. The label column is a fixed width and the value begins after it.
        for language in ('ar', 'en'):
            ctx, p = self.page(language)
            try:
                gap = p.evaluate("()=>{const rtl=document.documentElement.dir==='rtl';"
                                 "const row=document.querySelector('[data-details-body] tbody tr');"
                                 "const th=row.querySelector('th').getBoundingClientRect();"
                                 "const b=row.querySelector('.dtable-v bdi').getBoundingClientRect();"
                                 "const start=r=>rtl?r.right:r.left;"
                                 "return Math.abs(start(b)-start(th))}")
            finally:
                ctx.close()
            self.assertLessEqual(gap, 240, (language, gap))

    def test_the_second_line_of_ecid_hangs_under_the_first(self):
        # The decimal and its hex are one value in two spellings: they cannot land on opposite
        # sides of a wide row, which is what a block-level LTR line did in Arabic.
        for language in ('ar', 'en'):
            ctx, p = self.page(language)
            try:
                off = p.evaluate("()=>{const rtl=document.documentElement.dir==='rtl';"
                                 "const ec=document.querySelector('[data-details-body] tr[data-key=ecid]');"
                                 "const rect=el=>{const r=document.createRange();r.selectNodeContents(el);"
                                 "return r.getBoundingClientRect()};"
                                 "const dec=rect(ec.querySelector('.dtable-v bdi'));"
                                 "const hex=rect(ec.querySelector('.dtable-extra'));"
                                 "const start=r=>rtl?r.right:r.left;"
                                 "return Math.abs(start(hex)-start(dec))}")
            finally:
                ctx.close()
            self.assertLessEqual(off, 4, (language, off))

    def test_no_raw_literal_reaches_a_cell(self):
        for language in ('ar', 'en'):
            ctx, p = self.page(language)
            try:
                values = p.evaluate("()=>Array.from(document.querySelectorAll('[data-details-body] .dtable-v'))"
                                    ".map(e=>e.textContent)")
            finally:
                ctx.close()
            for value in values:
                self.assertNotIn(value.strip(), RAW, (language, value))

    def test_an_identifier_is_monospaced_and_never_wraps(self):
        ctx, p = self.page('en')
        try:
            box = p.evaluate("()=>{const v=document.querySelector('[data-details-body] [data-key=imei] .dtable-v bdi');"
                             "const s=getComputedStyle(v);"
                             "return {white:s.whiteSpace, family:s.fontFamily, value:v.textContent}}")
        finally:
            ctx.close()
        self.assertEqual(box['white'], 'nowrap')
        self.assertIn('Consolas', box['family'])
        self.assertEqual(box['value'], '353045111597868')


if __name__ == '__main__':
    unittest.main()
