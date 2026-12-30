"""The pre-restore panel in the app's own page: one component per state, and the mark on a row.

The payloads come from `prerestore` through its own read path, the signing question answered by
a stub, and the page is `ui.html` exactly as the app ships it. What is asserted here is what a
technician sees: two values side by side, a mark on the row whose values differ, and Apple's own
answer or the sentence that says the check did not run.
"""
import json
import tempfile
import unittest
from pathlib import Path

import app as A
import core as c
import prerestore

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # a machine without the browser package still runs the rest of the suite
    sync_playwright = None

from test_prerestore import FIELDS, Answer, ask, ipsw, manifest

VIEWPORT = {'width': 1400, 'height': 1600}


def payloads():
    """One panel per state, built by the same functions the app calls."""
    def panel(**kwargs):
        return prerestore.panel(prerestore.read(ipsw(kwargs.pop('build', None)),
                                                kwargs.pop('fields', FIELDS),
                                                ask=kwargs.pop('ask', ask()), **kwargs))
    return {
        'ok': panel(),
        'mismatch': panel(build=manifest(board_id=0x0E)),
        'unsigned': panel(ask=ask(Answer(False, 94, "This device isn't eligible."))),
        'not_run': panel(ask=ask(ValueError('Не удалось связаться с Apple TSS: timeout'))),
        'no_phone': panel(fields={}, mode='booted'),
        'no_identity': panel(build=manifest(board='d53pap')),
        'no_manifest': prerestore.panel(prerestore.read('', FIELDS)),
    }


