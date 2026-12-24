"""What the IMEI check asks, and what it accepts as an answer.

No test here touches a network: every call hands `check` a `post` that records the request
and returns the bytes the test wrote. Two things are held to:

  * the request is the one the published reversal describes, exactly once per press, with
    nothing sent when there is no number to send;
  * a word the program does not know never becomes a verdict. The only verdict the module
    may produce from an answer is one the service entry lists, and today that list holds
    one word: the registered one.

The fixture is the shape the Jan 2025 write-up published (model, status, active, maker,
amount, IMEI, trials). It is a fixture, not a claim that the service still answers in it:
`imeicheck.parse` is what is under test, not the network.
"""
import io
import json
import socket
import tempfile
import unittest
import urllib.error
from datetime import datetime
from pathlib import Path

import egyptreg
import imeicheck

IMEI = '353045111597868'

# The field names and the words of the published sample, with the values it carried.
SAMPLE = {
    'model': 'Apple A2221/Apple iPhone 11',
    'status': 'REGISTERED',
    'active': 'ACTIVE',
    'manufacturerName': 'Apple',
    'amount': 0.0,
    'deviceImeiNumber': IMEI,
    'numberOfTrialsLeft': 8,
}


def answer(body=None, status=200):
    """A post that answers with this body and records that it was called."""
    text = json.dumps(SAMPLE if body is None else body)

    def post(url, headers, data, timeout):
        post.calls.append({'url': url, 'headers': dict(headers), 'body': data, 'timeout': timeout})
        return status, text

    post.calls = []
    return post


def raises(error):
    def post(url, headers, data, timeout):
        post.calls.append({'url': url})
        raise error

    post.calls = []
    return post


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.store = self.dir / imeicheck.FILENAME
        self.settings = self.dir / imeicheck.SETTINGS
        self.now = datetime(2026, 12, 24, 22, 40)

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, imei=IMEI, post=None, force=True, service=None):
        return imeicheck.check(imei, service=service, path=self.store,
                               settings_path=self.settings, now=self.now,
                               force=force, post=post or answer())


class TheRequest(Base):
    def test_one_request_with_the_published_shape(self):
        post = answer()
        result = self.check(post=post)
        self.assertEqual(len(post.calls), 1, 'a press is exactly one request')
        call = post.calls[0]
        spec = imeicheck.DEFAULT_SERVICES['eg-telephony']
        self.assertEqual(call['url'], spec['url'])
        self.assertEqual(json.loads(call['body'].decode('utf-8')), {'imeiNumber': [IMEI]})
        self.assertEqual(call['headers'].get('User-Agent'), 'NTRA')
        self.assertEqual(call['headers'].get('Content-Type'), 'application/json')
        self.assertEqual(call['timeout'], imeicheck.TIMEOUT)
        self.assertEqual(result['service'], 'eg-telephony')
        self.assertEqual(result['http'], 200)

    def test_nothing_is_sent_for_a_number_the_service_would_reject(self):
        for imei, reason in (('', 'no_imei'), ('12345', 'bad_imei'),
                             ('3530451115978689', 'bad_imei'), ('35304511159786a', 'bad_imei')):
            post = answer()
            result = self.check(imei=imei, post=post)
            self.assertEqual(post.calls, [], 'no request for %r' % imei)
            self.assertEqual(result['state'], 'skipped')
            self.assertEqual(result['reason'], reason)
            self.assertEqual(result['verdict'], '')

    def test_a_service_that_is_not_configured_is_not_egypt_by_default(self):
        post = answer()
        result = self.check(post=post, service='not-a-service')
        self.assertEqual(post.calls, [])
        self.assertEqual(result['reason'], 'no_service')
        self.assertEqual(result['verdict'], '')


