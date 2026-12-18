"""The fault analyzer card: a value only where the report yields it, and a reason where it cannot."""
import unittest

import panicrecord as p


READER = {
    'state': 'ok', 'name': 'panic-full-2026-12-17-061422.ips', 'path': 'C:/panic/panic-full.ips',
    'product': 'iPhone12,1', 'os_version': '17.5.1', 'build': '21F90', 'date': '2026-12-17 06:14',
    'reason': 'watchdog timeout: no checkins from watchdogd in 96 seconds',
    'verdict': {'kind': 'watchdog_timeout', 'evidence': 'watchdog timeout: no checkins from watchdogd in 96 seconds'},
    'codes': [{'code': '0x1234', 'answer': 'not covered for this model'}],
    'blob': 'missing sensor(s): mic1, prs0\nsensor array: 0x400000\n',
}


class TestTheRecord(unittest.TestCase):
    def field(self, record, key):
        return [f for f in record['fields'] if f['key'] == key][0]

    def test_an_open_report_fills_every_row_the_report_answers(self):
        record = p.record(READER)
        self.assertEqual(self.field(record, 'report')['value'], 'panic-full-2026-12-17-061422.ips')
        self.assertEqual(self.field(record, 'report')['source'], 'file')
        self.assertIn('iPhone12,1', self.field(record, 'fields')['value'])
        self.assertIn('watchdog', self.field(record, 'reason')['value'])
        self.assertEqual(self.field(record, 'signature')['value'], 'watchdog_timeout')
        self.assertEqual(self.field(record, 'codes')['extra']['codes'][0]['code'], '0x1234')
        sensors = self.field(record, 'sensors')['extra']
        self.assertEqual(sensors['named'], ['mic1', 'prs0'])
        self.assertEqual(sensors['array'], ['0x400000'])

    def test_the_three_rows_no_computer_can_answer_say_why_and_what_to_do(self):
        record = p.record(READER)
        for key, reason, instead in (
                ('state_at_panic', 'happened-in-the-past', 'reproduce-on-device'),
                ('symbols', 'needs-the-matching-kernelcache', 'keep-the-kernelcache'),
                ('hardware_or_software', 'no-verdict-this-reading-does-not-make', 'no-verdict-note')):
            field = self.field(record, key)
            self.assertEqual(field['state'], 'not-obtainable', key)
            self.assertEqual(field['reason'], reason, key)
            self.assertEqual(field['extra']['instead'], instead, key)
            self.assertEqual(field['value'], '', key)

    def test_a_report_with_no_signature_claims_no_cause(self):
        reader = dict(READER, verdict={'kind': None, 'evidence': None})
        field = self.field(p.record(reader), 'signature')
        self.assertEqual(field['state'], 'not-reported')
        self.assertEqual(field['reason'], 'no-known-signature')
        self.assertEqual(field['value'], '')

    def test_a_report_with_no_reference_code_says_so_instead_of_showing_an_address(self):
        field = self.field(p.record(dict(READER, codes=[])), 'codes')
        self.assertEqual(field['state'], 'not-reported')
        self.assertEqual(field['reason'], 'no-known-code')

    def test_a_report_with_no_sensor_lines_says_the_log_has_none(self):
        field = self.field(p.record(dict(READER, blob='panic(cpu 0 caller 0x1): something\n')), 'sensors')
        self.assertEqual(field['state'], 'not-reported')
        self.assertEqual(field['reason'], 'no-sensor-lines')

    def test_nothing_open_says_nothing_open_rather_than_showing_an_empty_card(self):
        record = p.record(None, pulled=3)
        self.assertEqual(self.field(record, 'report')['reason'], 'no-report-open')
        self.assertEqual(self.field(record, 'report')['extra']['pulled'], 3)
        for key in ('fields', 'reason', 'signature', 'codes', 'sensors'):
            self.assertEqual(self.field(record, key)['reason'], 'no-report-open', key)

    def test_a_failed_read_is_named_with_its_message(self):
        record = p.record({'state': 'failed', 'message': 'file is not a panic report'})
        field = self.field(record, 'report')
        self.assertEqual(field['reason'], 'read-failed')
        self.assertEqual(field['extra']['message'], 'file is not a panic report')


if __name__ == '__main__':
    unittest.main()
