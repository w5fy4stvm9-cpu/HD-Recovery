"""The USB timeline in the app's own page, in Arabic, from events the recorder wrote.

The payloads here come from `usbtimeline.Timeline` itself - the production writer - with the
observation times handed in, so what the page is given is what the app will hand it. The
screenshot script does the same through a scripted source with real waits, which is where the
millisecond stamps on a real run come from.
"""
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import app as A
import core as c
import usbtimeline as u

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # a machine without the browser package still runs the rest of the suite
    sync_playwright = None

BASE = datetime(2026, 12, 30, 9, 14, 2, 417000)


def ut_not_read():
    """The word the panel prints for an identifier that was not read, in the language it is
    rendering: the Arabic catalogue's value, taken from the catalogue rather than typed here."""
    import i18n
    return i18n.catalog().t('не прочитано', 'ar')


def at(ms):
    return BASE + timedelta(milliseconds=ms)


def dropped_in_dfu():
    """A phone that enumerated, answered DFU with its identifiers, and dropped 2.4 s later."""
    timeline = u.Timeline()
    timeline.start()
    timeline.connect(at=at(0), pid='0x1281')
    timeline.note_mode(mode='dfu', word='DFU', cpid='0x8015', ecid='0x0016691126F0802E',
                       at=at(285), read_ms=210)
    timeline.disconnect(at=at(2434))
    return timeline


def normal_mode():
    """A phone that came up in iOS: the identifiers are the ones lockdown answered."""
    timeline = u.Timeline()
    timeline.start()
    timeline.connect(at=at(0), pid='0x12A8')
    timeline.note_reading({'mode': 'booted', 'output': '',
                           'identity': {'cpid': '33025', 'ecid': '2594561234567890'}},
                          at=at(412), read_ms=4085)
    return timeline


def moved_to_recovery():
    """The same phone, and a mode change whose reading carried no identifiers at all."""
    timeline = u.Timeline()
    timeline.start()
    timeline.connect(at=at(0), pid='0x1281')
    timeline.note_mode(mode='dfu', word='DFU', cpid='0x8015', ecid='0x0016691126F0802E',
                       at=at(285))
    timeline.note_mode(mode='recovery', word='Recovery', at=at(1180))
    return timeline


