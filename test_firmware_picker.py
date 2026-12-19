"""The firmware page's picker: the list is the catalogue's, and the refusal is on the page.

He pressed "download the matching build" and nothing appeared. The button did run: it
looked for the connected phone, found none, and raised a sentence that lands in the log
panel on the dashboard, which is a different page. From the firmware page it read as a
dead control.

Two things are pinned here. The refusal is kept where he pressed it, as well as in the
log. And a build he chooses is downloaded from the same catalogue the Firmware Center
reads, for the model of the phone attached now, with no journal involved: the log-named
build stays the other button's job.
"""
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import core as c
import extensions as x
import i18n
from app import Studio

ROWS = [
    {'version': '27.3', 'build': '24C69', 'signed': True, 'size': 11113171918},
    {'version': '27.2.1', 'build': '24B156', 'signed': True, 'size': 10977415204},
    {'version': '27.2', 'build': '24B119', 'signed': False, 'size': 10977446442},
]


def run_now(studio):
    """The job's body, run where the test can see its result: no thread, same call."""
    def job(title, fn):
        fn()
        return {'ok': True}
    return patch.object(studio, '_job', side_effect=job)


class Base(unittest.TestCase):
    def setUp(self):
        self.s = Studio()
        self.s._window = None
        self.s.set_language('en')

    def tearDown(self):
        self.s.set_language('ru')
        i18n.set_language('ru')

    def loaded(self, rows=ROWS, product='iPhone12,1'):
        self.s._fw_rows = list(rows)
        self.s._fw_model_name = product
        return self.s


class TestThePickerReadsOneCatalogue(Base):
    def test_the_list_is_the_one_the_center_page_reads(self):
        # One source: the same extensions.catalog the Firmware Center's button calls.
        with patch.object(self.s, '_fw_model', return_value='iPhone12,1'), \
                patch.object(x, 'catalog', return_value=list(ROWS)) as catalog, run_now(self.s):
            self.s.firmware_builds()
        catalog.assert_called_once_with('iPhone12,1')
        self.assertEqual([r['build'] for r in self.s._fw_rows], ['24C69', '24B156', '24B119'])
        self.assertEqual(self.s.state()['fw_builds_model'], 'iPhone12,1')
        self.assertEqual(len(self.s.state()['fw_builds']), 3)

    def test_the_list_says_how_many_builds_it_found(self):
        with patch.object(self.s, '_fw_model', return_value='iPhone12,1'), \
                patch.object(x, 'catalog', return_value=list(ROWS)), run_now(self.s):
            self.s.firmware_builds()
        note = self.s.state()['fw_pick_note']
        self.assertEqual(note['level'], 'ok')
        self.assertIn('iPhone12,1', note['text'])
        self.assertIn('3', note['text'])

    def test_a_model_with_no_builds_is_a_refusal_and_not_an_empty_list(self):
        with patch.object(self.s, '_fw_model', return_value='iPhone12,1'), \
                patch.object(x, 'catalog', return_value=[]), run_now(self.s):
            self.s.firmware_builds()
        note = self.s.state()['fw_pick_note']
        self.assertEqual(note['level'], 'warn')
        self.assertIn('iPhone12,1', note['text'])

    def test_no_phone_leaves_the_reason_on_the_page(self):
        # _fw_model refuses without a phone; the page is where he pressed, so it says so.
        with patch.object(self.s, '_fw_model', side_effect=ValueError('no phone here')):
            with self.assertRaises(ValueError):
                with run_now(self.s):
                    self.s.firmware_builds()
        self.assertEqual(self.s.state()['fw_pick_note']['text'], 'no phone here')
        self.assertEqual(self.s.state()['fw_builds'], [])


