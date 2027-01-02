"""The firmware card answers with rows, not with a debug dump.

He pressed "the connected phone's catalogue" on the Firmware Center page and got raw JSON in the
panel: English keys, a byte count beside its own human size, an empty `inventory` array printed as
if it were a result, and 12px monospace filling a card. The panel is the same one the export
button writes to a file, so the JSON is not lost by drawing it: it is the export that keeps it.

These tests hold the drawn form: the version and the build as the headline, Apple's answer as a
state, the size from `size_text` alone, and one sentence where the list is empty.
"""
import unittest

from app import ui_html

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

ROWS = [
    {'version': '27.3.1', 'build': '24C101', 'signed': True, 'size': 11636040544, 'size_text': '11.6 GB'},
    {'version': '27.3', 'build': '24C69', 'signed': False, 'size': 11708773936, 'size_text': '11.7 GB'},
]
FILES = [
    {'file': 'C:\\iPhone12\\iPhone13,2_27.3.1_24C101_Restore.ipsw', 'version': '27.3.1',
     'build': '24C101', 'size': 11636040544, 'size_text': '11.6 GB', 'models': ['iPhone13,2']},
]


@unittest.skipIf(sync_playwright is None, 'needs a browser')
class TheFirmwarePanelIsAResult(unittest.TestCase):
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
        self.ctx = self.browser.new_context(viewport={'width': 1400, 'height': 900}, bypass_csp=True)
        self.p = self.ctx.new_page()
        self.p.set_content(ui_html())
        self.p.evaluate("window.pywebview={api:new Proxy({},{get:(t,k)=>k==='state'?()=>null:()=>Promise.resolve(null)})}")
        self.p.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
        self.p.wait_for_timeout(250)
        self.p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")

    def tearDown(self):
        self.ctx.close()

    def draw(self, tools, language='en'):
        self.p.evaluate("(l)=>setLanguage(l)", language)
        state = self.p.evaluate("()=>({ready:false,busy:false,tools:{}})")
        state['tools'] = tools
        self.p.evaluate("(s)=>render(s)", state)
        self.p.wait_for_timeout(120)
        return self.p.locator('[data-tool-output=center]')

    def test_a_build_list_is_rows_and_not_json(self):
        panel = self.draw({'catalog': ROWS})
        text = panel.inner_text()
        for fragment in ('{', '}', '"version"', '"signed"', '11636040544'):
            self.assertNotIn(fragment, text, f'the panel still prints {fragment}')
        self.assertIn('27.3.1', text)
        self.assertIn('24C101', text)
        self.assertIn('11.6 GB', text)
        self.assertIn('Catalogue: signed', text)
        self.assertIn('Catalogue: not signed', text)

    def test_each_build_carries_its_own_state(self):
        self.draw({'catalog': ROWS})
        self.assertEqual(self.p.locator('[data-tool-output=center] .fw-sign[data-signed="1"]').count(), 1)
        self.assertEqual(self.p.locator('[data-tool-output=center] .fw-sign[data-signed="0"]').count(), 1)
        self.assertEqual(self.p.locator('[data-tool-output=center] .fw-row').count(), 2)

    def test_the_type_is_the_app_size_and_not_the_monospace_dump(self):
        """The scale a technician reads: the version leads, the build is small monospace, and
        nothing here is the 14px monospace of the box this panel used to be drawn inside."""
        self.draw({'catalog': ROWS})
        got = self.p.evaluate("""()=>{
          const box=document.querySelector('[data-tool-output=center]');
          const px=s=>getComputedStyle(box.querySelector(s)).fontSize;
          const fam=s=>getComputedStyle(box.querySelector(s)).fontFamily;
          return {version:px('.fw-ver'),build:px('.fw-build'),size:px('.fw-size'),state:px('.fw-sign'),
                  family:fam('.fw-ver'), size_family:fam('.fw-size')}}""")
        self.assertEqual(got['version'], '17px', got)
        self.assertEqual(got['build'], '14px', got)
        self.assertEqual(got['size'], '13.5px', got)
        self.assertEqual(got['state'], '12.5px', got)
        self.assertNotIn('monospace', got['family'], got)
        self.assertNotIn('monospace', got['size_family'], got)

    def test_an_empty_inventory_is_one_sentence(self):
        panel = self.draw({'inventory': []})
        text = panel.inner_text()
        self.assertIn('No local IPSW found.', text)
        self.assertNotIn('[]', text)
        self.assertNotIn('inventory', text)

    def test_an_empty_catalogue_says_so_instead_of_showing_nothing(self):
        panel = self.draw({'catalog': []})
        self.assertIn('IPSW.me returned no build for this model', panel.inner_text())

    def test_a_local_file_is_named_with_its_path_and_size(self):
        panel = self.draw({'inventory': FILES})
        text = panel.inner_text()
        self.assertIn('iPhone13,2_27.3.1_24C101_Restore.ipsw', text)
        self.assertIn('11.6 GB', text)
        self.assertNotIn('11636040544', text)
        self.assertNotIn('{', text)

    def test_both_lists_can_stand_on_one_panel(self):
        panel = self.draw({'catalog': ROWS, 'inventory': FILES})
        self.assertEqual(panel.locator('.fw-sec').count(), 2)

    def test_the_arabic_panel_is_arabic(self):
        panel = self.draw({'catalog': ROWS}, 'ar')
        text = panel.inner_text()
        self.assertIn('الكاتالوج: موقّعة', text)
        self.assertIn('الكاتالوج: غير موقّعة', text)
        self.assertIn('البنيات المتاحة لآيفون الموصول', text)
        self.assertNotIn('{', text)
        # The build and the size stay Latin, and they stay in one piece inside an RTL line.
        self.assertIn('24C101', text)

    def test_nothing_run_still_says_so(self):
        panel = self.draw({})
        self.assertIn('The result appears here. Nothing has been run yet.', panel.inner_text())


if __name__ == '__main__':
    unittest.main(verbosity=2)