class TheAnswer(Base):
    def test_the_published_answer_reads_as_registered(self):
        result = self.check()
        self.assertEqual(result['state'], 'answer')
        self.assertEqual(result['verdict'], 'registered')
        self.assertEqual(result['word'], 'REGISTERED')
        self.assertEqual(result['fields']['model'], 'Apple A2221/Apple iPhone 11')
        self.assertEqual(result['fields']['device'], 'ACTIVE')
        self.assertEqual(result['fields']['amount'], '0.0')
        self.assertEqual(result['trials'], 8)
        self.assertFalse(result['trials_spent'])

    def test_the_other_word_the_app_shows_is_not_guessed(self):
        """«UNREGISTERED» is not in any published raw answer, so it is not a verdict here."""
        result = self.check(post=answer(dict(SAMPLE, status='UNREGISTERED')))
        self.assertEqual(result['state'], 'unknown')
        self.assertEqual(result['verdict'], '')
        self.assertEqual(result['word'], 'UNREGISTERED')
        self.assertEqual(result['reason'], 'unknown_word')

    def test_a_word_nobody_has_seen_is_kept_and_not_read_as_a_verdict(self):
        result = self.check(post=answer(dict(SAMPLE, status='PENDING_CUSTOMS')))
        self.assertEqual(result['verdict'], '')
        self.assertEqual(result['word'], 'PENDING_CUSTOMS')
        self.assertEqual(result['reason'], 'unknown_word')

    def test_an_answer_that_is_not_json_is_not_an_answer(self):
        def html(url, headers, data, timeout):
            return 200, '<html>Service unavailable</html>'

        result = self.check(post=html)
        self.assertEqual(result['state'], 'unknown')
        self.assertEqual(result['reason'], 'not_json')
        self.assertIn('Service unavailable', result['raw'])

    def test_an_answer_with_no_field_the_program_knows_is_not_an_answer(self):
        result = self.check(post=answer({'result': 'ok'}))
        self.assertEqual(result['state'], 'unknown')
        self.assertEqual(result['reason'], 'no_fields')
        self.assertEqual(result['verdict'], '')

    def test_an_envelope_one_level_down_is_still_read(self):
        """A service that wraps its answer in one object is tolerated; a field is only used
        when it is found, so the guess is about shape and nothing else."""
        result = self.check(post=answer({'data': dict(SAMPLE)}))
        self.assertEqual(result['verdict'], 'registered')
        self.assertEqual(result['fields']['model'], 'Apple A2221/Apple iPhone 11')

    def test_zero_trials_is_reported_and_never_hidden(self):
        result = self.check(post=answer(dict(SAMPLE, numberOfTrialsLeft=0)))
        self.assertEqual(result['trials'], 0)
        self.assertTrue(result['trials_spent'])


class TheReplyItself(Base):
    """His rule: the service's reply is kept verbatim and shown before our reading of it."""

    def test_the_reply_is_kept_byte_for_byte_in_a_file_of_its_own(self):
        result = self.check()
        self.assertEqual(result['raw'], json.dumps(SAMPLE), 'the reply is kept as it came')
        path = Path(result['raw_path'])
        self.assertTrue(path.exists(), 'the reply has a file of its own')
        self.assertEqual(path.read_text(encoding='utf-8'), json.dumps(SAMPLE),
                         'the file holds the bytes that arrived, not a re-serialised copy')
        self.assertIn(imeicheck.RAW_DIR, str(path))
        self.assertIn(IMEI, path.name)

    def test_a_refusal_body_is_kept_too(self):
        error = urllib.error.HTTPError('https://example.invalid', 403, 'blocked', {},
                                        io.BytesIO(b'{"message":"blocked","supportID":"X1"}'))
        result = self.check(post=raises(error))
        self.assertIn('supportID', result['raw'])
        self.assertIn('supportID', Path(result['raw_path']).read_text(encoding='utf-8'))

    def test_the_reply_row_comes_before_every_label_of_ours(self):
        card = TheCard.card(self, check=self.check())
        keys = [row['key'] for row in card['rows']]
        self.assertLess(keys.index('check_raw'), keys.index('check_word'),
                        'the reply is above the word')
        self.assertLess(keys.index('check_word'), keys.index('check_status'),
                        'the service word is above our reading')
        self.assertEqual(TheCard.row(card, 'check_raw')['value'], json.dumps(SAMPLE))
        self.assertEqual(TheCard.row(card, 'check_status')['note'], egyptreg.VERDICT_NOTE)
        self.assertTrue(TheCard.row(card, 'check_raw')['copy'], 'the reply can be copied as it came')

    def test_the_saved_answer_still_carries_the_reply_and_its_file(self):
        self.check()
        held = self.check(force=False)
        self.assertEqual(held['raw'], json.dumps(SAMPLE))
        self.assertIn(imeicheck.RAW_DIR, held['raw_path'])


class TheRefusals(Base):
    def _error(self, code, body=b'{"message":"no"}'):
        return urllib.error.HTTPError(imeicheck.DEFAULT_SERVICES['eg-telephony']['url'], code,
                                      'error', {}, io.BytesIO(body))

    def test_400_is_a_number_the_service_rejected(self):
        result = self.check(post=raises(self._error(400)))
        self.assertEqual((result['state'], result['reason']), ('refused', 'refused_number'))
        self.assertEqual(result['verdict'], '')

    def test_404_is_a_model_the_service_does_not_know(self):
        result = self.check(post=raises(self._error(404)))
        self.assertEqual(result['reason'], 'unknown_model')

    def test_403_is_a_blocked_connection(self):
        result = self.check(post=raises(self._error(403)))
        self.assertEqual(result['reason'], 'blocked')
        self.assertEqual(result['verdict'], '')

    def test_a_timeout_is_no_answer_and_says_so(self):
        result = self.check(post=raises(socket.timeout()))
        self.assertEqual(result['state'], 'silent')
        self.assertEqual(result['reason'], 'timeout')
        self.assertEqual(result['verdict'], '')

    def test_a_refused_connection_is_no_answer(self):
        result = self.check(post=raises(urllib.error.URLError('no route')))
        self.assertEqual(result['state'], 'silent')
        self.assertEqual(result['reason'], 'no_answer')
        self.assertEqual(result['verdict'], '')