class TestTheChosenBuild(Base):
    def test_a_build_the_list_did_not_carry_is_refused(self):
        self.loaded()
        with patch.object(c, 'download_build') as download:
            answer = self.s.download_build('99Z999')
        self.assertFalse(answer['ok'])
        self.assertIn('error', answer)
        download.assert_not_called()

    def test_nothing_is_downloaded_before_the_list_is_loaded(self):
        with patch.object(c, 'download_build') as download:
            answer = self.s.download_build('24C69')
        self.assertFalse(answer['ok'])
        download.assert_not_called()

    def test_the_chosen_build_is_downloaded_without_a_journal(self):
        # The whole point: the log-named build is the other button's job. This one takes
        # the build he picked, for the model the list was read for.
        self.loaded()
        self.assertEqual(self.s._evidence, None)
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'iPhone11_27.3_24C69_Restore.ipsw'
            target.write_bytes(b'x')
            with patch.object(c, 'download_build', return_value=target) as download, run_now(self.s):
                self.assertTrue(self.s.download_build('24C69')['ok'])
        self.assertEqual(download.call_args[0][:2], ('iPhone12,1', '24C69'))
        # signed_only is off: an unsigned build is a file on the bench, and the restore gate
        # still refuses to install it.
        self.assertFalse(download.call_args[1]['signed_only'])
        self.assertEqual(self.s.state()['paths']['ipsw'], str(target))

    def test_a_different_phone_on_the_bench_is_refused_before_the_download(self):
        # The list was read for one model; a different phone in the cable means the wrong
        # IPSW is one press away, and the refusal comes before the question.
        self.loaded()
        with patch.object(self.s, '_fw_model', return_value='iPhone14,2'), \
                patch.object(c, 'download_build') as download:
            answer = self.s.download_build('24C69')
        self.assertFalse(answer['ok'])
        self.assertIn('iPhone14,2', answer['error'])
        self.assertIn('iPhone12,1', answer['error'])
        download.assert_not_called()

    def test_the_same_phone_downloads(self):
        self.loaded()
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'a.ipsw'
            target.write_bytes(b'x')
            with patch.object(self.s, '_fw_model', return_value='iPhone12,1'), \
                    patch.object(c, 'download_build', return_value=target) as download, run_now(self.s):
                self.assertTrue(self.s.download_build('24C69')['ok'])
        download.assert_called_once()

    def test_a_signed_build_says_the_checksum_matched(self):
        self.loaded()
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'a.ipsw'
            target.write_bytes(b'x')
            with patch.object(c, 'download_build', return_value=target), run_now(self.s):
                self.s.download_build('24C69')
        note = self.s.state()['fw_pick_note']
        self.assertEqual(note['level'], 'ok')
        self.assertIn('24C69', note['text'])

    def test_an_unsigned_build_says_it_cannot_be_installed(self):
        self.loaded()
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'b.ipsw'
            target.write_bytes(b'x')
            with patch.object(c, 'download_build', return_value=target), run_now(self.s):
                self.s.download_build('24B119')
        note = self.s.state()['fw_pick_note']
        self.assertEqual(note['level'], 'warn')
        self.assertIn('24B119', note['text'])

    def test_a_failed_download_keeps_its_reason_on_the_page(self):
        self.loaded()
        with patch.object(c, 'download_build', side_effect=ValueError('checksum did not match')):
            with self.assertRaises(ValueError):
                with run_now(self.s):
                    self.s.download_build('24C69')
        self.assertEqual(self.s.state()['fw_pick_note']['text'], 'checksum did not match')


class FakeResponse:
    def __init__(self, payload, url):
        self.payload = payload
        self.url = url

    def read(self, n=-1):
        if n is None or n < 0:
            chunk, self.payload = self.payload, b''
            return chunk
        chunk, self.payload = self.payload[:n], self.payload[n:]
        return chunk

    def geturl(self):
        return self.url

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeOpener:
    def __init__(self, payload, url):
        self.payload, self.url = payload, url

    def open(self, request, timeout=None):
        return FakeResponse(self.payload, self.url)


