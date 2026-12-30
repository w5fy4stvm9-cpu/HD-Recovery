"""The pre-restore panel's answers: two values side by side, and Apple's own reply or none.

Every case here is built from a real BuildManifest.plist inside a real zip and a dict of the
fields `irecovery -q` prints, and the signing question is answered by a stub standing where
`tss.check` stands - because what this module promises is not that Apple is online, it is that
the panel never states a signing answer it did not receive.
"""
import json
import plistlib
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import core as c
import prerestore
import tss

PRODUCT = 'iPhone13,2'
BOARD = 'd53gAP'
ECID = '0x0016691126F0802E'
NONCE = 'aabbccdd' * 8
FIELDS = {'CPID': '0x8110', 'BDID': '0x0C', 'ECID': ECID, 'MODEL': BOARD, 'PRODUCT': PRODUCT,
          'NAME': 'iPhone 13', 'CPFM': '0x03', 'NONC': NONCE, 'SNON': '11' * 20,
          'SRTG': 'iBOOT-11881.0.0.0.0'}


def manifest(board=BOARD, board_id=0x0C, chip=0x8110, product=PRODUCT, identity=True,
             chip_field=True):
    """A BuildManifest carrying the identity the app restores with."""
    component = {'Digest': b'digest', 'Info': {'RestoreRequestRules': []}}
    entry = {'Info': {'DeviceClass': board, 'RestoreBehavior': 'Update',
                      'Variant': 'Customer Upgrade Install (IPSW)'},
             'ApBoardID': board_id, 'ApSecurityDomain': 1, 'UniqueBuildID': b'uniq',
             'Manifest': {'KernelCache': component}}
    if chip_field:
        entry['ApChipID'] = chip
    return {'ProductVersion': '18.2', 'ProductBuildVersion': '22C152',
            'SupportedProductTypes': [product],
            'BuildIdentities': [entry] if identity else []}


def ipsw(build=None):
    """A real .ipsw: a zip with a BuildManifest.plist in it, which is all this reads."""
    folder = tempfile.mkdtemp()
    path = Path(folder) / 'iPhone.ipsw'
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr('BuildManifest.plist', plistlib.dumps(build or manifest()))
    return str(path)


class Answer:
    """What `tss.check` returns when Apple says yes or no. Never a guess about Apple."""

    def __init__(self, signed=True, status=0, message='SUCCESS', ticket=48):
        self.signed = signed
        self.status = status
        self.message = message
        self.ticket_bytes = ticket
        self.checked_at = '2026-12-30T05:10:00+00:00'
        self.fuse = 'production'
        self.version = '18.2'
        self.build = '22C152'


def ask(answer=None, seen=None):
    def call(manifest_, device, timeout=None, apnonce=None, sepnonce=None):
        if seen is not None:
            seen.update({'device': device, 'apnonce': apnonce, 'sepnonce': sepnonce,
                         'timeout': timeout})
        if isinstance(answer, Exception):
            raise answer
        return answer or Answer()
    return call


def read(fields=None, mode='recovery', answer=None, seen=None, build=None, asker=None):
    return prerestore.read(ipsw(build), FIELDS if fields is None else fields, mode=mode,
                           ask=asker or ask(answer, seen))


def row(panel, key):
    return next(item for item in panel['rows'] if item['key'] == key)


