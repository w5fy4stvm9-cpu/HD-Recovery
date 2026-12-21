"""Every page section must live inside the app shell.

A stray closing tag in one page's markup closed <main> early, so fifteen sections - settings to
the end of the sidebar - were parsed as children of <body> and laid out below the shell. They
rendered; the window never showed them. This holds the structure, not the pixels.
"""
import unittest

from app import ui_html

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

VIEWS = ['dashboard', 'device', 'devicefull', 'nand', 'firmware', 'logs', 'recovery', 'ramdisk',
         'arduino', 'purple', 'settings', 'diagnostics', 'panic', 'errors', 'logcheck', 'boot',
         'console', 'toolbox', 'apps', 'backup', 'parts', 'center', 'history', 'updates', 'standard', 'bench']


@unittest.skipIf(sync_playwright is None, 'needs a browser')
class SectionsLiveInTheShell(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(headless=True, args=['--no-sandbox'],
                                             executable_path='/usr/bin/google-chrome')
        ctx = cls.browser.new_context(viewport={'width': 1400, 'height': 1000}, bypass_csp=True)
        cls.p = ctx.new_page()
        cls.p.set_content(ui_html())
        cls.p.wait_for_timeout(150)
        cls.ctx = ctx

    @classmethod
    def tearDownClass(cls):
        cls.ctx.close()
        cls.browser.close()
        cls.pw.stop()

    def test_every_section_is_a_child_of_the_main_column(self):
        parents = self.p.evaluate(
            "()=>Object.fromEntries(Array.from(document.querySelectorAll('[data-view]'))"
            ".map(s=>[s.dataset.view, s.parentElement.className||s.parentElement.tagName]))")
        self.assertEqual(sorted(parents), sorted(VIEWS))
        outside = {view: parent for view, parent in parents.items() if parent != 'main'}
        self.assertEqual(outside, {}, 'sections parsed outside the app shell')

    def test_a_page_opens_at_the_top_of_the_column(self):
        self.p.evaluate("()=>page('settings')")
        self.p.wait_for_timeout(150)
        box = self.p.evaluate(
            "()=>{const s=document.querySelector('[data-view=settings]');const r=s.getBoundingClientRect();"
            "const m=document.querySelector('.main').getBoundingClientRect();"
            "return {section:Math.round(r.y), main:Math.round(m.y), height:Math.round(r.height)}}")
        self.assertLess(box['section'], box['main'] + 200,
                        'the opened section is laid out below the column instead of at its top')
        self.assertGreater(box['height'], 100)


if __name__ == '__main__':
    unittest.main()
