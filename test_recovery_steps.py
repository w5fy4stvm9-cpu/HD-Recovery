"""The five steps on the overview page: what lights each one, and which one is next.

He read the card as broken: it sat on step one with "not checked" under it while the engine was
reading his phone, and there was no way to tell which step was the one to do now. Both were real:
the engine flag recorded that someone had pressed Prepare rather than that the engine answered,
step four read a value only the check itself sets, and nothing was drawn as "next".
"""
import unittest

from app import ui_html

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

STEPS = ('Движок', 'USB', 'Логи', 'IPSW', 'Проверка')


@unittest.skipIf(sync_playwright is None, 'needs a browser')
class TheStepsSayWhereTheJobIs(unittest.TestCase):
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
        self.p.evaluate("(l)=>setLanguage(l)", 'en')

    def tearDown(self):
        self.ctx.close()

    def draw(self, **state):
        base = {'ready': False, 'busy': False, 'paths': {'engine': '', 'log': '', 'ipsw': ''},
                'engine_ready': False, 'device': None, 'evidence': None, 'firmware': '',
                'lines': [], 'logs': [], 'tools': {}, 'seq': 0}
        base.update(state)
        self.p.evaluate("(s)=>render(s)", base)
        self.p.wait_for_timeout(120)
        return self.p.evaluate("""()=>[...document.querySelectorAll('[data-step]')].map(el=>({
            step:el.dataset.step, done:el.classList.contains('done'),
            current:el.classList.contains('current')}))""")

    def test_a_cold_window_asks_for_the_engine_first(self):
        steps = self.draw()
        self.assertEqual([s['done'] for s in steps], [False] * 5)
        self.assertEqual([s['step'] for s in steps if s['current']], ['0'])

    def test_a_working_engine_and_a_phone_light_two_steps_and_point_at_the_log(self):
        steps = self.draw(engine_ready=True, device={'name': 'iPhone', 'product': 'iPhone13,2', 'board': 'd53G'})
        self.assertEqual([s['done'] for s in steps], [True, True, False, False, False])
        self.assertEqual([s['step'] for s in steps if s['current']], ['2'])

    def test_choosing_an_ipsw_lights_its_own_step_before_the_check(self):
        """Step four used to read s.firmware, which only the check sets: it lit with step five."""
        steps = self.draw(engine_ready=True, device={'name': 'iPhone'}, evidence={'kind': 'confirmed'},
                          paths={'engine': 'e', 'log': 'l', 'ipsw': 'iPhone13,2_27.3.1.ipsw'})
        self.assertEqual([s['done'] for s in steps], [True, True, True, True, False])
        self.assertEqual([s['step'] for s in steps if s['current']], ['4'])

    def test_a_ready_plan_lights_all_five_and_points_at_nothing(self):
        steps = self.draw(engine_ready=True, device={'name': 'iPhone'}, evidence={'kind': 'confirmed'},
                          paths={'engine': 'e', 'log': 'l', 'ipsw': 'i.ipsw'}, ready=True)
        self.assertEqual([s['done'] for s in steps], [True] * 5)
        self.assertEqual([s['step'] for s in steps if s['current']], [])

    def test_the_engine_line_follows_the_same_flag_as_the_first_step(self):
        self.draw(engine_ready=False)
        self.assertEqual(self.p.locator('[data-val=engine]').first.inner_text().strip(), 'Not checked')
        self.draw(engine_ready=True)
        self.assertEqual(self.p.locator('[data-val=engine]').first.inner_text().strip(), 'Ready')

    def test_the_next_step_is_drawn_differently_from_a_done_one(self):
        self.draw(engine_ready=True)
        ring = self.p.evaluate("""()=>{const el=document.querySelector('[data-step="1"]');
            const cs=getComputedStyle(el.querySelector('b'));
            return {shadow:cs.boxShadow!=='none', color:cs.borderColor}}""")
        self.assertTrue(ring['shadow'], ring)


if __name__ == '__main__':
    unittest.main(verbosity=2)