class TestTheDownloadStillChecks(Base):
    """The picker's download keeps the two checks the matching build has: size and hash."""

    URL = 'https://updates.cdn-apple.com/fw/iPhone11_27.3_24C69_Restore.ipsw'

    def setUp(self):
        super().setUp()
        self.payload = b'ipsw' * 8
        self.row = {'buildid': '24C69', 'signed': True, 'filesize': len(self.payload),
                    'sha256sum': hashlib.sha256(self.payload).hexdigest(), 'url': self.URL}
        self.manifest = {'ProductBuildVersion': '24C69', 'SupportedProductTypes': ['iPhone12,1']}

    def _download(self, row=None, manifest=None, check=None):
        row = row or self.row
        manifest = manifest or self.manifest
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(c, 'DATA', Path(tmp)), \
                patch.object(c, 'ipsw_catalog', return_value={'firmwares': [row]}), \
                patch.object(c, 'apple_opener', return_value=FakeOpener(self.payload, self.URL)), \
                patch.object(c, 'read_manifest', return_value=manifest):
            final = c.download_build('iPhone12,1', '24C69', signed_only=False)
            if check:
                check(final)
            return final

    def test_a_matching_download_lands_and_leaves_no_partial_file(self):
        seen = {}

        def check(final):
            seen['bytes'] = final.read_bytes()
            seen['names'] = sorted(p.name for p in final.parent.iterdir())

        self._download(check=check)
        self.assertEqual(seen['bytes'], self.payload)
        self.assertEqual(seen['names'], ['iPhone11_27.3_24C69_Restore.ipsw'])

    def test_a_wrong_checksum_leaves_nothing_behind(self):
        row = dict(self.row, sha256sum='0' * 64)
        with self.assertRaises(ValueError):
            self._download(row=row)

    def test_a_size_the_catalogue_did_not_promise_is_refused(self):
        row = dict(self.row, filesize=len(self.payload) + 1)
        with self.assertRaises(ValueError):
            self._download(row=row)

    def test_a_manifest_that_names_another_build_removes_the_file(self):
        with self.assertRaises(ValueError):
            self._download(manifest={'ProductBuildVersion': '24B119',
                                     'SupportedProductTypes': ['iPhone12,1']})


class TestTheMatchingButtonSaysWhy(Base):
    def test_a_missing_phone_is_reported_on_the_page(self):
        with patch.object(self.s, '_detect', side_effect=ValueError('connect a phone')):
            with self.assertRaises(ValueError):
                self.s._download()
        self.assertEqual(self.s.state()['fw_note']['text'], 'connect a phone')
        self.assertEqual(self.s.state()['fw_note']['level'], 'warn')

    def test_a_missing_journal_is_reported_on_the_page(self):
        self.s._device = Mock(ecid=1)
        with patch.object(self.s, '_analyse', side_effect=lambda: setattr(self.s, '_evidence', None)):
            with self.assertRaises(ValueError):
                self.s._download()
        self.assertTrue(self.s.state()['fw_note']['text'])

    def test_the_two_buttons_do_not_share_one_line(self):
        # A note kept for the picker must not print under the matching-build button.
        self.s._fw_say('pick', text='picker only', level='warn')
        self.assertIsNone(self.s.state()['fw_note'])
        self.assertEqual(self.s.state()['fw_pick_note']['text'], 'picker only')