@unittest.skipIf(sync_playwright is None, 'needs a browser')
class ThePanelInThePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        c.DATA = Path(cls.tmp.name)
        cls.studio = A.Studio()
        cls.base = cls.studio.state()
        cls.panels = payloads()
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(headless=True, args=['--no-sandbox'],
                                             executable_path='/usr/bin/google-chrome')
        cls.ctx = cls.browser.new_context(viewport=VIEWPORT, bypass_csp=True)
        cls.page = cls.ctx.new_page()
        cls.page.set_content(A.ui_html())
        cls.page.evaluate("window.pywebview={api:{state:()=>null,pre_restore_check:async()=>null}};"
                          "window.dispatchEvent(new Event('pywebviewready'))")
        cls.page.wait_for_timeout(200)
        cls.page.evaluate("for(let i=1;i<9999;i++){clearInterval(i);clearTimeout(i)}")
        cls.page.evaluate("()=>{page('firmware')}")

    @classmethod
    def tearDownClass(cls):
        cls.ctx.close()
        cls.browser.close()
        cls.pw.stop()
        cls.tmp.cleanup()

    def render(self, name, language='ru'):
        payload = dict(self.base)
        payload['pre_restore'] = self.panels[name]
        self.page.evaluate("(l)=>{setLanguage(l)}", language)
        self.page.evaluate("()=>{window.__preLast=null}")
        self.page.evaluate("(s)=>{render(s)}", payload)
        return self.page.evaluate(
            "()=>{const seen=[];for(const el of document.querySelectorAll('[data-pre-view]'))"
            "{if(!el.hidden)seen.push({view:el.dataset.preView,text:el.innerText.replace(/\\s+/g,' ').trim()})}"
            "return {seen:seen,state:document.querySelector('[data-pre-state]').innerText.trim()}}")

    def test_each_state_switches_to_its_own_component_and_leaves_nothing_empty(self):
        for name, view in (('ok', 'read'), ('mismatch', 'read'), ('unsigned', 'read'),
                           ('not_run', 'read'), ('no_phone', 'read'),
                           ('no_manifest', 'no_manifest')):
            with self.subTest(state=name):
                got = self.render(name)
                self.assertEqual(len(got['seen']), 1, got['seen'])
                self.assertEqual(got['seen'][0]['view'], view)
                self.assertTrue(got['seen'][0]['text'], 'the %s component is empty' % name)
                self.assertTrue(got['state'], 'the state line is empty')

    def test_the_row_whose_values_differ_is_marked_and_the_others_are_not(self):
        self.render('mismatch')
        marks = self.page.evaluate(
            "()=>Array.from(document.querySelectorAll('[data-pre-rows] .pre-row'))"
            ".map(row=>[row.children[0].textContent,row.classList.contains('is-diff'),"
            "row.children[1].textContent,row.children[2].textContent])")
        marked = [item for item in marks if item[1]]
        self.assertEqual(len(marked), 1, marks)
        self.assertEqual(marked[0][2], '0x0E')
        self.assertEqual(marked[0][3], '0x0C')
        self.assertIn('Плата', marked[0][0])

    def test_a_matching_render_marks_no_row(self):
        self.render('ok')
        marked = self.page.evaluate(
            "()=>Array.from(document.querySelectorAll('[data-pre-rows] .is-diff')).length")
        self.assertEqual(marked, 0)

    def test_a_field_one_side_does_not_carry_says_so_in_that_cell(self):
        self.render('ok')
        cells = self.page.evaluate(
            "()=>Array.from(document.querySelectorAll('[data-pre-rows] .pre-row'))"
            ".map(row=>[row.children[1].textContent,row.children[2].textContent])")
        # The build and the ECID: one side of each carries nothing, and the cell says which.
        self.assertIn(['нет в файле', '0x0016691126F0802E'], cells)
        self.assertIn(['18.2 · 22C152', 'не прочитано в телефоне'], cells)

    def test_apple_own_words_are_shown_verbatim(self):
        self.render('unsigned')
        answer = self.page.evaluate(
            "()=>{const box=document.querySelector('[data-pre-answer-box]');"
            "const pre=document.querySelector('[data-pre-answer]');"
            "return box&&!box.hidden?pre.textContent:''}")
        self.assertEqual(answer.strip(), "This device isn't eligible.")

    def test_a_check_that_did_not_run_says_so_and_keeps_the_detail_on_its_own_line(self):
        self.render('not_run')
        text = self.page.evaluate(
            "()=>document.querySelector('[data-pre-sign]').innerText")
        self.assertIn('не выполнена', text)
        # Apple never answered, so there is no answer box: the check's own fragment sits on a
        # line of its own, under the sentence, and not inside it.
        box = self.page.evaluate(
            "()=>{const b=document.querySelector('[data-pre-answer-box]');return b?!b.hidden:null}")
        self.assertFalse(box)
        detail = self.page.evaluate(
            "()=>{const p=document.querySelector('[data-pre-detail]');"
            "return p&&!p.hidden?[p.innerText, document.querySelector('[data-pre-detail-text]').textContent]:null}")
        self.assertIsNotNone(detail)
        self.assertIn('timeout', detail[1])
        self.assertIn('Подробность', detail[0])
        self.assertNotIn('timeout', text)

    def test_the_file_side_is_shown_when_the_phone_was_not_read(self):
        got = self.render('no_phone')
        self.assertIn('22C152', got['seen'][0]['text'])
        self.assertIn('iPhone13,2', got['seen'][0]['text'])
        identities = self.page.evaluate(
            "()=>{const box=document.querySelector('[data-pre-identities-box]');"
            "return box&&!box.hidden?box.innerText.replace(/\\s+/g,' '):''}")
        self.assertIn('ApBoardID', identities)
        rows = self.page.evaluate(
            "()=>{const box=document.querySelector('[data-pre-rows-box]');return box?!box.hidden:null}")
        self.assertFalse(rows)

    def test_the_identities_list_appears_when_the_file_has_none_for_this_board(self):
        self.render('no_identity')
        identities = self.page.evaluate(
            "()=>{const box=document.querySelector('[data-pre-identities-box]');"
            "return box&&!box.hidden?box.innerText:''}")
        self.assertIn('d53pap', identities)

    def test_the_arabic_render_carries_the_comparison_and_no_placeholder(self):
        got = self.render('mismatch', 'ar')
        text = got['seen'][0]['text']
        self.assertIn('المقارنة', text)
        self.assertIn('0x0E', text)
        self.assertIn('مختلف', text)
        for bad in ('undefined', 'null', '{n}', '{d}', '{status}'):
            self.assertNotIn(bad, text)

    def test_the_button_asks_the_app_and_paints_what_comes_back(self):
        self.page.evaluate(
            "(payload)=>{window.pywebview.api.pre_restore_check=async()=>({ok:true,pre_restore:payload})}",
            self.panels['mismatch'])
        self.page.evaluate("()=>{window.__preLast=null}")
        self.page.evaluate("()=>{document.querySelector('[data-pre-check]').click()}")
        self.page.wait_for_timeout(150)
        line = self.page.evaluate("()=>document.querySelector('[data-pre-state]').innerText")
        self.assertIn('1', line)
        marked = self.page.evaluate(
            "()=>Array.from(document.querySelectorAll('[data-pre-rows] .is-diff')).length")
        self.assertEqual(marked, 1)

    def test_every_state_renders_without_a_placeholder_or_a_throw(self):
        logged = []
        self.page.on('console', lambda message: logged.append(message.text))
        for name in self.panels:
            for language in ('ru', 'en', 'ar'):
                with self.subTest(state=name, language=language):
                    got = self.render(name, language)
                    text = json.dumps(got, ensure_ascii=False)
                    for bad in ('undefined', 'null', 'NaN'):
                        self.assertNotIn(bad, text)
        self.assertEqual([line for line in logged if 'render' in line and 'failed' in line], [])


if __name__ == '__main__':
    unittest.main()
