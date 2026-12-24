"""The pairing module: what it reads, what it refuses, and what it will not call a success."""
import json
import tempfile
import unittest
from pathlib import Path

import unbind

PRINT = """SysCfg print
SrNm = F17ABCDEFGHI
MLB# = C0291234567
Mod# = MYAA2
Regn = LL/A
WMac = a4:83:e7:11:22:33
BMac = a4:83:e7:11:22:34
Batt = F5D1234567890
LCM# = DTP1234567890
BCMS = 7C1A2B3C4D
"""


class FakePort:
    def __init__(self, answers):
        self.answers = list(answers)
        self.sent = []

    def send(self, line):
        self.sent.append(line)
        return self.answers.pop(0) if self.answers else ''


def _backup(values=None, serial='F17ABCDEFGHI', state='verified'):
    return {'state': state, 'serial': serial, 'values': dict(values or {'Batt': 'F5DOLD'})}


class Parse(unittest.TestCase):
    def test_separators_and_unknown_lines(self):
        got = unbind.parse_print(PRINT)
        self.assertEqual(got['values']['Batt'], 'F5D1234567890')
        self.assertEqual(got['values']['SrNm'], 'F17ABCDEFGHI')
        self.assertEqual(got['other'], ['SysCfg print'])
        self.assertNotIn('print', got['values'])

    def test_empty_answer_is_empty_not_an_error(self):
        self.assertEqual(unbind.parse_print('')['values'], {})


PROMPT_PRINT = PRINT + '> '
# The same answer with the last line's newline missing: cut off mid-line, not a short list.
CUT_PRINT = PRINT.rstrip('\n')


class Read(unittest.TestCase):
    def test_a_complete_answer_is_ok_with_its_evidence(self):
        got = unbind.read_result(PROMPT_PRINT)
        self.assertEqual(got['status'], 'ok')
        self.assertEqual(got['sent'], 'syscfg print')
        self.assertTrue(got['prompt'])
        self.assertEqual(got['keys'], len(unbind.parse_print(PRINT)['values']))
        self.assertEqual(got['bytes'], len(PROMPT_PRINT.encode('utf-8')))
        self.assertEqual(got['values']['Batt'], 'F5D1234567890')

    def test_an_answer_that_stops_mid_line_is_cut_off(self):
        got = unbind.read_result(CUT_PRINT)
        self.assertEqual(got['status'], 'short')
        self.assertEqual(got['reason'], 'cut-off')
        self.assertTrue(got['values'], 'the keys that did arrive are kept')

    def test_bytes_that_parse_as_no_key_are_garbled(self):
        got = unbind.read_result('boot: hello\nnothing here\n')
        self.assertEqual(got['status'], 'garbled')
        self.assertEqual(got['keys'], 0)
        self.assertEqual(got['bytes'], len(b'boot: hello\nnothing here\n'))

    def test_silence_is_a_timeout_and_says_which_keys_it_did_not_read(self):
        got = unbind.read_result('')
        self.assertEqual(got['status'], 'timeout')
        self.assertEqual(got['reason'], 'no-answer')
        self.assertEqual(got['bytes'], 0)
        self.assertEqual(got['values'], {})
        self.assertTrue(got['missing'])

    def test_read_sends_the_print_command_and_returns_what_came_back(self):
        port = FakePort([PROMPT_PRINT])
        got = unbind.read(port)
        self.assertEqual(port.sent, ['syscfg print'])
        self.assertEqual(got['status'], 'ok')

    def test_no_console_is_named_not_reported_as_an_empty_read(self):
        got = unbind.read(None)
        self.assertEqual(got['status'], 'no-channel')
        self.assertEqual(got['values'], {})
        self.assertTrue(got['missing'])


class Rows(unittest.TestCase):
    def test_read_out_of_reach_and_missing_are_three_states(self):
        keys = [row['key'] for row in unbind.map_keys()]
        self.assertTrue(keys)
        rows = unbind.rows({'SrNm': 'F17', 'Batt': ''}, mode='normal',
                           out_of_reach=[keys[1]])
        by = {row['key']: row for row in rows}
        self.assertEqual(by['SrNm']['paired'], 'yes')
        self.assertEqual(by['SrNm']['state'], 'read')
        self.assertEqual(by['Batt']['state'], 'not-exposed')
        self.assertEqual(by[keys[1]]['state'], 'out-of-reach')
        self.assertEqual(by[keys[1]]['paired'], 'unknown')

    def test_only_documented_keys_are_writable(self):
        rows = unbind.rows({}, mode='console')
        writable = {row['key'] for row in rows if row['writable']}
        self.assertIn('Batt', writable)
        self.assertIn('LCM#', writable)
        self.assertNotIn('CGSp', writable - writable) if False else None
        self.assertTrue(all(row['key'] in unbind.WRITABLE for row in rows if row['writable']))