class TestTheNoteFollowsTheLanguage(Base):
    def test_a_note_kept_as_a_key_is_re_read(self):
        self.loaded()
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'a.ipsw'
            target.write_bytes(b'x')
            with patch.object(c, 'download_build', return_value=target), run_now(self.s):
                self.s.download_build('24C69')
        english = self.s.state()['fw_pick_note']['text']
        self.s.set_language('ar')
        arabic = self.s.state()['fw_pick_note']['text']
        self.assertNotEqual(english, arabic)
        self.assertTrue(any('\u0600' <= ch <= '\u06ff' for ch in arabic), arabic)

    def test_a_note_built_in_one_language_is_read_back_in_another(self):
        # The refusal core raises for a missing engine, built in Chinese, kept as a note, then
        # read in Arabic. The sentence is the same one he saw in a Chinese window, and the note
        # has to come back in the language on screen rather than the one it was made in.
        import i18n as _i18n
        key = 'Движок не подготовлен: без irecovery режим телефона не прочитать. Подготовьте движок и нажмите «Проверить снова».'
        self.s.set_language('zh')
        built = _i18n.catalog().t(key, 'zh')
        self.assertNotEqual(built, _i18n.catalog().t(key, 'ru'))
        self.s._fw_say('pick', text=built, level='warn')
        self.s.set_language('ar')
        note = self.s.state()['fw_pick_note']
        self.assertEqual(note['text'], _i18n.catalog().t(key, 'ar'))
        self.assertNotEqual(note['text'], built)

    def test_a_refusal_with_a_value_in_it_keeps_the_value_in_every_language(self):
        # The sentence he keeps catching, with the model in it. The catalogue client raises it
        # built in the language that was on screen, the page keeps it under the button, and it
        # is read again in whatever language is on screen later. An exact-string match cannot
        # find it: no catalogue string carries this model. The template can, and the value has
        # to survive the trip, because the model is the only fact in the sentence.
        key = 'Каталог IPSW.me не вернул ни одной сборки для модели {model}.'
        raised = i18n.t(key, model='iPhone12,3')
        self.assertIn('iPhone12,3', raised)
        with patch.object(self.s, '_fw_model', return_value='iPhone12,3'), \
                patch.object(x, 'catalog', side_effect=ValueError(raised)), run_now(self.s):
            self.assertRaises(ValueError, self.s.firmware_builds)
        english = self.s.state()['fw_pick_note']
        self.assertEqual(english['text'], raised)
        for language in ('ru', 'ar', 'zh'):
            self.s.set_language(language)
            note = self.s.state()['fw_pick_note']
            self.assertIsNotNone(note, language)
            self.assertEqual(note['text'], i18n.t(key, model='iPhone12,3'), language)
            self.assertIn('iPhone12,3', note['text'], language)
            self.assertNotEqual(note['text'], raised, language)

    def test_the_engine_refusal_kept_on_the_page_is_read_in_the_language_on_screen(self):
        # The exact sentence from his report, arriving the way it arrives: raised in English by
        # the core, kept as the note under the button, then read in Russian and Arabic.
        import core as _c
        self.s.set_language('en')
        raised = _c.mode_payload_text('noengine')
        self.s._fw_say('main', text=raised, level='warn')
        for language in ('ru', 'ar'):
            self.s.set_language(language)
            note = self.s.state()['fw_note']
            self.assertIsNotNone(note, language)
            self.assertEqual(note['text'], _c.mode_payload_text('noengine'), language)
            self.assertNotEqual(note['text'], raised, language)

    def test_a_sentence_the_code_wrote_goes_instead_of_going_stale(self):
        self.s._fw_say('main', text='translated when it was written', level='warn')
        self.s.set_language('ar')
        self.assertIsNone(self.s.state()['fw_note'])


