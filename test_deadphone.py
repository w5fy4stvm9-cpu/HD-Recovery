"""The dead-phone panel: the mode comes from the device, and the panel says what it cannot know."""
import threading
import unittest
from unittest.mock import patch

import app
import core as c
import deadphone

DFU_A10 = """CPID: 0x8010
CPRV: 0x11
BDID: 0x0c
ECID: 0x000a2dce3c50802e
CPFM: 0x03
SCEP: 0x01
IBFL: 0x32
SRTG: [iBoot-6338.0.51.2]
SRNM: F17XXXXXQ1G7
IMEI: N/A
MODE: DFU
PRODUCT: iPhone9,3
MODEL: d101ap
NAME: iPhone 7
"""
DFU_A11_PWND = """CPID: 0x8015
BDID: 0x0e
ECID: 0x001a2b3c4d5e6f70
PWND:[checkm8]
MODE: DFU
PRODUCT: iPhone10,6
MODEL: d221ap
NAME: iPhone X
"""
DFU_A13 = """CPID: 0x8030
ECID: 0x0000810123456789
MODE: DFU
PRODUCT: iPhone12,1
MODEL: n104ap
NAME: iPhone 11
"""
DFU_UNNAMED = """CPID: 0x8012
ECID: 0x0000000000000001
MODE: DFU
PRODUCT: iPhone9,1
"""


def fake(fields_text, state='ok', message=''):
    fields = {}
    if state == 'ok':
        for line in fields_text.splitlines():
            key, _, value = line.partition(':')
            fields[key.strip()] = value.strip()
    return {'state': state, 'message': message, 'fields': fields}


def read_with(text, **kwargs):
    with patch('extensions.recovery_details', return_value=fake(text, **kwargs)):
        return deadphone.read('/engine')


class TestWhatItReads(unittest.TestCase):
    def test_a10_dfu(self):
        d = read_with(DFU_A10)
        self.assertEqual(d['state'], 'read')
        self.assertEqual(d['mode'], 'dfu')
        rows = {r['label']: r['value'] for r in d['rows']}
        self.assertEqual(rows[deadphone.LABELS['mode']], 'DFU')
        self.assertEqual(rows[deadphone.LABELS['chip']], 'A10 Fusion')
        self.assertEqual(rows[deadphone.LABELS['cpid']], '0x8010')
        self.assertEqual(rows[deadphone.LABELS['ecid']], '0x000a2dce3c50802e')
        self.assertEqual(rows[deadphone.LABELS['model']], 'iPhone9,3 · d101ap')
        self.assertEqual(rows[deadphone.LABELS['pwnd']], '—')

    def test_a11_in_pwned_dfu_says_so(self):
        # The tool prints the tag without brackets; the serial-string form keeps them, and both
        # land as the same word on the panel.
        for text in (DFU_A11_PWND, DFU_A11_PWND.replace('PWND:[checkm8]', 'PWND: checkm8')):
            d = read_with(text)
            rows = {r['label']: r['value'] for r in d['rows']}
            self.assertEqual(rows[deadphone.LABELS['chip']], 'A11')
            self.assertEqual(rows[deadphone.LABELS['pwnd']], 'checkm8')
            self.assertEqual(d['routes'][0]['state'], 'yes')

    def test_the_mode_is_the_word_the_device_printed(self):
        # A WTF-mode phone is not DFU, and the panel repeats the device's own word.
        d = read_with(DFU_A10.replace('MODE: DFU', 'MODE: WTF'))
        self.assertEqual(d['mode'], 'wtf')
        self.assertEqual({r['label']: r['value'] for r in d['rows']}[deadphone.LABELS['mode']], 'WTF')


class TestWhatItSaysItCannotDo(unittest.TestCase):
    def test_a12_and_newer_have_no_route(self):
        d = read_with(DFU_A13)
        self.assertEqual(d['routes'][0]['state'], 'no')

    def test_an_unnamed_cpid_gets_no_verdict(self):
        d = read_with(DFU_UNNAMED)
        self.assertEqual(d['routes'][0]['state'], 'unknown')
        rows = {r['label']: r['value'] for r in d['rows']}
        self.assertEqual(rows[deadphone.LABELS['chip']], '0x8012')  # the number alone

    def test_the_passcode_limit_is_always_stated(self):
        for text in (DFU_A10, DFU_A11_PWND, DFU_A13, DFU_UNNAMED):
            limits = read_with(text)['limits']
            self.assertIn(deadphone.LABELS['passcode'], [r['label'] for r in limits])
            self.assertIn(deadphone.SENTENCES['passcode'], [r['value'] for r in limits])

    def test_the_fuse_route_is_marked_as_not_built(self):
        limits = read_with(DFU_A10)['limits']
        self.assertIn(deadphone.SENTENCES['fuses'], [r['value'] for r in limits])

    def test_no_pass_or_fail_wording_on_the_panel(self):
        shown = list(deadphone.SENTENCES.values()) + list(deadphone.LABELS.values())
        for sentence in shown:
            low = sentence.lower()
            for word in ('исправ', 'годен', 'брак', 'pass', 'fail'):
                self.assertNotIn(word, low, f'{word} in a sentence the panel prints: {sentence}')


class TestWhenTheReadFails(unittest.TestCase):
    def test_a_booted_phone_is_not_a_dead_one(self):
        with patch('extensions.recovery_details', return_value=fake('', state='failed', message='no answer')), \
             patch.object(c, 'attached_state', return_value=('booted', '')):
            d = deadphone.read('/engine')
        self.assertEqual(d['state'], 'booted')
        self.assertEqual(d['sentence'], deadphone.SENTENCES['booted'])

    def test_nothing_on_usb_is_its_own_state(self):
        with patch('extensions.recovery_details', return_value=fake('', state='failed', message='no answer')), \
             patch.object(c, 'attached_state', return_value=('absent', '')):
            d = deadphone.read('/engine')
        self.assertEqual(d['state'], 'absent')
        self.assertEqual(d['sentence'], deadphone.SENTENCES['absent'])

    def test_a_failed_read_quotes_what_went_wrong(self):
        with patch('extensions.recovery_details', return_value=fake('', state='failed', message='irecovery exit 1')), \
             patch.object(c, 'attached_state', return_value=('noengine', '')):
            d = deadphone.read('/engine')
        self.assertEqual(d['state'], 'failed')
        self.assertIn('irecovery exit 1', d['sentence'])


class TestTheAction(unittest.TestCase):
    def test_the_payload_reaches_the_page(self):
        s = app.Studio.__new__(app.Studio)
        s._lock = threading.RLock(); s._dead = None; s._paths = {'engine': '/engine'}
        with patch('deadphone.read', return_value={'state': 'read', 'rows': [], 'routes': [], 'limits': []}):
            self.assertEqual(s.dead_read()['state'], 'read')
        self.assertEqual(s.state.__self__._dead['state'], 'read')


if __name__ == '__main__':
    unittest.main()