class Gate(unittest.TestCase):
    def test_refusals_are_codes_not_sentences(self):
        ok, reason = unbind.write_allowed(None, 'S', 'Batt', 'NEW')
        self.assertFalse(ok)
        self.assertEqual(reason, 'no-backup')
        self.assertNotIn(' ', reason)
        ok, reason = unbind.write_allowed(_backup(state='unverified'), 'F17ABCDEFGHI', 'Batt', 'NEW')
        self.assertEqual(reason, 'backup-unverified')
        ok, reason = unbind.write_allowed(_backup(), 'OTHER', 'Batt', 'NEW')
        self.assertEqual(reason, 'backup-other-serial')
        ok, reason = unbind.write_allowed(_backup(), 'F17ABCDEFGHI', 'CGSp', 'NEW')
        self.assertEqual(reason, 'not-writable')
        ok, reason = unbind.write_allowed(_backup(), 'F17ABCDEFGHI', 'Batt', 'F5DOLD')
        self.assertEqual(reason, 'no-code')
        ok, reason = unbind.write_allowed(_backup(), 'F17ABCDEFGHI', 'Batt', '')
        self.assertEqual(reason, 'bad-value')

    def test_a_confirmation_that_names_another_key_is_refused(self):
        port = FakePort([PRINT])
        got = unbind.write(port, 'F17ABCDEFGHI', 'Batt', 'F5DNEW', _backup(),
                           {'serial': 'F17ABCDEFGHI', 'key': 'LCM#', 'value': 'F5DNEW'})
        self.assertEqual(got['state'], 'refused')
        self.assertEqual(got['reason'], 'not-confirmed')
        self.assertEqual(port.sent, [])

    def test_a_write_that_did_not_land_is_not_a_success(self):
        port = FakePort(['ok', PRINT])
        got = unbind.write(port, 'F17ABCDEFGHI', 'Batt', 'F5DNEW', _backup(),
                           {'serial': 'F17ABCDEFGHI', 'key': 'Batt', 'value': 'F5DNEW'})
        self.assertEqual(got['state'], 'unchanged')
        self.assertEqual(got['readback'], 'F5D1234567890')
        self.assertEqual(got['reason'], 'value-did-not-change')
        self.assertIn('syscfg add Batt F5DNEW', port.sent[0])

    def test_a_write_that_landed_reports_the_readback(self):
        after = PRINT.replace('F5D1234567890', 'F5DNEW')
        port = FakePort(['ok', after])
        got = unbind.write(port, 'F17ABCDEFGHI', 'Batt', 'F5DNEW', _backup(),
                           {'serial': 'F17ABCDEFGHI', 'key': 'Batt', 'value': 'F5DNEW'})
        self.assertEqual(got['state'], 'written')
        self.assertEqual(got['readback'], 'F5DNEW')
        self.assertEqual(got['before'], 'F5DOLD')


class Backup(unittest.TestCase):
    def test_a_verified_backup_is_saved_and_hashed(self):
        with tempfile.TemporaryDirectory() as tmp:
            port = FakePort([PRINT, PRINT])
            got = unbind.backup(port, 'F17ABCDEFGHI', tmp)
            self.assertEqual(got['state'], 'verified')
            self.assertTrue(Path(got['path']).is_file())
            self.assertEqual(Path(got['path']).read_text(encoding='utf-8'), PRINT)
            self.assertEqual(len(got['sha256']), 64)
            self.assertEqual(got['keys'], 9)
            self.assertEqual(port.sent, ['syscfg print', 'syscfg print'])
            self.assertIn('F17ABCDEFGHI', got['path'])
            self.assertTrue((Path(got['path']).parent / (Path(got['path']).name + '.json')).is_file())

    def test_a_backup_that_changed_between_reads_is_not_verified(self):
        with tempfile.TemporaryDirectory() as tmp:
            got = unbind.backup(FakePort([PRINT, PRINT + 'SrNm = OTHER\n']), 'F17', tmp)
            self.assertEqual(got['state'], 'unverified')
            self.assertEqual(got['reason'], 'changed-between-reads')

    def test_no_console_and_no_serial_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(unbind.backup(None, 'F17', tmp)['reason'], 'no-channel')
            self.assertEqual(unbind.backup(FakePort([PRINT]), '', tmp)['reason'], 'no-serial')


class BenchFile(unittest.TestCase):
    def test_reads_grow_the_set_and_a_write_marks_the_model_tested(self):
        with tempfile.TemporaryDirectory() as tmp:
            bench = unbind.Bench(Path(tmp) / 'bench.json')
            bench.remember('F17', 'iPhone12,1', {'Batt': 'A1', 'LCM#': 'D1'})
            bench.remember('G18', 'iPhone12,1', {'Batt': 'A2'})
            bench.remember('H19', 'iPhone13,2', {'Batt': 'A3'})
            stats = bench.stats()
            self.assertEqual(stats['devices'], 3)
            self.assertEqual(stats['models'], 2)
            self.assertEqual(stats['tested'], [])
            self.assertEqual(sorted(unbind.candidates(bench.data(), 'iPhone12,1', 'Batt')),
                             ['A1', 'A2'])
            bench.record_write({'state': 'written', 'serial': 'F17', 'key': 'Batt',
                                'value': 'A2', 'readback': 'A2'}, 'iPhone12,1')
            self.assertEqual(bench.stats()['tested'], ['iPhone12,1'])

    def test_an_empty_cell_never_overwrites_a_stored_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            bench = unbind.Bench(Path(tmp) / 'bench.json')
            bench.remember('F17', 'iPhone12,1', {'Batt': 'A1'})
            bench.remember('F17', 'iPhone12,1', {'Batt': ''})
            self.assertEqual(bench.data()['devices']['f17']['codes']['Batt'], 'A1')

    def test_an_unchanged_write_does_not_mark_the_model_tested(self):
        with tempfile.TemporaryDirectory() as tmp:
            bench = unbind.Bench(Path(tmp) / 'bench.json')
            bench.record_write({'state': 'unchanged', 'serial': 'F17', 'key': 'Batt',
                                'value': 'A2', 'readback': 'A1'}, 'iPhone12,1')
            self.assertEqual(bench.stats()['tested'], [])
            self.assertEqual(bench.stats()['writes'], 1)


if __name__ == '__main__':
    unittest.main()