class TestThePageIsWired(Base):
    def setUp(self):
        super().setUp()
        self.html = (c.BASE / 'ui.html').read_text(encoding='utf-8')

    def test_the_page_carries_the_picker_and_both_places_for_a_refusal(self):
        for mark in ('data-fw-load', 'data-fw-build', 'data-fw-download', 'data-fw-model',
                     'data-fw-detail', 'data-fw-note', 'data-fw-pick-note'):
            self.assertIn(mark, self.html, mark)

    def test_the_page_asks_the_bridge_for_the_list_and_the_download(self):
        self.assertIn("call('firmware_builds')", self.html)
        self.assertIn("call('download_build'", self.html)

    def test_the_card_paints_a_cached_reading_through_the_catalogue(self):
        # The mode reading, the pull refusal and the archive refusal are cached in tools and
        # shown for as long as the window lives. Painted as plain strings they stayed in the
        # language they were read in, which is how an Arabic window showed a Chinese sentence.
        for call in ("sayText(mode,'text')", "sayText(mode,'need')",
                     "sayText(pull,'error')", "sayText(archive,'error')"):
            self.assertIn(call, self.html, call)
        for raw in ('state.textContent=mode.text', 'state.textContent=pull.error',
                    'state.textContent=archive.error'):
            self.assertNotIn(raw, self.html, raw)
        self.assertIn("function sayText(o,name)", self.html)

    def test_the_page_holds_no_catalogue_of_its_own(self):
        # The source may be named in a sentence; a URL, a field of its JSON or a build
        # written into the page would be a second answer to the same question.
        self.assertFalse('api.ipsw.me' in self.html, 'the page asks the catalogue directly')
        self.assertFalse('firmwares' in self.html, 'the page reads the catalogue payload')
        view = self.html[self.html.index('data-view="firmware"'):self.html.index('data-view="logs"')]
        self.assertFalse('<option' in view, 'a build list is written into the page')

    def test_the_download_button_is_dead_until_a_build_is_chosen(self):
        self.assertIn('function fwPickerButtons(){', self.html)
        self.assertIn('dl.disabled=!!(working||!state||state.busy||!chosen)', self.html)

    def test_the_rule_survives_the_end_of_a_call(self):
        # updateButtons re-enables every button when a call returns, which handed back a
        # download button that could only fail. The picker's rule runs after it.
        self.assertIn('});fwPickerButtons()}', self.html)

    def test_the_value_cells_read_left_to_right_in_arabic(self):
        # The 1.23.0 lesson: a number with a Latin unit inside an RTL paragraph.
        self.assertIn('data-fw-build class="error-input" dir="ltr"', self.html)
        self.assertIn('class="small ltr-value" data-fw-detail', self.html)


class TestTheCatalogueRow(Base):
    def test_an_unsigned_build_can_be_fetched_but_not_used_for_a_restore(self):
        row = {'buildid': '24B119', 'signed': False, 'filesize': 1, 'url': 'https://x.apple.com/a.ipsw'}
        with patch.object(c, 'ipsw_catalog', return_value={'firmwares': [row]}):
            self.assertEqual(c.catalog_row('iPhone12,1', '24B119', signed_only=False), row)
            with self.assertRaises(ValueError):
                c.catalog_row('iPhone12,1', '24B119')

    def test_a_build_the_catalogue_does_not_carry_is_refused(self):
        with patch.object(c, 'ipsw_catalog', return_value={'firmwares': []}):
            with self.assertRaises(ValueError):
                c.catalog_row('iPhone12,1', '99Z999', signed_only=False)


if __name__ == '__main__':
    unittest.main()


class TestTheModelIsReadTheSameWayAsTheDeviceCard(Base):
    """The page said the model could not be read while the device card showed it.

    device_info answers with the loader's names (product, board) in Recovery and DFU and with
    the phone's own names (ProductType, HardwareModel) in Normal mode. The picker asked only
    for `product`, so on a booted phone it found nothing and reported a read failure about a
    phone the dashboard beside it was reading correctly.
    """

    def test_a_phone_in_normal_mode_gives_its_model(self):
        info = {'mode': 'Normal', 'ProductType': 'iPhone13,2', 'ProductVersion': '27.2',
                'BuildVersion': '24B119', 'HardwareModel': 'D53gAP',
                'product': 'iPhone13,2', 'board': 'D53gAP'}
        with patch.object(x, 'device_info', return_value=info), patch.object(c, 'check_engine'):
            self.assertEqual(self.s._fw_model('/engine'), 'iPhone13,2')

    def test_the_phones_own_key_name_is_enough_on_its_own(self):
        # Even a device_info that carries only the phone's own names answers the question.
        info = {'mode': 'Normal', 'ProductType': 'iPhone13,2'}
        with patch.object(x, 'device_info', return_value=info), patch.object(c, 'check_engine'):
            self.assertEqual(self.s._fw_model('/engine'), 'iPhone13,2')

    def test_a_refusal_says_what_the_read_produced(self):
        info = {'mode': 'Normal', 'product': '', 'ProductType': ''}
        with patch.object(x, 'device_info', return_value=info), patch.object(c, 'check_engine'):
            with self.assertRaises(ValueError) as caught:
                self.s._fw_model('/engine')
        self.assertIn('Normal', str(caught.exception))
        self.assertNotIn('{read}', str(caught.exception))
        self.assertNotIn('{mode}', str(caught.exception))

    def test_the_list_is_built_for_the_model_the_phone_gave(self):
        info = {'mode': 'Normal', 'ProductType': 'iPhone13,2'}
        with patch.object(x, 'device_info', return_value=info), patch.object(c, 'check_engine'), \
                patch.object(x, 'catalog', return_value=list(ROWS)) as catalog, run_now(self.s):
            self.s.firmware_builds()
        catalog.assert_called_once_with('iPhone13,2')
        self.assertEqual(self.s._fw_model_name, 'iPhone13,2')
        self.assertEqual(len(self.s._fw_rows), 3)


