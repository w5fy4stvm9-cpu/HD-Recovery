"""The device details table: four columns, every field still there, no raw literal in a cell.

He shows this card to a customer, so the two rules here are the ones that would embarrass him:
a boolean is a word in the reader's language and never `true`/`false`, and nothing a read did not
produce - a None, a null, an empty list - is printed as though it were a reading. The table's own
shape is checked too: four named columns, and the first column is the first one read in either
direction.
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
FIELDS_ON_THE_PAGE = {'name', 'model_name', 'product', 'model_number', 'serial', 'ecid', 'eid',
                      'seid', 'imei', 'imei2', 'meid', 'iccid', 'iccid2', 'sim_status',
                      'carrier_lock', 'carrier', 'network', 'wifi', 'bluetooth', 'baseband',
                      'activation', 'region', 'timezone', 'password_protected', 'version',
                      'build', 'cpu', 'hardware', 'storage_total', 'storage_free', 'battery'}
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

    def page(self, language, fields=None):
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
        p.evaluate("(s)=>{renderIdentity(s);renderDetailsPanel(s)}", state)
        p.wait_for_timeout(200)
        return ctx, p

    def test_the_card_is_a_table_of_four_named_columns(self):
        for language in ('ar', 'en'):
            ctx, p = self.page(language)
            try:
                info = p.evaluate("()=>{const t=document.querySelector('[data-details-body] table');"
                                  "return {tables:document.querySelectorAll('[data-details-body] table').length,"
                                  "cols:document.querySelectorAll('[data-details-body] th').length,"
                                  "heads:Array.from(document.querySelectorAll('[data-details-body] th')).map(e=>e.textContent),"
                                  "cells:Array.from(document.querySelectorAll('[data-details-body] td')).length}}")
                self.assertEqual(info['tables'], 1)
                self.assertEqual(info['cols'], 4)
                self.assertEqual(info['cells'], 4)
                # the first column is the first one read in either direction, not a mirrored copy
                self.assertEqual(info['heads'][0], CATALOG['Опознание'][language])
                self.assertEqual(info['heads'][1], CATALOG['Радио и сеть'][language])
                self.assertEqual(info['heads'][2], CATALOG['Активация и регион'][language])
                self.assertEqual(info['heads'][3], CATALOG['Оборудование и память'][language])
            finally:
                ctx.close()

    def test_every_field_that_was_on_the_page_is_still_on_it(self):
        ctx, p = self.page('ar')
        try:
            keys = set(p.evaluate("()=>Array.from(document.querySelectorAll('[data-details-body] .idrow'))"
                                  ".map(e=>e.dataset.key)"))
        finally:
            ctx.close()
        self.assertEqual(sorted(FIELDS_ON_THE_PAGE - keys), [])

    def test_a_boolean_is_a_word_in_the_readers_language(self):
        for language, yes, no in (('ar', CATALOG['Да']['ar'], CATALOG['Нет']['ar']),
                                  ('en', 'Yes', 'No')):
            for raw, expected in (('true', yes), ('false', no)):
                fields = dict(FIELDS, password_protected=raw)
                ctx, p = self.page(language, fields)
                try:
                    value = p.evaluate("()=>document.querySelector('[data-details-body] "
                                       "[data-key=password_protected] .idv').textContent")
                finally:
                    ctx.close()
                self.assertEqual(value, expected, (language, raw))

    def test_a_boolean_the_phone_did_not_answer_is_a_dash(self):
        for raw in ('', None, 'unknown'):
            fields = dict(FIELDS, password_protected=raw)
            ctx, p = self.page('ar', fields)
            try:
                value = p.evaluate("()=>document.querySelector('[data-details-body] "
                                   "[data-key=password_protected] .idv').textContent")
            finally:
                ctx.close()
            self.assertEqual(value, '\u2014', raw)

    def test_no_raw_literal_reaches_a_cell(self):
        for language in ('ar', 'en'):
            ctx, p = self.page(language)
            try:
                values = p.evaluate("()=>Array.from(document.querySelectorAll('[data-details-body] .idv'))"
                                    ".map(e=>e.textContent)")
            finally:
                ctx.close()
            for value in values:
                self.assertNotIn(value.strip(), RAW, (language, value))
                for token in RAW:
                    self.assertFalse(value.strip() == token, (language, value))

    def test_an_identifier_is_monospaced_and_never_wraps(self):
        ctx, p = self.page('en')
        try:
            box = p.evaluate("()=>{const v=document.querySelector('[data-details-body] [data-key=imei] .idv');"
                             "const s=getComputedStyle(v);"
                             "return {white:s.whiteSpace, family:s.fontFamily, value:v.textContent}}")
        finally:
            ctx.close()
        self.assertEqual(box['white'], 'nowrap')
        self.assertIn('Consolas', box['family'])
        self.assertEqual(box['value'], '353045111597868')


if __name__ == '__main__':
    unittest.main()
