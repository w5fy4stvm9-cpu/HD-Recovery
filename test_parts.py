"""The parts page may only say what the phone said and what we saw before."""

import json
import plistlib
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import parts

def answer(**pairs):
    """What idevicediagnostics prints: an XML plist with the values under MobileGestalt."""
    return plistlib.dumps({'MobileGestalt': dict(pairs)}).decode('utf-8')


SERIALS = answer(BatterySerialNumber='F5D1234567890', PanelSerialNumber='GH7ABCDEF',
                 RawPanelSerialNumber='GH7ABCDEF',
                 FrontFacingCameraModuleSerialNumber='DX4CAM01',
                 RearFacingCameraModuleSerialNumber='DX4CAM02', MLBSerialNumber='C02999999')


class Reading(unittest.TestCase):
    def test_the_plist_the_tool_prints_becomes_values(self):
        values = parts.parse(SERIALS)
        self.assertEqual(values['BatterySerialNumber'], 'F5D1234567890')
        self.assertEqual(len(values), 6)

    def test_a_deprecated_plist_is_read_as_refused_not_as_a_value(self):
        """The relay answers {"MobileGestalt": {"Status": "MobileGestaltDeprecated"}}."""
        text = plistlib.dumps({'MobileGestalt': {'Status': 'MobileGestaltDeprecated'}}).decode('utf-8')
        result = parts.classify(text, 0)
        self.assertEqual(result['state'], 'refused')
        self.assertEqual(result['values'], {})

    def test_a_key_that_answers_with_a_number_is_not_a_serial(self):
        text = answer(BatterySerialNumber=12345, MLBSerialNumber='C02999999')
        self.assertEqual(parts.parse(text), {'MLBSerialNumber': 'C02999999'})

    def test_output_that_is_not_a_plist_is_no_answer(self):
        self.assertEqual(parts.parse('ERROR: Could not start diagnostics service'), {})

    def test_a_reported_read_is_reported(self):
        result = parts.classify(SERIALS, 0)
        self.assertEqual(result['state'], 'reported')
        self.assertEqual(result['values']['MLBSerialNumber'], 'C02999999')

    def test_a_phone_that_switched_mobilegestalt_off_is_refused_not_empty(self):
        result = parts.classify('MobileGestaltDeprecated', 0)
        self.assertEqual(result['state'], 'refused')
        self.assertEqual(result['reason'], 'MobileGestaltDeprecated')
        self.assertEqual(result['values'], {})

    def test_a_failed_read_keeps_the_reason(self):
        result = parts.classify('ERROR: Could not start diagnostics service', 1)
        self.assertEqual(result['state'], 'failed')
        self.assertIn('diagnostics service', result['reason'])

    def test_no_values_at_all_is_its_own_state(self):
        self.assertEqual(parts.classify('', 0)['state'], 'empty')

    def test_every_part_gets_a_row_even_when_the_phone_was_silent(self):
        rows = parts.rows(parts.parse(SERIALS))
        self.assertEqual(len(rows), len(parts.PARTS))
        by_part = {row['part']: row for row in rows}
        self.assertTrue(by_part['battery']['reported'])
        self.assertFalse(by_part['jasper']['reported'])
        self.assertIsNone(by_part['jasper']['serial'])


class Keys(unittest.TestCase):
    def test_the_telephoto_and_ultra_wide_keys_use_the_published_spelling(self):
        """The phone answers the published name only; a reversed name reads as silence."""
        self.assertIn(('rear_superwide', 'RearFacingSuperWideCameraModuleSerialNumber'), parts.PARTS)
        self.assertIn(('rear_telephoto', 'RearFacingTelephotoCameraModuleSerialNumber'), parts.PARTS)
        # The plain rear camera keeps its own published name, which does start that way.
        self.assertIn(('rear_camera', 'RearFacingCameraModuleSerialNumber'), parts.PARTS)