class TheStore(Base):
    def test_a_page_render_never_asks(self):
        post = answer()
        self.assertIsNone(self.check(post=post, force=False))
        self.assertEqual(post.calls, [])

    def test_the_answer_is_stored_and_read_back_without_asking_again(self):
        post = answer()
        self.check(post=post)
        self.assertEqual(len(post.calls), 1)
        again = answer()
        held = self.check(post=again, force=False)
        self.assertEqual(again.calls, [], 'a render reads the store, it does not ask')
        self.assertTrue(held['cached'])
        self.assertEqual(held['verdict'], 'registered')
        self.assertEqual(held['word'], 'REGISTERED')
        self.assertEqual(held['service'], 'eg-telephony')

    def test_a_failed_ask_is_kept_so_the_card_can_show_why(self):
        self.check(post=raises(socket.timeout()))
        held = self.check(force=False)
        self.assertEqual(held['reason'], 'timeout')
        self.assertEqual(held['verdict'], '')

    def test_an_unreadable_store_is_not_an_answer(self):
        self.store.write_text('{not json', encoding='utf-8')
        self.assertIsNone(self.check(force=False))

    def test_two_services_do_not_share_a_record(self):
        self.check(post=answer())
        self.settings.write_text(json.dumps({'active': 'eg-telephony', 'services': {
            'other': {'label': 'Other', 'countries': ['EG'], 'url': 'https://example.invalid/check',
                      'body': {'imei': '{imei}'}, 'fields': {'status': 'state'},
                      'verdicts': {'REGISTERED': 'registered'}}}}), encoding='utf-8')
        self.assertIsNone(self.check(service='other', force=False),
                          'a record is keyed by the service that gave it')


class TheSettings(Base):
    def test_one_service_and_one_country_are_all_this_build_proves(self):
        table = imeicheck.services(self.settings)
        self.assertEqual(list(table['items']), ['eg-telephony'])
        self.assertEqual(table['active'], 'eg-telephony')
        self.assertEqual(imeicheck.countries(self.settings), ['EG'])
        entry = table['items']['eg-telephony']
        self.assertFalse(entry['documented'], 'the entry says it is undocumented')
        self.assertFalse(entry['needs_key'], 'no key, no account, no login')
        self.assertEqual(entry['verdicts'], {'REGISTERED': 'registered'},
                         'only the word that is proven is a verdict')

    def test_a_second_service_is_a_record_not_a_change_to_the_code(self):
        """The whole point of the settings file: a second service needs no new code."""
        self.settings.write_text(json.dumps({
            'active': 'xx-registry',
            'services': {
                'xx-registry': {
                    'label': 'XX registry', 'operator': 'XX', 'countries': ['EG', 'SA'],
                    'url': 'https://example.invalid/imei', 'method': 'POST',
                    'headers': {'Content-Type': 'application/json'},
                    'body': {'number': '{imei}'},
                    'fields': {'status': 'state', 'model': 'model'},
                    'verdicts': {'REGISTERED': 'registered', 'BLOCKED': 'unregistered'},
                }
            }}), encoding='utf-8')
        table = imeicheck.services(self.settings)
        self.assertEqual(sorted(table['items']), ['eg-telephony', 'xx-registry'])
        self.assertEqual(imeicheck.countries(self.settings), ['EG', 'SA'])
        post = answer({'state': 'BLOCKED', 'model': 'iPhone 12'})
        result = imeicheck.check(IMEI, path=self.store, settings_path=self.settings,
                                 now=self.now, post=post)
        self.assertEqual(len(post.calls), 1)
        self.assertEqual(post.calls[0]['url'], 'https://example.invalid/imei')
        self.assertEqual(json.loads(post.calls[0]['body'].decode('utf-8')), {'number': IMEI})
        self.assertEqual(result['service'], 'xx-registry')
        self.assertEqual(result['verdict'], 'unregistered')

    def test_the_settings_file_cannot_take_the_proven_service_away(self):
        self.settings.write_text(json.dumps({'services': {}}), encoding='utf-8')
        self.assertEqual(list(imeicheck.services(self.settings)['items']), ['eg-telephony'])

    def test_the_country_list_is_never_padded_to_a_number(self):
        codes = imeicheck.countries(self.settings)
        self.assertEqual(len(codes), 1, 'one service covers one country: no entry was invented')
        for code in codes:
            self.assertRegex(code, r'^[A-Z]{2}$')


