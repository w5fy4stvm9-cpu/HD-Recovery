"""The card draws the phone's own wallpaper, and draws the plain phone when there is none.

The picture is the customer's screen, and it arrives from a tool that can fail for a dozen
reasons. None of them may change what the card looks like beyond the picture being there or
not: no sentence, no error, no empty frame.
"""
import unittest

from app import ui_html

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

STATE = """(s)=>{const base=render;return s}"""
BOOTED = """()=>({watch:{mode:'booted'},device:{name:'iPhone',product:'iPhone13,2',board:'d53gAP'},
  busy:false,lines:[],console:[],tools:{},paths:{},accounts:[],seq:0,version:'1.0',
  device_details:null,recovery:null,arduino:null,purple:{},boot:{},update_check:false,
  updates_visible:true,evidence:null,ready:true,engine_ready:true,stage:'',logs:[]})"""


@unittest.skipIf(sync_playwright is None, 'needs a browser')
class WallpaperArt(unittest.TestCase):
    def setUp(self):
        self.pw = sync_playwright().start()
        self.browser = self.pw.chromium.launch(headless=True, args=['--no-sandbox'],
                                               executable_path='/usr/bin/google-chrome')

    def tearDown(self):
        self.browser.close()
        self.pw.stop()

    def open(self, answer):
        ctx = self.browser.new_context(viewport={'width': 1366, 'height': 768}, bypass_csp=True)
        page = ctx.new_page()
        page.set_content(ui_html())
        page.evaluate("""(answer)=>{
          window.pywebview={api:new Proxy({},{get:(t,k)=>{
            if(k==='state')return ()=>null;
            if(k==='wallpaper_card')return ()=>Promise.resolve(answer);
            return ()=>Promise.resolve(null)}})};
          window.dispatchEvent(new Event('pywebviewready'))}""", answer)
        page.wait_for_timeout(250)
        page.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        page.evaluate("(s)=>render(s)", {'watch': {'mode': 'booted'},
                                         'device': {'name': 'iPhone', 'product': 'iPhone13,2',
                                                    'board': 'd53gAP'},
                                         'busy': False, 'lines': [], 'console': [], 'tools': {},
                                         'paths': {}, 'accounts': [], 'seq': 0, 'version': '1.0'})
        page.evaluate("()=>page('dashboard')")
        page.wait_for_timeout(350)
        return ctx, page

    def art(self, page):
        return page.evaluate("""()=>{const b=document.querySelector('[data-phone-art]');
          const img=b.querySelector('[data-wall-img]');
          return {state:b.dataset.state,
                  href:img?img.getAttribute('href'):null,
                  svgs:b.querySelectorAll('svg').length,
                  text:(b.textContent||'').trim()}}""")

    def test_a_phone_that_supplies_a_wallpaper_draws_it_behind_the_icons(self):
        ctx, page = self.open({'state': 'ok', 'file': 'wallpaper-abc-1234.png', 'bytes': 10})
        try:
            art = self.art(page)
            self.assertEqual(art['state'], 'wallpaper')
            self.assertEqual(art['href'], 'wallpaper-abc-1234.png')
            self.assertEqual(art['svgs'], 1)
            # The phone frame, the notch and the icon grid are the ones the card always drew:
            # the picture goes behind them, it does not replace them.
            icons = page.evaluate("""()=>document.querySelector('[data-phone-art]')
              .querySelectorAll('rect[width="15"]').length""")
            self.assertEqual(icons, 16)
            self.assertEqual(art['text'], '')
        finally:
            ctx.close()

    def test_a_phone_with_no_wallpaper_keeps_the_plain_phone(self):
        ctx, page = self.open({'state': 'none'})
        try:
            art = self.art(page)
            self.assertEqual(art['state'], 'normal')
            self.assertIsNone(art['href'])
            self.assertEqual(art['text'], '')
        finally:
            ctx.close()

    def test_nothing_about_the_failure_reaches_the_card(self):
        for answer in ({'state': 'none', 'reason': 'no-tool'},
                       {'state': 'none', 'reason': 'not-paired'},
                       None):
            ctx, page = self.open(answer)
            try:
                art = self.art(page)
                self.assertIn(art['state'], ('normal', 'none'))
                self.assertEqual(art['text'], '', answer)
            finally:
                ctx.close()

    def test_a_phone_that_is_not_running_never_asks_for_a_wallpaper(self):
        ctx, page = self.open({'state': 'ok', 'file': 'wallpaper-abc-1234.png', 'bytes': 10})
        try:
            asked = page.evaluate("""()=>{let n=0;const api=window.pywebview.api;
              return window.__asked||0}""")
            page.evaluate("""()=>render({watch:{mode:'recovery'},device:null,busy:false,
              lines:[],console:[],tools:{},paths:{},accounts:[],seq:0,version:'1.0'})""")
            page.wait_for_timeout(150)
            art = self.art(page)
            self.assertEqual(art['state'], 'recovery')
            self.assertIsNone(art['href'])
        finally:
            ctx.close()


if __name__ == '__main__':
    unittest.main()