class Comparing(unittest.TestCase):
    def test_a_first_visit_marks_every_reported_part_first(self):
        result = parts.compare(parts.parse(SERIALS), {})
        self.assertEqual(result['battery']['state'], 'first')
        self.assertEqual(result['jasper']['state'], 'not_reported')

    def test_an_unchanged_part_says_same(self):
        values = parts.parse(SERIALS)
        previous = {'seen': '2026-12-01T10:00:00+02:00',
                    'serials': {part: values.get(key) for part, key in parts.PARTS}}
        result = parts.compare(values, previous)
        self.assertEqual(result['battery']['state'], 'same')

    def test_a_changed_part_names_the_date_it_was_first_seen(self):
        values = parts.parse(SERIALS)
        previous = {'seen': '2026-12-01T10:00:00+02:00',
                    'serials': {part: values.get(key) for part, key in parts.PARTS}}
        values['BatterySerialNumber'] = 'F5D9999999999'
        result = parts.compare(values, previous)
        self.assertEqual(result['battery']['state'], 'changed')
        self.assertEqual(result['battery']['seen'], '2026-12-01T10:00:00+02:00')
        self.assertEqual(result['battery']['before'], 'F5D1234567890')
        self.assertEqual(result['screen']['state'], 'same')

    def test_a_changed_part_carries_the_serial_it_changed_from(self):
        """The row prints the old serial, so a change is visible without a second visit."""
        values = parts.parse(SERIALS)
        previous = {'seen': '2026-12-01T10:00:00+02:00',
                    'last': '2026-12-10T18:30:00+02:00',
                    'serials': {part: values.get(key) for part, key in parts.PARTS}}
        values['BatterySerialNumber'] = 'F5D9999999999'
        result = parts.compare(values, previous)
        self.assertEqual(result['battery']['state'], 'changed')
        self.assertEqual(result['battery']['before'], 'F5D1234567890')
        # The serials compared are the last visit's, so the date printed beside the old
        # serial has to be that visit's, not the first time this phone was on the bench.
        self.assertEqual(result['battery']['when'], '2026-12-10T18:30:00+02:00')

    def test_a_record_without_a_last_visit_falls_back_to_the_first_date(self):
        previous = {'seen': '2026-12-01T10:00:00+02:00', 'serials': {'battery': 'F5D1'}}
        result = parts.compare({'BatterySerialNumber': 'F5D2'}, previous)
        self.assertEqual(result['battery']['when'], '2026-12-01T10:00:00+02:00')

    def test_a_part_the_phone_stopped_reporting_keeps_what_we_saw(self):
        previous = {'seen': '2026-12-01T10:00:00+02:00', 'serials': {'battery': 'F5D1'}}
        result = parts.compare({}, previous)
        self.assertEqual(result['battery']['state'], 'not_reported')
        self.assertEqual(result['battery']['before'], 'F5D1')


class Archive(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / 'parts-history.json'

    def test_the_first_visit_sets_the_date_and_later_visits_keep_it(self):
        history = parts.History(self.path)
        first = history.record('abc123', parts.parse(SERIALS),
                               now=datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc))
        self.assertTrue(first['first_visit'])
        self.assertEqual(datetime.fromisoformat(first['entry']['seen']),
                         datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc))
        later_values = parts.parse(SERIALS)
        later_values['BatterySerialNumber'] = 'F5D0000000000'
        second = history.record('abc123', later_values,
                                now=datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc))
        self.assertFalse(second['first_visit'])
        self.assertEqual(datetime.fromisoformat(second['entry']['seen']),
                         datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc))
        self.assertEqual(second['compare']['battery']['state'], 'changed')
        self.assertEqual(second['entry']['serials']['battery'], 'F5D0000000000')

    def test_two_phones_do_not_share_a_record(self):
        history = parts.History(self.path)
        history.record('aaa', parts.parse(SERIALS))
        self.assertEqual(history.get('bbb'), {})
        self.assertTrue(history.get('aaa'))

    def test_the_file_is_json_and_readable(self):
        history = parts.History(self.path)
        history.record('abc123', parts.parse(SERIALS))
        data = json.loads(self.path.read_text(encoding='utf-8'))
        self.assertIn('abc123', data)
        self.assertIn('serials', data['abc123'])

    def test_a_corrupt_file_does_not_raise(self):
        self.path.write_text('not json', encoding='utf-8')
        self.assertEqual(parts.History(self.path).get('abc'), {})
        self.assertTrue(parts.History(self.path).record('abc', parts.parse(SERIALS)))


class TestTheFactoryColumn(unittest.TestCase):
    def test_the_factory_values_are_named_with_the_reason_they_are_missing(self):
        rows = parts.factory_rows()
        self.assertTrue(rows)
        for row in rows:
            self.assertIsNone(row['value'])
            self.assertTrue(row['why'])
            self.assertTrue(row['label'])

    def test_the_read_side_includes_the_identifiers_the_other_tools_show(self):
        keys = dict((part, key) for part, key in parts.PARTS)
        for part in ('wifi', 'bluetooth', 'serial', 'battery', 'screen'):
            self.assertIn(part, keys)

    def test_a_missing_identifier_is_not_filled_from_another_key(self):
        # The relay answered with the serial but not the Wi-Fi address: the Wi-Fi row stays empty.
        import plistlib
        answer = plistlib.dumps({'MobileGestalt': {'SerialNumber': 'DNPDD2620F00'}}).decode()
        values = parts.parse(answer)
        self.assertEqual(values.get('SerialNumber'), 'DNPDD2620F00')
        self.assertNotIn('WiFiAddress', values)


class TestTheAddressCasing(unittest.TestCase):
    def test_the_addresses_come_back_in_the_casing_the_phone_shows(self):
        # ideviceinfo and the relay answer in lower case; the About screen shows upper case,
        # and one field must not appear in two casings on two pages.
        answer = plistlib.dumps({'MobileGestalt': {'WiFiAddress': 'fc:66:cf:18:66:b7',
                                                   'BluetoothAddress': 'c4:61:8b:34:00:00'}}).decode()
        values = parts.parse(answer)
        self.assertEqual(values['WiFiAddress'], 'FC:66:CF:18:66:B7')
        self.assertEqual(values['BluetoothAddress'], 'C4:61:8B:34:00:00')
