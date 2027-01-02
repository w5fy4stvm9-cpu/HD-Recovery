"""No Cyrillic may reach the screen in a language that is not Russian.

The shell is translated through one catalogue, so a Russian word on an Arabic screen means a
string that never entered the catalogue, or a node built outside the translation pass. This
walks every page in two non-Russian languages, with a phone and a set of results in place,
and fails on the first Cyrillic character a technician could read.
"""
import json
import re
import tempfile
import unittest
from pathlib import Path

import app as A
import core as c
import details
import devicestate
from app import ui_html

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover - the build image has it
    sync_playwright = None

PAGES = ['dashboard', 'device', 'devicefull', 'nand', 'mid', 'firmware', 'logs', 'recovery', 'ramdisk',
         'arduino', 'purple', 'syscfg', 'settings', 'diagnostics', 'panic', 'errors', 'boot', 'console',
         'apps', 'backup', 'parts', 'history', 'updates', 'standard', 'bench', 'applediag', 'forensics',
         'files', 'records']
CYR = re.compile(r'[\u0400-\u04FF]')
# A word the app shows in Latin in every language: the product's own name, and the tokens the
# phone prints. Nothing else is exempt.
ALLOW = re.compile(r'^(HD Recovery|HD|iOS|iBoot|Recovery|DFU|USB|ECID|UDID|IMEI.*|NAND|IPSW.*)$')


def _state():
    studio = A.Studio()
    s = studio.state(0)
    s.update({'ready': True, 'engine_ready': True, 'busy': False,
              'device': {'name': 'iPhone', 'product': 'iPhone12,1', 'board': 'N104AP'},
              'watch': {'mode': 'booted'},
              'device_details': {'state': 'ok', 'message': '', 'mode': 'booted', 'at': '2026-12-30T07:52:56',
                                 'fields': {'product': 'iPhone12,1', 'serial': 'DNPD2620F00', 'version': '18.3',
                                            'name': 'iPhone 11', 'imei': '353061100000001', 'region': 'LL/A',
                                            'activation': 'Activated', 'ecid': '1234ABCD', 'battery': '87',
                                            'storage_total': '64000000000', 'storage_free': '21000000000'},
                                 'udid': '00008101-000C51441A40001E', 'model_name': 'iPhone 11',
                                 'chip': {'name': 'A13'}, 'battery': {'cycle_count': 214, 'design_capacity': 3110}},
              'recovery': {'state': 'ok', 'fields': {'CPID': '0x8030', 'BDID': '0x0E', 'ECID': '1234ABCD'}},
              'tools': {'catalog': [{'version': '18.3', 'build': '22D63', 'signed': True, 'size_text': '7.6 GB'}],
                        'inventory': [{'name': 'iPhone12,1_18.3.ipsw', 'size_text': '7.6 GB'}],
                        'verify_firmware': {'version': '18.3', 'build': '22D63',
                                            'signing': {'signed': True, 'status': 'ok', 'message': 'OK',
                                                        'checked_at': '08:00'}, 'status': 'OK'},
                        'resume_ipsw': {'file': 'iPhone12,1_18.3.ipsw', 'status': 'Verified'},
                        'history': [{'when': '2026-12-30', 'what': 'restore', 'result': 'ok'}]},
              'panic_list': [{'name': 'panic-full.ips', 'date': '2026-12-29'}]})
    return s


@unittest.skipIf(sync_playwright is None, 'needs a browser')
class NoCyrillicOnScreen(unittest.TestCase):
    def test_every_page_in_two_languages(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        old, c.DATA = c.DATA, Path(tmp.name)
        self.addCleanup(setattr, c, 'DATA', old)
        state = _state()
        leaks = []
        with sync_playwright() as pw:
            b = pw.chromium.launch(headless=True, args=['--no-sandbox'], executable_path='/usr/bin/google-chrome')
            for lang in ('ar', 'en'):
                ctx = b.new_context(viewport={'width': 1280, 'height': 720}, bypass_csp=True)
                p = ctx.new_page()
                p.set_content(ui_html())
                p.evaluate("window.pywebview={api:new Proxy({},{get:(t,k)=>k==='state'?()=>null:()=>Promise.resolve(null)})};"
                           "window.dispatchEvent(new Event('pywebviewready'))")
                p.wait_for_timeout(200)
                p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
                p.evaluate("(c)=>setLanguage(c)", lang)
                p.evaluate("(s)=>render(s)", state)
                p.wait_for_timeout(150)
                for name in PAGES:
                    p.evaluate("(n)=>page(n)", name)
                    p.wait_for_timeout(60)
                    text = p.evaluate("()=>{const m=document.querySelector('.main');return m?m.innerText:''}")
                    for line in text.split('\n'):
                        line = line.strip()
                        if line and CYR.search(line) and not ALLOW.match(line):
                            leaks.append((lang, name, line[:120]))
                ctx.close()
            b.close()
        self.assertEqual(leaks, [], 'Cyrillic reached the screen: %r' % (leaks[:8],))


if __name__ == '__main__':
    unittest.main()


CATALOG = json.loads((c.BASE / 'translations.json').read_text(encoding='utf-8'))['strings']


class EveryLabelIsACatalogueKey(unittest.TestCase):
    """The same fault as a Cyrillic word on an Arabic screen, caught without a browser.

    A card draws its labels through the catalogue, so a label that is not in it is a Russian
    word on every screen that is not the Russian one. The rendered-page test above needs a
    browser and is skipped wherever there is none - which is how a card label can be added and
    reported green; this walks the label tables and the rows themselves and needs nothing but
    the source.
    """

    def test_the_recovery_card_labels_are_catalogue_keys(self):
        rows = devicestate.rows({'state': 'present', 'mode': 'recovery', 'mode_word': 'Recovery',
                                 'serial': 'C39Q1234N72J', 'cpid': '0x8010', 'bdid': '0x0C',
                                 'ecid': '0x000E51441A40001E', 'product': 'iPhone9,3',
                                 'pwned': False, 'pwned_marker': '',
                                 'booted_ecid': '3467052660555806',
                                 'booted_ecid_source': 'ideviceinfo', 'ecid_source': 'irecovery'})
        self.assertTrue(rows)
        for row in rows:
            self.assertIn(row['label'], CATALOG, row['label'])
            if row.get('key'):
                self.assertIn(row['key'], CATALOG, row['key'])

    def test_every_label_table_is_in_the_catalogue(self):
        for module in (devicestate, details):
            for name, label in (getattr(module, 'LABELS', {}) or {}).items():
                self.assertIn(label, CATALOG, '%s.%s' % (module.__name__, name))
        for reason, sentence in details.REASONS.items():
            self.assertIn(sentence, CATALOG, reason)

    def test_the_device_page_labels_are_catalogue_keys(self):
        built = details.build(fields={}, mode='recovery')
        for group in built['groups']:
            self.assertIn(group['title'], CATALOG, group['title'])
            for row in group['rows']:
                self.assertIn(row['label'], CATALOG, row['label'])