class TestTheEngineDownloadCarriesItsReason(Base):
    """The card showed "the engine is here" above "downloading, 0.0 MB".

    Both lines were true and neither said why: an engine that answers and is short a tool is
    downloaded again, and the progress carried no reason, so the page could not tell that
    download apart from a first install.
    """

    def test_the_progress_says_why_it_is_downloading(self):
        seen = {}

        def payload(repo, dest, progress=None, sums_text=None):
            progress({'phase': 'download', 'done': 0, 'total': None})
            seen.update(self.s._engine_progress)
            return 7

        with patch.object(x, 'verified_latest_sums', return_value=('sums', 'primary')), \
             patch.object(x, 'engine_payload', side_effect=payload), \
             patch.object(c, 'payload_engine', return_value=Path('/engine')):
            self.s._download_payload('missing_tools', ['idevicesyslog'])
        self.assertEqual(seen.get('reason'), 'missing_tools')
        self.assertEqual(seen.get('tools'), ['idevicesyslog'])
        self.assertEqual(self.s._engine_progress['state'], 'ok')

    def test_a_first_install_says_it_is_a_first_install(self):
        def payload(repo, dest, progress=None, sums_text=None):
            progress({'phase': 'download', 'done': 0, 'total': None})
            return 7

        with patch.object(x, 'verified_latest_sums', return_value=('sums', 'primary')), \
             patch.object(x, 'engine_payload', side_effect=payload), \
             patch.object(c, 'payload_engine', return_value=Path('/engine')):
            self.s._download_payload()
        self.assertEqual(self.s._engine_progress['state'], 'ok')


class TestTheCatalogShowsHumanSizes(unittest.TestCase):
    """The catalogue's own JSON printed raw byte counts beside build ids.

    Every other place in the app prints the same file as 11.7 GB; a number like 11708773936 is
    one a technician has to divide in his head before he can compare two builds.
    """

    def test_the_size_uses_the_pages_own_units(self):
        from app import fw_size
        self.assertEqual(fw_size(11708773936), '11.7 GB')
        self.assertEqual(fw_size(11505867154), '11.5 GB')

    def test_the_catalog_branch_prints_it_beside_the_bytes(self):
        source = (c.BASE / 'app.py').read_text(encoding='utf-8')
        self.assertIn("result=[{**row,'size_text':fw_size(row.get('size'))} for row in rows]", source,
                      'the catalogue rows must carry the readable size as well as the byte count')


class TestACancelledDialogStillAnswers(Base):
    """A click that produces nothing is the defect, whatever the cause turns out to be.

    `utility` returned a bare {'ok':False} when the folder picker was cancelled or the owner
    confirmation was declined, and the page logs only what a call returns as an error - so the
    button looked dead with no line anywhere.
    """

    def test_a_cancelled_folder_picker_says_so(self):
        with patch.object(self.s, '_dialog', return_value=None):
            answer = self.s.utility('backup')
        self.assertFalse(answer['ok'])
        self.assertIn('No folder was chosen', answer.get('error') or '')

    def test_a_declined_confirmation_says_so(self):
        window = Mock()
        window.create_confirmation_dialog.return_value = False
        self.s._window = window
        with patch.object(self.s, '_dialog', return_value='/tmp/somewhere'):
            answer = self.s.utility('backup')
        self.assertFalse(answer['ok'])
        self.assertIn('not confirmed', answer.get('error') or '')