@unittest.skipIf(sync_playwright is None, 'needs a browser')
class ThePanelInThePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        c.DATA = Path(cls.tmp.name)
        cls.studio = A.Studio()
        cls.base = cls.studio.state()
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(headless=True, args=['--no-sandbox'],
                                             executable_path='/usr/bin/google-chrome')
        cls.ctx = cls.browser.new_context(viewport={'width': 1366, 'height': 900}, bypass_csp=True)
        cls.page = cls.ctx.new_page()
        cls.page.set_content(A.ui_html())
        cls.page.evaluate(
            "window.pywebview={api:{state:()=>null,usb_timeline_start:async()=>({ok:true}),"
            "usb_timeline_stop:async()=>({ok:true}),usb_timeline_clear:async()=>({ok:true}),"
            "usb_timeline_export:async()=>({ok:true,path:'C:/Users/bench/usb-20261230-091402.txt'})}};"
            "window.dispatchEvent(new Event('pywebviewready'))")
        cls.page.wait_for_timeout(200)
        cls.page.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        cls.page.evaluate("()=>{setLanguage('ar')}")
        cls.page.evaluate("()=>{page('device')}")
        cls.page.wait_for_timeout(120)

    @classmethod
    def tearDownClass(cls):
        cls.ctx.close()
        cls.browser.close()
        cls.pw.stop()
        cls.tmp.cleanup()

    def render(self, panel):
        payload = dict(self.base)
        payload['usb_timeline'] = panel
        # The card repaints only when the revision or the language moved, which is what keeps a
        # live list from jumping while it is read. Each payload here is built from its own
        # timeline, so the revision repeats; the mark is dropped to make the repaint happen.
        self.page.evaluate("()=>{const c=document.querySelector('[data-usb-timeline]');"
                           "if(c)delete c.dataset.painted}")
        self.page.evaluate("(s)=>{render(s)}", payload)
        self.page.wait_for_timeout(80)
        return self.page.evaluate("""()=>{
          const card=document.querySelector('[data-usb-timeline]');
          const rows=Array.from(card.querySelectorAll('[data-ut-list] li')).map(li=>({
            kind:li.dataset.kind,
            time:(li.querySelector('.ut-time')||{}).textContent||'',
            text:li.innerText.replace(/\\s+/g,' ').trim()}));
          const wrap=card.querySelector('[data-ut-wrap]');
          const note=card.querySelector('[data-ut-note]');
          const main=document.querySelector('.main').getBoundingClientRect();
          const box=card.getBoundingClientRect();
          return {rows:rows,note:note.textContent.trim(),hidden:card.hidden,
                  empty:!card.querySelector('[data-ut-empty]').hidden,
                  count:card.querySelector('[data-ut-count]').textContent.trim(),
                  start:card.querySelector('[data-ut-start]').disabled,
                  stop:card.querySelector('[data-ut-stop]').disabled,
                  exportDisabled:card.querySelector('[data-ut-export]').disabled,
                  scrolled:wrap.scrollTop+wrap.clientHeight>=wrap.scrollHeight-2,
                  inside:box.x>=main.x-1&&box.right<=main.right+1,
                  overflow:document.documentElement.scrollWidth>document.documentElement.clientWidth}}""")

    def test_the_rows_are_drawn_by_the_panels_own_rules(self):
        """A merge rebuilt the stylesheet and dropped every .ut- rule: the list then rendered as
        a numbered <ol> with the parts run together, which no string test would have seen."""
        self.render(dropped_in_dfu().panel(source='usb'))
        style = self.page.evaluate("""()=>{
          const list=document.querySelector('[data-ut-list]');
          const li=list.querySelector('li');
          const time=li.querySelector('.ut-time');
          return {display:getComputedStyle(li).display,
                  list:getComputedStyle(list).listStyleType,
                  timeFamily:getComputedStyle(time).fontFamily,
                  rules:Array.from(document.styleSheets).some(sheet=>{
                    try{return Array.from(sheet.cssRules).some(rule=>String(rule.selectorText||'').startsWith('.ut-'))}
                    catch(e){return false}})}}""")
        self.assertEqual(style['display'], 'flex', 'the row is not drawn as the panel draws it')
        self.assertEqual(style['list'], 'none', 'the list still shows numbers')
        self.assertIn('mono', style['timeFamily'].lower())
        self.assertTrue(style['rules'], 'no .ut- rule reached the page')

    def test_the_panel_is_a_card_on_the_device_page_inside_the_column(self):
        got = self.render(dropped_in_dfu().panel(source='usb'))
        self.assertFalse(got['hidden'])
        self.assertTrue(got['inside'], 'the card is laid out outside the column')
        self.assertFalse(got['overflow'], 'the card makes the window scroll sideways')

    def test_a_connection_a_mode_and_a_disconnection_in_the_order_they_were_seen(self):
        got = self.render(dropped_in_dfu().panel(source='usb'))
        self.assertEqual([row['kind'] for row in got['rows']], ['connect', 'mode', 'disconnect'])
        self.assertEqual([row['time'] for row in got['rows']],
                         ['09:14:02.417', '09:14:02.702', '09:14:04.851'])

    def test_the_mode_row_carries_the_identifiers_that_reading_printed(self):
        got = self.render(dropped_in_dfu().panel(source='usb'))
        mode_row = got['rows'][1]['text']
        self.assertIn('0x8015', mode_row)
        self.assertIn('0x0016691126F0802E', mode_row)
        self.assertNotIn('210 ms', mode_row, 'a read this quick needs no duration beside it')

    def test_a_reading_that_took_a_noticeable_time_says_how_long_it_took(self):
        """The mode stamp is the moment the read came back: a slow one is later than the event."""
        timeline = u.Timeline()
        timeline.start()
        timeline.connect(at=at(0), pid='0x1281')
        timeline.note_mode(mode='dfu', word='DFU', cpid='0x8015', ecid='0x0016691126F0802E',
                           at=at(1400), read_ms=1400)
        got = self.render(timeline.panel(source='usb'))
        self.assertIn('1400 ms', got['rows'][1]['text'])

    def test_a_connection_and_a_disconnection_carry_no_identifiers_of_their_own(self):
        got = self.render(dropped_in_dfu().panel(source='usb'))
        for index in (0, 2):
            self.assertNotIn('CPID', got['rows'][index]['text'],
                             'a row with no device to ask prints no identifier')

    def test_the_connection_row_says_the_mode_was_not_read_yet(self):
        got = self.render(dropped_in_dfu().panel(source='usb'))
        row = got['rows'][0]['text']
        self.assertIn('0x1281', row, 'the pid the descriptor carried is not on the row')
        self.assertNotIn('DFU', row, 'the connection row claims a mode it never read')

    def test_a_reading_with_no_identifiers_does_not_inherit_the_row_above_it(self):
        got = self.render(moved_to_recovery().panel(source='usb'))
        last = got['rows'][-1]['text']
        self.assertIn('0x8015', got['rows'][1]['text'])
        self.assertNotIn('0x8015', last)
        self.assertNotIn('0x0016691126F0802E', last)

    def test_the_disconnection_says_how_long_the_device_was_on_the_bus(self):
        got = self.render(dropped_in_dfu().panel(source='usb'))
        self.assertIn('2.4', got['rows'][-1]['text'])

    def test_a_normal_mode_row_shows_the_identifiers_the_phone_answered(self):
        got = self.render(normal_mode().panel(source='usb'))
        row = got['rows'][1]['text']
        self.assertIn('Normal', row)
        self.assertIn('0x8101', row, 'the CPID lockdown answered is not on the row')
        self.assertIn('0x000937BD5CBC02D2', row, 'the ECID is not on the row in the hex form')
        self.assertNotIn(ut_not_read(), row, 'a value the phone gave is printed as unread')

    def test_the_decimal_the_phone_answered_is_kept_in_the_tooltip(self):
        self.render(normal_mode().panel(source='usb'))
        title = self.page.evaluate(
            "()=>Array.from(document.querySelectorAll('[data-ut-list] li .ut-id'))"
            ".map(el=>el.title).filter(Boolean)")
        self.assertTrue(title, 'no tooltip carries the value as its reader gave it')
        self.assertIn('ECID: 2594561234567890', title)

    def test_a_recovery_row_and_a_normal_row_print_the_ecid_the_same_way(self):
        number = 0x000E51441A40001E
        timeline = u.Timeline()
        timeline.start()
        timeline.note_reading({'mode': 'recovery', 'pwnd': '',
                               'output': 'MODE: Recovery\r\nECID: 0x%016X\r\nCPID: 0x8015\r\n'
                                         % number}, at=at(0))
        timeline.disconnect(at=at(2300))
        timeline.connect(at=at(3100), pid='0x12A8')
        timeline.note_reading({'mode': 'booted', 'output': '',
                               'identity': {'cpid': '33025', 'ecid': str(number)}},
                              at=at(3300), read_ms=950)
        rows = self.render(timeline.panel(source='usb'))['rows']
        shown = ['0x%016X' % number]
        for row in rows:
            if 'CPID' in row['text']:
                self.assertIn(shown[0], row['text'], row['text'])
        self.assertEqual(sum(1 for row in rows if shown[0] in row['text']), 2, rows)

    def test_a_normal_mode_reading_that_answered_nothing_still_says_unread(self):
        timeline = u.Timeline()
        timeline.start()
        timeline.connect(at=at(0), pid='0x12A8')
        timeline.note_reading({'mode': 'booted', 'output': '', 'identity': {}}, at=at(412))
        row = self.render(timeline.panel(source='usb'))['rows'][1]['text']
        self.assertIn(ut_not_read(), row)

    def test_the_note_names_the_clock_the_times_were_taken_on(self):
        idle = self.render(u.Timeline().panel())
        usb = self.render(dropped_in_dfu().panel(source='usb'))
        probe = self.render(dropped_in_dfu().panel(source='probe', reason='not-windows'))
        self.assertNotEqual(idle['note'], usb['note'])
        self.assertNotEqual(usb['note'], probe['note'])
        self.assertTrue(idle['empty'], 'an empty timeline still shows a list')

    def test_the_buttons_follow_whether_recording_is_running(self):
        running = self.render(dropped_in_dfu().panel(source='usb'))
        self.assertTrue(running['start'], 'start is still offered while recording')
        self.assertFalse(running['stop'])
        self.assertFalse(running['exportDisabled'])
        stopped = dropped_in_dfu()
        stopped.stop()
        idle = self.render(stopped.panel(source='usb'))
        self.assertFalse(idle['start'])
        self.assertTrue(idle['stop'])
        empty = self.render(u.Timeline().panel())
        self.assertTrue(empty['exportDisabled'], 'an empty timeline offers an export')

    def test_the_list_follows_the_newest_event(self):
        timeline = dropped_in_dfu()
        for index in range(40):
            timeline.connect(at=at(3000 + index * 100), pid='0x1281')
        got = self.render(timeline.panel(source='usb'))
        self.assertTrue(got['scrolled'], 'the list does not follow the newest event')
        self.assertIn('43', got['count'])

    def test_a_button_asks_the_app_and_not_the_page(self):
        self.page.evaluate(
            "()=>{window.__asked=[];for(const k of ['usb_timeline_start','usb_timeline_stop',"
            "'usb_timeline_clear','usb_timeline_export'])window.pywebview.api[k]=async()=>{"
            "window.__asked.push(k);return {ok:true,path:'C:/x.txt'}}}")
        for selector, name in (('[data-ut-start]', 'usb_timeline_start'),
                               ('[data-ut-clear]', 'usb_timeline_clear'),
                               ('[data-ut-stop]', 'usb_timeline_stop'),
                               ('[data-ut-export]', 'usb_timeline_export')):
            with self.subTest(button=name):
                # The stopped panel offers start, the running one offers stop: a control that is
                # disabled asks nothing, so each is clicked in the state that offers it.
                panel = dropped_in_dfu()
                if name == 'usb_timeline_stop':
                    self.render(panel.panel(source='usb'))
                else:
                    panel.stop()
                    self.render(panel.panel(source='usb'))
                self.page.evaluate("()=>{document.querySelector('%s').click()}" % selector)
                self.page.wait_for_timeout(150)
                self.assertIn(name, self.page.evaluate("window.__asked"))
        note = self.page.evaluate(
            "()=>{const el=document.querySelector('[data-ut-export-note]');"
            "return el.hidden?'':el.textContent}")
        self.assertIn('C:/x.txt', note)


if __name__ == '__main__':
    unittest.main()