class TheComparison(unittest.TestCase):
    def test_the_three_paired_fields_are_compared_and_the_rest_are_not(self):
        panel = prerestore.panel(read())
        self.assertEqual([item['key'] for item in panel['rows']],
                         ['chip', 'board', 'board_name', 'model', 'build', 'ecid'])
        for key in ('chip', 'board', 'board_name', 'model'):
            self.assertIs(row(panel, key)['differs'], False, key)
        # One side of these two carries nothing, so there is nothing to compare: not a match.
        for key in ('build', 'ecid'):
            self.assertIsNone(row(panel, key)['differs'], key)

    def test_one_differing_field_is_marked_and_the_others_are_not(self):
        panel = prerestore.panel(read(build=manifest(board_id=0x0E)))
        self.assertIs(row(panel, 'board')['differs'], True)
        for key in ('chip', 'board_name', 'model'):
            self.assertIs(row(panel, key)['differs'], False, key)
        self.assertEqual((panel['counts']['rows'], panel['counts']['differ']), (4, 1))
        self.assertEqual(panel['sentence']['fields'], {'n': 4, 'd': 1})

    def test_the_two_values_are_both_shown_as_they_are(self):
        panel = prerestore.panel(read(build=manifest(board_id=0x0E)))
        board = row(panel, 'board')
        self.assertEqual((board['file'], board['phone']), ('0x0E', '0x0C'))
        self.assertEqual(row(panel, 'board_name')['file'], BOARD)

    def test_an_id_is_compared_as_a_number_not_as_text(self):
        panel = prerestore.panel(read(fields={**FIELDS, 'BDID': '0x0e'},
                                     build=manifest(board_id=0x0E)))
        self.assertIs(row(panel, 'board')['differs'], False)
        # The file carries the id as an integer and the phone prints it as hex text: the two
        # spellings of one number are one value, which is why the comparison is numeric.
        panel = prerestore.panel(read(fields={**FIELDS, 'CPID': '0X8110'}))
        self.assertIs(row(panel, 'chip')['differs'], False)

    def test_the_board_class_is_compared_without_case(self):
        panel = prerestore.panel(read(build=manifest(board='D53GAP')))
        self.assertIs(row(panel, 'board_name')['differs'], False)

    def test_a_field_the_identity_does_not_carry_is_absent_and_never_a_match(self):
        panel = prerestore.panel(read(build=manifest(chip_field=False)))
        chip = row(panel, 'chip')
        self.assertTrue(chip['file_absent'])
        self.assertEqual(chip['file'], '')
        self.assertIsNone(chip['differs'])
        self.assertIs(row(panel, 'board')['differs'], False)

    def test_the_ecid_row_says_the_file_does_not_carry_one(self):
        panel = prerestore.panel(read())
        ecid = row(panel, 'ecid')
        self.assertTrue(ecid['file_absent'])
        self.assertEqual(ecid['phone'], ECID)
        self.assertEqual(ecid['note'],
                         'В BuildManifest нет ECID: манифест описывает сборку, а не телефон.')

    def test_the_build_row_says_what_the_query_printed(self):
        panel = prerestore.panel(read())
        build = row(panel, 'build')
        self.assertEqual(build['file'], '18.2 · 22C152')
        self.assertTrue(build['phone_absent'])
        self.assertEqual(build['note'], 'irecovery -q не напечатал номер сборки этого телефона.')

    def test_nothing_in_the_panel_is_a_verdict(self):
        text = json.dumps(prerestore.panel(read(build=manifest(board_id=0x0E))))
        for word in ('"verdict"', '"safe"', '"brick"', '"risk"'):
            self.assertNotIn(word, text)


