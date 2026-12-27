"""A state with a hole must not stop the page, and a renderer that throws must say so in the log.

The windowed build has no console, so a throw inside the shared render function used to leave the
section he had just opened empty with nothing written anywhere. These tests hold the two halves of
the fix: a missing value arrives as an empty shape, and a renderer that still throws is named in
the log instead of disappearing.
"""
import unittest

from app import ui_html

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

BAD = {'device': None, 'device_details': None, 'evidence': None, 'paths': None, 'tools': None,
       'firmware': None, 'signing': None, 'boot': None, 'update_check': None,
       'lines': 'not-an-array', 'logs': None, 'progress': None, 'seq': None, 'result': None,
       'stage': None, 'ready': None, 'engine_ready': None, 'version': None}
PAGES = ['dashboard', 'device', 'devicefull', 'nand', 'firmware', 'logs', 'recovery', 'ramdisk',
         'arduino', 'purple', 'settings', 'diagnostics', 'panic', 'errors', 'logcheck', 'boot',
         'console', 'toolbox', 'apps', 'backup', 'parts', 'center', 'history', 'records', 'updates', 'standard']


@unittest.skipIf(sync_playwright is None, 'needs a browser')
class RenderSurvivesAHole(unittest.TestCase):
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
        self.ctx = self.browser.new_context(viewport={'width': 1400, 'height': 1000}, bypass_csp=True)
        self.p = self.ctx.new_page()
        self.p.set_content(ui_html())
        self.p.evaluate("window.pywebview={api:{state:()=>null}};window.dispatchEvent(new Event('pywebviewready'))")
        self.p.wait_for_timeout(150)
        self.p.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        self.p.evaluate("(c)=>setLanguage(c)", 'ar')

    def tearDown(self):
        self.ctx.close()

    def test_a_state_with_holes_does_not_throw(self):
        result = self.p.evaluate("(bad)=>{try{render(bad);return 'ok'}catch(e){return 'threw: '+e.message}}", BAD)
        self.assertEqual(result, 'ok')

    def test_every_page_still_paints_against_that_state(self):
        self.p.evaluate("(bad)=>{render(bad)}", BAD)
        empty = []
        for page in PAGES:
            self.p.evaluate("(v)=>page(v)", page)
            self.p.wait_for_timeout(60)
            info = self.p.evaluate(
                """(v)=>{const s=document.querySelector('[data-view='+v+']');
                   const vis=e=>{const st=getComputedStyle(e);const r=e.getBoundingClientRect();
                     return st.display!=='none'&&st.visibility!=='hidden'&&r.width>0&&r.height>0};
                   const words=Array.from(s.querySelectorAll('h2,p,span,div,button,label,li,td,th,pre'))
                     .filter(e=>vis(e)&&e.children.length===0).map(e=>e.textContent.trim()).filter(Boolean)
                     .join(' ').split(/\\s+/).filter(Boolean).length;
                   const controls=Array.from(s.querySelectorAll('button,input,select,textarea')).filter(vis).length;
                   return {words:words,controls:controls}}""", page)
            if info['words'] < 5 and info['controls'] == 0:
                empty.append(page)
        self.assertEqual(empty, [], 'pages that painted nothing against a state with holes')

    def test_a_throw_inside_the_paint_pass_is_named_in_the_log(self):
        # The pass over the sections is one run of statements between the renderers; a throw in it
        # used to stop the rest silently. It runs through the same guard, so it is named too.
        logged = self.p.evaluate(
            "()=>{window.watchMode=()=>{throw new Error('boom inline')};"
            "render({});return Array.from(document.querySelectorAll('.log div')).map(e=>e.textContent)"
            ".filter(t=>t.indexOf('render paint')>=0)}")
        self.assertTrue(logged, 'a throw in the paint pass is not named in the log')
        self.assertIn('boom inline', logged[0])

    def test_a_renderer_that_throws_is_named_in_the_log(self):
        # A state that makes one renderer fail: the guard must name it and the page must survive.
        logged = self.p.evaluate(
            "()=>{window.renderPurple=()=>{throw new Error('boom in purple')};"
            "render({});return Array.from(document.querySelectorAll('.log div')).map(e=>e.textContent)"
            ".filter(t=>t.indexOf('renderPurple')>=0)}")
        self.assertTrue(logged, 'the failing renderer is not named in the log')
        self.assertIn('boom in purple', logged[0])


if __name__ == '__main__':
    unittest.main()