class TheCard(Base):
    def card(self, check=None):
        fields = {'serial': 'F17ABCDEFGHI', 'imei': IMEI, 'imei2': '', 'product': 'iPhone13,2'}
        return egyptreg.card(fields=fields, model='iPhone 12', path=self.dir / 'record.json',
                             now=self.now, check=check,
                             services=imeicheck.services(self.settings))

    @staticmethod
    def row(card, key):
        for item in card['rows']:
            if item['key'] == key:
                return item
        raise AssertionError('no row %r in %r' % (key, [item['key'] for item in card['rows']]))

    def test_the_card_names_the_service_and_the_countries_it_covers(self):
        card = self.card()
        self.assertEqual(self.row(card, 'service')['value'], 'Telephony (تليفوني) — NTRA')
        self.assertEqual(self.row(card, 'countries')['value'], 'EG')
        self.assertEqual(card['countries'], ['EG'])
        self.assertEqual(card['check_state_key'], imeicheck.STATE['never'])

    def test_an_answer_is_a_row_that_says_where_it_came_from(self):
        card = self.card(check=self.check())
        status = self.row(card, 'check_status')
        self.assertEqual(status['state'], 'read')
        self.assertEqual(status['value'], 'Зарегистрирован')
        self.assertTrue(status['translate'], 'a verdict word is translated')
        self.assertEqual(status['note'], egyptreg.VERDICT_NOTE,
                         'our reading says it is a reading, and points at the reply above')
        self.assertEqual(self.row(card, 'check_word')['value'], 'REGISTERED')
        self.assertEqual(self.row(card, 'check_model')['value'], 'Apple A2221/Apple iPhone 11')
        self.assertEqual(self.row(card, 'check_trials')['value'], '8')
        self.assertEqual(card['check']['verdict'], 'registered')

    def test_an_unrecognised_word_never_becomes_a_registration(self):
        card = self.card(check=self.check(post=answer(dict(SAMPLE, status='UNKNOWN'))))
        status = self.row(card, 'check_status')
        self.assertEqual(status['state'], 'refused')
        self.assertEqual(status['reason'], 'unknown_word')
        self.assertEqual(self.row(card, 'check_word')['value'], 'UNKNOWN')
        self.assertEqual(card['status'], '', 'nothing was typed, so nothing is the answer')

    def test_the_service_answer_does_not_write_the_technicians_record(self):
        self.card(check=self.check())
        stored = json.loads((self.dir / 'record.json').read_text(encoding='utf-8'))
        self.assertEqual(stored['F17ABCDEFGHI']['status'], '',
                         'a service answer is drawn, not typed: it never becomes his status')

    def test_the_button_is_dead_without_an_imei(self):
        fields = {'serial': 'F17ABCDEFGHI', 'imei': '', 'product': 'iPhone13,2'}
        card = egyptreg.card(fields=fields, model='iPhone 12', path=self.dir / 'record.json',
                             now=self.now, services=imeicheck.services(self.settings))
        self.assertFalse(card['can_check'])

    def test_the_button_is_dead_once_the_service_says_no_trials_are_left(self):
        card = self.card(check=self.check(post=answer(dict(SAMPLE, numberOfTrialsLeft=0))))
        self.assertFalse(card['can_check'])
        self.assertEqual(card['check_state_key'], imeicheck.STATE['trials_spent'])

    def test_a_cached_answer_says_when_it_arrived(self):
        self.check()
        card = self.card(check=self.check(force=False))
        self.assertEqual(card['check_state_key'], imeicheck.STATE['cached'])
        self.assertIn('2026-12-24', card['check_state_fields']['at'])


class TheStrip(Base):
    def test_the_pre_intake_cell_reads_the_service_answer_with_its_date(self):
        import details
        card = egyptreg.card(fields={'serial': 'F17ABCDEFGHI', 'imei': IMEI}, model='iPhone 12',
                             path=self.dir / 'record.json', now=self.now, check=self.check(),
                             services=imeicheck.services(self.settings))
        cell = details.pre_intake(mdm={}, egypt=card)['cells'][1]
        self.assertEqual(cell['word'], 'Зарегистрирован')
        self.assertEqual(cell['tone'], 'good')
        self.assertEqual(cell['fields']['service'], 'Telephony (تليفوني) — NTRA')

    def test_a_typed_status_still_reads_as_his_own(self):
        import details
        card = egyptreg.card(fields={'serial': 'F17ABCDEFGHI', 'imei': IMEI}, model='iPhone 12',
                             path=self.dir / 'record.json', now=self.now, action='unregistered',
                             services=imeicheck.services(self.settings))
        cell = details.pre_intake(mdm={}, egypt=card)['cells'][1]
        self.assertEqual(cell['word'], 'Не зарегистрирован')
        self.assertIn('Ты поставил этот статус сам', cell['line'])


if __name__ == '__main__':
    unittest.main()