class TheStates(unittest.TestCase):
    def test_no_file_chosen(self):
        panel = prerestore.panel(prerestore.read('', FIELDS))
        self.assertEqual((panel['state'], panel['reason']), ('no_manifest', 'no_ipsw'))
        self.assertEqual(panel['sentence']['key'], 'Файл IPSW не выбран: сравнивать нечего.')

    def test_a_file_with_no_manifest_says_what_the_reader_said(self):
        folder = tempfile.mkdtemp()
        path = Path(folder) / 'broken.ipsw'
        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr('README.txt', 'not an ipsw')
        panel = prerestore.panel(prerestore.read(str(path), FIELDS))
        self.assertEqual((panel['state'], panel['reason']), ('no_manifest', 'unreadable'))
        self.assertIn('BuildManifest.plist', panel['said'])

    def test_a_phone_in_normal_mode_still_shows_the_file_side(self):
        panel = prerestore.panel(prerestore.read(ipsw(), {}, mode='booted'))
        self.assertEqual(panel['state'], 'no_phone')
        self.assertEqual(panel['reason'], 'normal_mode')
        self.assertEqual(panel['manifest']['build'], '22C152')
        self.assertEqual(panel['manifest']['products'], [PRODUCT])
        # The identities the file carries are the file's side when there is no phone to choose
        # with, so the panel still answers "what is this file for".
        self.assertEqual([item['device_class'] for item in panel['identities']], [BOARD])
        self.assertEqual(panel['identities'][0]['board'], '0x0C')
        self.assertEqual(panel['rows'], [])
        self.assertEqual(panel['signing']['state'], 'not_run')
        self.assertEqual(panel['signing']['why'], 'no_phone')

    def test_a_phone_that_named_no_board_is_its_own_reason(self):
        fields = {key: value for key, value in FIELDS.items() if key != 'MODEL'}
        panel = prerestore.panel(prerestore.read(ipsw(), fields))
        self.assertEqual((panel['state'], panel['reason']), ('no_phone', 'no_board'))
        self.assertEqual(panel['reason_sentence']['key'],
                         'Телефон не назвал имя платы: сравнивать его не с чем.')

    def test_a_file_with_no_update_identity_for_this_board(self):
        panel = prerestore.panel(read(build=manifest(board='d53pap')))
        self.assertEqual((panel['state'], panel['identity_state']), ('ok', 'absent'))
        for key in ('chip', 'board', 'board_name'):
            self.assertTrue(row(panel, key)['file_absent'], key)
            self.assertIsNone(row(panel, key)['differs'], key)
        self.assertEqual(panel['signing']['why'], 'no_identity')
        self.assertEqual([item['device_class'] for item in panel['identities']], ['d53pap'])

    def test_the_phone_is_never_written_to_and_never_asked_over_usb(self):
        with patch.object(c, 'command', side_effect=AssertionError('no command may run')), \
                patch.object(c, 'open_url', side_effect=AssertionError('no URL may be opened')):
            panel = prerestore.panel(read())
        self.assertEqual(panel['state'], 'ok')


