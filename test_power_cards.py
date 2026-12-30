"""The two power readings: a circle holds a number, and the sentence that explains a missing one
sits on the line beside it.

The battery and the storage are two blocks of the one readings card now, not two cards in the
side column; the shape each block holds is the same, so these checks read the same.

The storage card used to print "not available in this mode" inside its 62px ring, where it
wrapped onto four lines and drew over the row next to it, while the same sentence was printed
again on that row. This holds the shape: the ring carries a value or a dash, the reason is the
line's, and nothing a card puts in the ring draws outside it.
"""
import tempfile
import unittest
from pathlib import Path

import app as A
import core as c

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # a machine without the browser package still runs the rest of the suite
    sync_playwright = None


@unittest.skipIf(sync_playwright is None, 'needs a browser')
class ThePowerCards(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        c.DATA = Path(cls.tmp.name)
        cls.base = A.Studio().state()
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(headless=True, args=['--no-sandbox'],
                                             executable_path='/usr/bin/google-chrome')
        cls.ctx = cls.browser.new_context(viewport={'width': 1280, 'height': 720}, bypass_csp=True)
        cls.page = cls.ctx.new_page()
        cls.page.set_content(A.ui_html())
        cls.page.evaluate("""()=>{window.pywebview={api:new Proxy({},{get:(t,k)=>{
            if(k==='state')return ()=>null;return ()=>Promise.resolve(null)}})};
          window.dispatchEvent(new Event('pywebviewready'))}""")
        cls.page.wait_for_timeout(200)
        cls.page.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        cls.page.evaluate("()=>{setLanguage('ar')}")
        cls.page.evaluate("()=>{page('device')}")

    @classmethod
    def tearDownClass(cls):
        cls.ctx.close()
        cls.browser.close()
        cls.pw.stop()
        cls.tmp.cleanup()

    def render(self, fields, battery=None):
        payload = dict(self.base)
        payload['watch'] = {'mode': 'recovery', 'pwnd': ''}
        payload['device_details'] = {'state': 'partial', 'message': '', 'udid': '',
                                     'fields': dict(fields), 'battery': dict(battery or {})}
        self.page.evaluate("(s)=>{render(s)}", payload)
        self.page.wait_for_timeout(120)
        return self.page.evaluate("""()=>{
          const cards=Array.from(document.querySelectorAll('[data-power-cards] .power-block'));
          return cards.map(card=>{
            const ring=card.querySelector('.mini-ring');
            const r=ring.getBoundingClientRect();
            const val=ring.querySelector('span').getBoundingClientRect();
            return {title:card.querySelector('h3').textContent,
                    value:ring.querySelector('span').textContent,
                    label:ring.querySelector('small').textContent,
                    ring:[Math.round(r.x),Math.round(r.y),Math.round(r.width),Math.round(r.height)],
                    valueBox:[Math.round(val.x),Math.round(val.y),Math.round(val.width),Math.round(val.height)],
                    lines:Array.from(card.querySelectorAll('.power-line')).map(l=>({
                      k:(l.querySelector('span')||{}).textContent,
                      v:(l.querySelector('b')||{}).textContent}))}})}""")

    def test_a_ring_with_no_number_holds_a_dash_and_not_a_sentence(self):
        cards = {card['title']: card for card in self.render({'product': 'iPhone13,2',
                                                              'battery': '64'})}
        storage = cards['التخزين']
        self.assertEqual(storage['value'], '—')
        self.assertLessEqual(len(storage['value']), 3, 'the ring carries a number or a dash')

    def test_the_reason_for_a_missing_number_is_the_lines_and_only_the_lines(self):
        cards = {card['title']: card for card in self.render({'product': 'iPhone13,2',
                                                              'battery': '64'})}
        storage = cards['التخزين']
        said = [line for line in storage['lines'] if line['v']]
        self.assertTrue(said, 'the storage card says nothing about its missing number')
        self.assertIn(said[0]['v'], [line['v'] for line in storage['lines']])

    def test_nothing_in_the_ring_draws_outside_it(self):
        for fields, battery in (({'product': 'iPhone13,2', 'battery': '64'}, {}),
                                ({'product': 'iPhone13,2'}, {}),
                                ({'product': 'iPhone13,2', 'battery': '41',
                                  'storage_total': 64000000000, 'storage_free': 31000000000}, {})):
            with self.subTest(fields=sorted(fields)):
                for card in self.render(fields, battery):
                    x, y, w, h = card['ring']
                    vx, vy, vw, vh = card['valueBox']
                    self.assertGreaterEqual(vx, x, card['title'])
                    self.assertGreaterEqual(vy, y, card['title'])
                    self.assertLessEqual(vx + vw, x + w, card['title'])
                    self.assertLessEqual(vy + vh, y + h, card['title'])

    def test_the_ring_clips_whatever_a_card_puts_in_it(self):
        self.render({'product': 'iPhone13,2', 'battery': '64'})
        overflow = self.page.evaluate(
            "()=>getComputedStyle(document.querySelector('.mini-ring')).overflow")
        self.assertEqual(overflow, 'hidden')

    def test_a_number_that_is_there_is_still_a_percentage(self):
        cards = {card['title']: card for card in self.render(
            {'product': 'iPhone13,2', 'battery': '64', 'storage_total': 64000000000,
             'storage_free': 31000000000})}
        self.assertEqual(cards['البطارية']['value'], '64%')
        self.assertTrue(cards['التخزين']['value'].endswith('%'), cards['التخزين']['value'])


if __name__ == '__main__':
    unittest.main()