class TheSigningAnswer(unittest.TestCase):
    def test_apple_saying_yes_is_shown_with_its_status_and_ticket_size(self):
        seen = {}
        panel = prerestore.panel(read(answer=Answer(True, 0, 'SUCCESS', 96), seen=seen))
        signing = panel['signing']
        self.assertEqual(signing['state'], 'signed')
        self.assertEqual(signing['status'], 0)
        self.assertEqual(signing['ticket_bytes'], 96)
        self.assertEqual(signing['sentence']['fields'], {'status': 0, 'bytes': 96})

    def test_apple_saying_no_is_an_answer_and_its_own_words_are_kept(self):
        panel = prerestore.panel(read(answer=Answer(False, 94, "This device isn't eligible.")))
        signing = panel['signing']
        self.assertEqual(signing['state'], 'unsigned')
        self.assertEqual(signing['status'], 94)
        self.assertEqual(signing['message'], "This device isn't eligible.")
        self.assertEqual(signing['sentence']['key'],
                         'Apple не подписывает эту сборку для этого телефона: статус {status}.')

    def test_the_nonce_the_phone_printed_is_the_nonce_asked_about(self):
        seen = {}
        prerestore.panel(read(seen=seen))
        self.assertEqual(seen['apnonce'], bytes.fromhex(NONCE))
        self.assertEqual(seen['sepnonce'], bytes.fromhex('11' * 20))
        self.assertEqual(seen['device'].ecid, int(ECID, 16))
        self.assertEqual(seen['device'].board, BOARD)
        self.assertEqual(seen['device'].cpfm, 0x03)

    def test_a_phone_that_named_no_nonce_gets_random_bytes_and_the_panel_says_so(self):
        seen = {}
        fields = {key: value for key, value in FIELDS.items() if key != 'NONC'}
        panel = prerestore.panel(read(fields=fields, seen=seen))
        self.assertEqual(len(seen['apnonce']), 32)
        self.assertEqual(panel['signing']['nonce']['source'], 'random')
        self.assertEqual(panel['signing']['nonce']['line']['key'],
                         'Нонс запроса — случайные 32 байта: телефон не назвал пригодного значения ({state}).')
        self.assertEqual(panel['signing']['nonce']['line']['fields'], {'state': 'missing'})

    def test_a_nonce_of_zeros_is_not_a_nonce(self):
        seen = {}
        panel = prerestore.panel(read(fields={**FIELDS, 'NONC': '00' * 32}, seen=seen))
        self.assertNotEqual(seen['apnonce'], b'\x00' * 32)
        self.assertEqual(panel['signing']['nonce']['line']['fields'], {'state': 'zero'})

    def test_a_request_that_never_left_says_the_check_did_not_run(self):
        message = ('Не удалось связаться с Apple TSS: timeout. Без подтверждения подписи запуск '
                   'заблокирован.')
        panel = prerestore.panel(read(answer=ValueError(message)))
        signing = panel['signing']
        self.assertEqual((signing['state'], signing['why']), ('not_run', 'error'))
        self.assertEqual(signing['sentence']['key'],
                         'Проверка подписи не выполнена: запрос к Apple не ушёл или Apple отказала до выдачи билета.')
        # The detail keeps the fragment the exception carried, on its own line, and the
        # sentence it came from does not travel with it: nothing raw sits inside a sentence.
        self.assertEqual(signing['detail'], 'timeout')
        self.assertEqual(signing['message'], '')

    def test_an_error_the_catalogue_does_not_know_is_shown_whole_on_the_detail_line(self):
        panel = prerestore.panel(read(answer=ValueError('ConnectionResetError 10054')))
        self.assertEqual(panel['signing']['detail'], 'ConnectionResetError 10054')
        self.assertEqual(panel['signing']['sentence']['key'],
                         'Проверка подписи не выполнена: запрос к Apple не ушёл или Apple отказала до выдачи билета.')

    def test_a_development_fused_phone_is_never_asked_about(self):
        called = []

        def never(manifest_, device, **kwargs):
            called.append(device)
            raise AssertionError('no request may be built for a chip whose production bit is clear')

        panel = prerestore.panel(read(fields={**FIELDS, 'CPFM': '0x01'}, asker=never))
        self.assertEqual(called, [])
        signing = panel['signing']
        self.assertEqual((signing['state'], signing['why']), ('not_run', 'fuse'))
        self.assertEqual(signing['sentence']['fields'], {'cpfm': '0x01'})
        self.assertIn('CPFM', signing['sentence']['key'])

    def test_a_phone_with_no_ecid_is_not_asked_about(self):
        seen = {}
        fields = {key: value for key, value in FIELDS.items() if key != 'ECID'}
        panel = prerestore.panel(read(fields=fields, seen=seen))
        self.assertEqual(panel['signing']['why'], 'no_ecid')
        self.assertEqual(seen, {})


class ThePanelModel(unittest.TestCase):
    def test_a_reading_with_no_difference_gets_its_own_sentence_not_a_zero(self):
        panel = prerestore.panel(read())
        self.assertEqual(panel['sentence']['key'],
                         'Файл и телефон прочитаны: строк для сравнения {n}, различий нет.')
        self.assertEqual(panel['sentence']['fields'], {'n': 4})

    def test_the_panel_carries_the_sentence_the_reason_and_the_counts(self):
        panel = prerestore.panel(read(build=manifest(board_id=0x0E)))
        self.assertEqual(panel['sentence']['fields'], {'n': 4, 'd': 1})
        self.assertEqual(panel['reason_sentence'], {})
        self.assertEqual(panel['counts'], {'rows': 4, 'differ': 1})
        self.assertEqual(panel['ipsw'], panel['ipsw'])
        self.assertTrue(panel['ipsw'].endswith('.ipsw'))

    def test_a_missing_reading_is_an_empty_panel_not_a_crash(self):
        panel = prerestore.panel({})
        self.assertEqual(panel['state'], '')
        self.assertEqual(panel['rows'], [])
        self.assertEqual(panel['sentence']['key'], 'Файл IPSW не выбран: сравнивать нечего.')


if __name__ == '__main__':
    unittest.main()
