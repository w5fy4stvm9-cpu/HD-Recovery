"""Purple mode: what the folder holds, what each board can do, and the steps this program drives.

These tests never touch a phone and never open a USB port: `irecovery` is a fake runner that
records the argv it was given and answers with the text the real tool prints. What they pin is
the part that can be checked without hardware: the file matching, the honest per-board answer,
the refusals before a write, the order of the steps, and the reason a step gives when it fails.
"""
import plistlib
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import core
import purple


def img4(path, kind, body=b'payload'):
    """A file with the DER head an IMG4 carries: `IM4P`, the type, then the body."""
    head = b'0\x83\x01\x00\x00\x16\x04IM4P\x16\x04' + kind.encode() + b'\x16\x19'
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(head + body)


class Temp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name) / 'Purple'
        self.folder.mkdir()

    def tearDown(self):
        self.tmp.cleanup()


class TestImageType(Temp):
    def test_each_type_is_read_from_the_head(self):
        for kind in ('ibss', 'ibec', 'diag', 'none'):
            path = self.folder / ('iBSS.x.img4' if kind == 'ibss' else 'f.' + kind + '.img4')
            img4(path, kind)
            self.assertEqual(purple.im4p_type(path), kind, kind)

    def test_a_file_that_is_not_an_image_names_no_type(self):
        path = self.folder / 'notes.txt'
        path.write_text('hello', encoding='utf-8')
        self.assertEqual(purple.im4p_type(path), '')

    def test_a_missing_file_names_no_type(self):
        self.assertEqual(purple.im4p_type(self.folder / 'gone.img4'), '')


class TestScan(Temp):
    def test_files_are_grouped_by_the_board_in_the_name(self):
        img4(self.folder / 'iBSS.N71.img4', 'ibss')
        img4(self.folder / 'iBEC.N71.img4', 'ibec')
        img4(self.folder / 'diag.N71.img4', 'diag')
        found = purple.scan(self.folder)
        self.assertTrue(found['ok'])
        self.assertEqual(sorted(found['payloads']), ['N71'])
        self.assertEqual(sorted(found['payloads']['N71']), ['diag', 'ibss', 'stage2'])
        self.assertEqual(found['payloads']['N71']['ibss']['type'], 'ibss')

    def test_the_longest_token_wins_so_the_map_board_gets_its_own_image(self):
        img4(self.folder / 'iBSS.N71.img4', 'ibss')
        img4(self.folder / 'iBSS.N71m.img4', 'ibss')
        found = purple.scan(self.folder)
        files, token = purple.payload_for('n71map', found['payloads'])
        self.assertEqual(token, 'N71M')
        self.assertEqual(files['ibss']['name'], 'iBSS.N71m.img4')
        files, token = purple.payload_for('n71ap', found['payloads'])
        self.assertEqual(token, 'N71')

    def test_the_usbliter8_tree_is_read_by_its_folder_name(self):
        img4(self.folder / 'resources' / 'bootchain' / 't8020' / 'D321AP' / 'ibss.raw', 'ibss')
        img4(self.folder / 'resources' / 'bootchain' / 't8020' / 'D321AP' / 'diag.img4', 'diag')
        found = purple.scan(self.folder)
        self.assertIn('D321AP', found['payloads'])
        self.assertEqual(sorted(found['payloads']['D321AP']), ['diag', 'raw'])

    def test_macos_metadata_is_not_a_payload(self):
        img4(self.folder / 'iBSS.N71.img4', 'ibss')
        (self.folder / '._iBSS.N71.img4').write_bytes(b'\x00\x05\x16\x07')
        found = purple.scan(self.folder)
        self.assertEqual(found['payloads']['N71']['ibss']['name'], 'iBSS.N71.img4')

    def test_a_missing_folder_is_an_answer_not_a_crash(self):
        found = purple.scan(Path(self.tmp.name) / 'nope')
        self.assertFalse(found['ok'])
        self.assertEqual(found['reason'], 'no-folder')


class TestTable(Temp):
    def test_a_board_with_no_payload_is_still_a_row(self):
        img4(self.folder / 'iBSS.N71.img4', 'ibss')
        img4(self.folder / 'diag.N71.img4', 'diag')
        rows = {row['board']: row for row in purple.table(self.folder)}
        self.assertIn('n71ap', rows)
        self.assertTrue(rows['n71ap']['complete'])
        self.assertIn('d321ap', rows, 'a board Apple lists is never dropped for having no file')
        self.assertEqual(rows['d321ap']['kind'], 'none')
        self.assertEqual(rows['d321ap']['status_key'],
                         'В этой папке нет образов для этой платы.')

    def test_the_boards_apple_lists_for_this_range_are_all_present(self):
        rows = {row['board'] for row in purple.table(self.folder)}
        for board in ('n71ap', 'n71map', 'n66ap', 'n66map', 'n69ap', 'n69uap', 'd10ap', 'd101ap',
                      'd20ap', 'd201ap', 'd21ap', 'd211ap', 'd22ap', 'd221ap', 'd321ap', 'd331ap',
                      'n841ap', 'n104ap', 'd421ap', 'd431ap', 'd79ap'):
            self.assertIn(board, rows, board)

    def test_the_a7_and_a8_boards_carry_their_chip_and_its_source(self):
        rows = {row['board']: row for row in purple.table(self.folder)}
        self.assertEqual(rows['n61ap']['chip'], '0x7000')
        self.assertIn('CHIP', rows['n61ap']['chip_source'])

    def test_a_file_that_names_no_board_is_a_row_of_its_own(self):
        img4(self.folder / 'diag.D2X.img4', 'diag')
        rows = {row['board']: row for row in purple.table(self.folder)}
        self.assertIn('d2x', rows)
        self.assertEqual(rows['d2x']['chip'], '', 'a file name is not a chip')

    def test_a_partial_set_says_which_file_is_missing(self):
        img4(self.folder / 'iBoot.D20.img4', 'none')
        img4(self.folder / 'diag.D20.img4', 'diag')
        rows = {row['board']: row for row in purple.table(self.folder)}
        self.assertFalse(rows['d20ap']['complete'])
        self.assertEqual(rows['d20ap']['status_key'], 'В папке нет: {missing}. Загрузку начать нельзя.')
        self.assertEqual(rows['d20ap']['status_fields']['missing'], 'iBSS')

    def test_a_raw_set_is_not_the_set_this_program_drives(self):
        img4(self.folder / 'bootchain' / 't8020' / 'D321AP' / 'ibss.raw', 'ibss')
        img4(self.folder / 'bootchain' / 't8020' / 'D321AP' / 'diag.img4', 'diag')
        rows = {row['board']: row for row in purple.table(self.folder)}
        self.assertEqual(rows['d321ap']['kind'], 'raw')
        self.assertIn('ibss.raw', rows['d321ap']['status_key'])
        self.assertIn('IMG4', rows['d321ap']['status_key'])


DFU = {'ok': True, 'mode': 'DFU', 'board': 'N71AP', 'product': 'iPhone8,1',
       'cpid': '0x8000', 'bdid': '0x04', 'ecid': '0x1234'}
ROW = {'board': 'n71ap', 'chip': '0x8000', 'token': 'N71', 'kind': 'img4', 'complete': True,
       'files': {'ibss': {'name': 'iBSS.N71.img4', 'path': '/x/iBSS.N71.img4', 'type': 'ibss'},
                 'stage2': {'name': 'iBEC.N71.img4', 'path': '/x/iBEC.N71.img4', 'type': 'ibec'},
                 'diag': {'name': 'diag.N71.img4', 'path': '/x/diag.N71.img4', 'type': 'diag'}}}


D20 = {'board': 'd20ap', 'chip': '0x8015', 'token': 'D20', 'kind': 'img4', 'complete': True,
       'files': {'stage2': {'name': 'iBoot.D20.img4', 'path': '/x/iBoot.D20.img4', 'type': 'none'},
                 'diag': {'name': 'diag.D20.img4', 'path': '/x/diag.D20.img4', 'type': 'diag'}}}


class FakeClock:
    def __init__(self):
        self.now = 0.0
        self.slept = []

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


class TestPlan(unittest.TestCase):
    def test_a_complete_board_gets_every_step_in_order(self):
        made = purple.plan(ROW, DFU)
        self.assertTrue(made['ok'])
        self.assertEqual([step['key'] for step in made['steps']],
                         ['ibss', 'recovery', 'stage2', 'recovery2', 'bootargs', 'diag', 'go', 'after'])

    def test_the_boot_args_step_can_be_left_out(self):
        made = purple.plan(ROW, DFU, allow_bootargs=False)
        self.assertNotIn('bootargs', [step['key'] for step in made['steps']])

    def test_a_phone_that_is_not_in_dfu_is_named_in_its_own_mode(self):
        made = purple.plan(ROW, {**DFU, 'mode': 'Recovery'})
        self.assertFalse(made['ok'])
        self.assertEqual(made['reason'], 'not-dfu')
        self.assertEqual(made['mode'], 'Recovery')

    def test_a_phone_of_another_board_is_refused(self):
        made = purple.plan(ROW, {**DFU, 'board': 'D22AP'})
        self.assertFalse(made['ok'])
        self.assertEqual(made['reason'], 'board-mismatch')
        self.assertEqual(made['device'], 'D22AP')

    def test_no_step_asks_for_a_pwn(self):
        """Purple mode is Apple-signed images, not an exploit: a phone that was never pwned is
        the normal case, so nothing here may gate on a pwn marker."""
        made = purple.plan(ROW, {**DFU, 'pwned': False})
        self.assertTrue(made['ok'], made)
        keys = [step['key'] for step in made['steps']]
        self.assertNotIn('pwn', keys)
        self.assertFalse(any('pwn' in str(step).lower() for step in made['steps']), made['steps'])

    def test_the_bdid_twin_of_a_board_is_the_same_phone(self):
        row = {**ROW, 'board': 'd201ap', 'token': 'D20', 'chip': '0x8015', 'route': 'checkm8',
               'files': {'ibss': {'name': 'iBSS.D20.img4', 'path': '/x/iBSS.D20.img4', 'type': 'ibss'},
                         'diag': {'name': 'diag.D20.img4', 'path': '/x/diag.D20.img4', 'type': 'diag'}}}
        made = purple.plan(row, {**DFU, 'board': 'D20AP', 'cpid': '0x8015'})
        self.assertTrue(made['ok'], made)

    def test_a_set_with_no_stage_one_is_refused_by_name(self):
        row = {**ROW, 'files': {'diag': ROW['files']['diag']}}
        made = purple.plan(row, DFU)
        self.assertFalse(made['ok'])
        self.assertEqual(made['reason'], 'no-ibss')

    def test_a_set_with_no_diag_image_is_refused_by_name(self):
        row = {**ROW, 'files': {'ibss': ROW['files']['ibss']}}
        made = purple.plan(row, DFU)
        self.assertFalse(made['ok'])
        self.assertEqual(made['reason'], 'no-diag')

    def test_the_usbliter8_set_is_refused_before_anything_is_sent(self):
        row = {**ROW, 'kind': 'raw'}
        made = purple.plan(row, DFU)
        self.assertFalse(made['ok'])
        self.assertEqual(made['reason'], 'raw-set')

    def test_no_engine_is_not_a_missing_phone(self):
        self.assertEqual(purple.plan(ROW, {'ok': False, 'reason': 'no-engine'})['reason'], 'no-engine')


class Runner:
    """irecovery as a fake: answers -q with the mode it is told, and records every call."""

    def __init__(self, mode='Recovery', fail=None, answers=None, leaves_after_go=False):
        self.mode = mode
        self.fail = fail or set()
        self.answers = answers or {}
        self.calls = []
        self.leaves_after_go = leaves_after_go
        self.gone = False

    def __call__(self, args, env, timeout):
        self.calls.append(list(args[1:]))
        verb = args[1] if len(args) > 1 else ''
        if verb in self.fail:
            return 1, self.answers.get(verb, 'error')
        if verb == '-q':
            if self.gone:
                return 1, ''
            return 0, 'MODE: %s\n' % self.mode
        if verb == '-c' and list(args[2:3]) == ['go'] and self.leaves_after_go:
            # The Diags image booted and the phone stopped answering as iBoot.
            self.gone = True
        return 0, self.answers.get(verb, '')


class TestRun(Temp):
    def root(self):
        root = Path(self.tmp.name) / 'engine'
        (root / 'deps' / 'bin').mkdir(parents=True)
        (root / 'deps' / 'bin' / 'irecovery.exe').write_bytes(b'')
        return root

    def steps(self):
        made = purple.plan(ROW, DFU)
        self.assertTrue(made['ok'], made)
        return made['steps']

    def test_a_complete_run_reports_every_step_and_sends_the_images_in_order(self):
        runner, seen = Runner(leaves_after_go=True), []
        result = purple.run(self.root(), self.steps(), lambda kind, data: seen.append(data),
                            runner=runner, clock=FakeClock())
        self.assertTrue(result['ok'], result)
        sent = [call for call in runner.calls if call and call[0] == '-f']
        self.assertEqual(sent, [['-f', '/x/iBSS.N71.img4'], ['-f', '/x/iBEC.N71.img4'],
                                ['-f', '/x/diag.N71.img4']])
        self.assertEqual([row['key'] for row in seen if row['state'] == 'ok'],
                         ['ibss', 'recovery', 'stage2', 'recovery2', 'bootargs', 'diag', 'go', 'after'])

    def test_the_boot_args_are_written_and_saved(self):
        runner = Runner()
        purple.run(self.root(), self.steps(), lambda kind, data: None, runner=runner, clock=FakeClock())
        self.assertIn(['-c', 'setenvnp boot-args usbserial=enable'], runner.calls)
        self.assertIn(['-c', 'saveenv'], runner.calls)

    def test_a_failed_upload_stops_the_run_and_keeps_the_reason(self):
        runner, seen = Runner(fail={'-f'}), []
        result = purple.run(self.root(), self.steps(), lambda kind, data: seen.append(data),
                            runner=runner, clock=FakeClock())
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason'], 'upload-failed')
        last = [row for row in seen if row['key'] == 'ibss'][-1]
        self.assertEqual(last['state'], 'fail')
        self.assertEqual(last['reason'], 'upload-failed')
        self.assertIn('error', last['fields']['detail'])
        self.assertEqual(len([call for call in runner.calls if call[0] == '-f']), 1,
                         'nothing is sent after the first failure')

    def test_a_phone_that_does_not_come_back_in_recovery_is_a_step_that_failed(self):
        runner, seen = Runner(mode='DFU'), []
        result = purple.run(self.root(), self.steps(), lambda kind, data: seen.append(data),
                            runner=runner, clock=FakeClock())
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason'], 'no-recovery')
        row = [entry for entry in seen if entry['key'] == 'recovery'][-1]
        self.assertEqual(row['reason'], 'no-recovery')
        self.assertGreater(row['fields']['seconds'], 0)

    def test_a_file_that_names_another_type_is_never_sent(self):
        steps = self.steps()
        steps[0]['file'] = {**steps[0]['file'], 'type': 'diag'}
        runner, seen = Runner(), []
        result = purple.run(self.root(), steps, lambda kind, data: seen.append(data),
                            runner=runner, clock=FakeClock())
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason'], 'type-mismatch')
        self.assertEqual([call for call in runner.calls if call[0] == '-f'], [])
        row = [entry for entry in seen if entry['key'] == 'ibss'][-1]
        self.assertEqual(row['fields']['found'], 'diag')

    def test_a_file_that_names_no_type_is_sent_and_the_step_says_so(self):
        steps = self.steps()
        steps[0]['file'] = {**steps[0]['file'], 'type': ''}
        seen = []
        result = purple.run(self.root(), steps, lambda kind, data: seen.append(data),
                            runner=Runner(), clock=FakeClock())
        self.assertTrue(result['ok'], result)
        row = [entry for entry in seen if entry['key'] == 'ibss'][-1]
        self.assertEqual(row['state'], 'ok')
        self.assertEqual(row['reason'], 'type-unnamed')

    def test_a_stopped_run_sends_nothing_further(self):
        runner, seen = Runner(), []
        result = purple.run(self.root(), self.steps(), lambda kind, data: seen.append(data),
                            should_stop=lambda: True, runner=runner, clock=FakeClock())
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason'], 'cancelled')
        self.assertEqual(runner.calls, [])

    def test_a_phone_that_still_answers_after_go_is_reported_as_still_in_that_mode(self):
        runner, seen = Runner(mode='Recovery'), []
        result = purple.run(self.root(), self.steps(), lambda kind, data: seen.append(data),
                            runner=runner, clock=FakeClock())
        self.assertTrue(result['ok'])
        self.assertEqual(result['reason'], 'still-in-mode')
        row = [entry for entry in seen if entry['key'] == 'after'][-1]
        self.assertEqual(row['state'], 'warn')
        self.assertEqual(row['fields']['mode'], 'Recovery')


class TestReadDevice(Temp):
    def root(self):
        root = Path(self.tmp.name) / 'engine'
        (root / 'deps' / 'bin').mkdir(parents=True)
        (root / 'deps' / 'bin' / 'irecovery.exe').write_bytes(b'')
        return root

    def test_the_dfu_fields_and_the_pwn_marker_are_read(self):
        text = ('CPID: 0x8000\nCPRV: 0x11\nBDID: 0x04\nECID: 0x1234\nMODE: DFU\n'
                'PRODUCT: iPhone8,1\nMODEL: N71AP\nSRTG: iBoot-3332.0.0.1.23\n')
        reading = purple.read_device(self.root(), runner=lambda args, env, timeout: (0, text))
        self.assertTrue(reading['ok'])
        self.assertEqual(reading['mode'], 'DFU')
        self.assertEqual(reading['board'], 'N71AP')
        self.assertEqual(reading['cpid'], '0x8000')
        self.assertEqual(reading['bdid'], '0x04')

    def test_an_absent_phone_is_an_answer_with_a_reason(self):
        reading = purple.read_device(self.root(), runner=lambda args, env, timeout: (1, ''))
        self.assertFalse(reading['ok'])
        self.assertEqual(reading['reason'], 'absent')

    def test_no_engine_is_not_read_at_all(self):
        root = Path(self.tmp.name) / 'empty'
        root.mkdir()
        reading = purple.read_device(root, runner=lambda args, env, timeout: (0, 'MODE: DFU\n'))
        self.assertFalse(reading['ok'])
        self.assertEqual(reading['reason'], 'no-engine')


def make_ipsw(path, board='d20ap', version='16.7.16', build='20H392',
              members=(('iBSS', 'Firmware/dfu/iBSS.d20.RELEASE.im4p', 'ibss'),
                       ('iBEC', 'Firmware/dfu/iBEC.d20.RELEASE.im4p', 'ibec'))):
    """An IPSW with only the things this build reads: the manifest and the two stage files."""
    manifest = {'ProductVersion': version, 'ProductBuildVersion': build,
                'SupportedProductTypes': ['iPhone10,1'],
                'BuildIdentities': [{'Info': {'DeviceClass': board, 'ProductType': 'iPhone10,1'},
                                     'Manifest': {key: {'Info': {'Path': member}} for key, member, _ in members}}]}
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr('BuildManifest.plist', plistlib.dumps(manifest))
        for _, member, kind in members:
            archive.writestr(member, b'0\x83\x01\x00\x00\x16\x04IM4P\x16\x04' + kind.encode() + b'\x16\x19body')
    return str(path)


class TestIpsw(Temp):
    def test_the_board_identity_names_both_members_and_the_version(self):
        found = purple.ipsw_images(make_ipsw(self.folder / 'x.ipsw'), 'd20ap')
        self.assertTrue(found['ok'], found)
        self.assertEqual(found['members']['ibss'], 'Firmware/dfu/iBSS.d20.RELEASE.im4p')
        self.assertEqual(found['members']['stage2'], 'Firmware/dfu/iBEC.d20.RELEASE.im4p')
        self.assertEqual((found['version'], found['build']), ('16.7.16', '20H392'))

    def test_another_board_is_refused_not_used(self):
        found = purple.ipsw_images(make_ipsw(self.folder / 'x.ipsw', board='d22ap'), 'd20ap')
        self.assertFalse(found['ok'])
        self.assertEqual(found['reason'], 'no-board-in-ipsw')

    def test_an_identity_without_the_stage_files_is_named_as_such(self):
        found = purple.ipsw_images(make_ipsw(self.folder / 'x.ipsw', members=()), 'd20ap')
        self.assertFalse(found['ok'])
        self.assertEqual(found['reason'], 'no-ibss-in-ipsw')

    def test_a_file_that_is_not_an_ipsw_is_refused(self):
        path = self.folder / 'notes.ipsw'
        path.write_text('nope', encoding='utf-8')
        self.assertEqual(purple.ipsw_images(path, 'd20ap')['reason'], 'not-an-ipsw')

    def test_the_folder_wins_and_no_ipsw_is_opened(self):
        made = purple.stage_images(ROW, '/nonexistent.ipsw', self.folder / 'out')
        self.assertTrue(made['ok'], made)
        self.assertEqual(made['source']['kind'], 'folder')

    def test_stage_one_and_two_come_from_the_ipsw_when_the_folder_has_neither(self):
        path = make_ipsw(self.folder / 'x.ipsw')
        row = {**D20, 'files': {'diag': D20['files']['diag']}}
        made = purple.stage_images(row, path, self.folder / 'out')
        self.assertTrue(made['ok'], made)
        self.assertEqual(made['source']['kind'], 'ipsw')
        self.assertEqual(made['source']['version'], '16.7.16')
        self.assertEqual(purple.im4p_type(made['files']['ibss']['path']), 'ibss')
        self.assertEqual(purple.im4p_type(made['files']['stage2']['path']), 'ibec')
        self.assertIn('16.7.16', made['files']['ibss']['name'])

    def test_the_diags_image_is_never_taken_from_an_ipsw(self):
        path = make_ipsw(self.folder / 'x.ipsw')
        row = {**D20, 'files': {}}
        made = purple.stage_images(row, path, self.folder / 'out')
        self.assertTrue(made['ok'], 'stage 1 and 2 are filled')
        self.assertNotIn('diag', made['files'])
        self.assertEqual(purple.plan(row, {**DFU, 'board': 'D20AP'}, files=made['files'])['reason'],
                         'no-diag')

    def test_an_ipsw_for_another_board_is_refused(self):
        path = make_ipsw(self.folder / 'x.ipsw', board='d22ap')
        made = purple.stage_images(D20, path, self.folder / 'out')
        self.assertFalse(made['ok'])
        self.assertEqual(made['reason'], 'no-board-in-ipsw')

    def test_a_short_board_code_finds_its_own_full_device_class(self):
        path = make_ipsw(self.folder / 'x.ipsw', board='j71sap')
        found = purple.ipsw_images(path, 'j71s')
        self.assertTrue(found['ok'], found)
        self.assertEqual(found['members']['ibss'], 'Firmware/dfu/iBSS.d20.RELEASE.im4p')

    def test_the_other_die_of_the_same_ipad_is_not_taken(self):
        path = make_ipsw(self.folder / 'x.ipsw', board='j71tap')
        found = purple.ipsw_images(path, 'j71s')
        self.assertFalse(found['ok'])
        self.assertEqual(found['reason'], 'no-board-in-ipsw')

    def test_a_member_that_is_not_the_expected_type_is_refused(self):
        path = make_ipsw(self.folder / 'x.ipsw',
                         members=(('iBSS', 'Firmware/dfu/iBSS.d20.RELEASE.im4p', 'diag'),))
        made = purple.stage_images(D20, path, self.folder / 'out')
        self.assertFalse(made['ok'])
        self.assertEqual(made['reason'], 'not-ibss')

    def test_a_plan_uses_the_ipsw_files_and_a_run_reports_where_they_came_from(self):
        path = make_ipsw(self.folder / 'x.ipsw')
        stage = purple.stage_images(D20, path, self.folder / 'out')
        made = purple.plan(D20, {**DFU, 'board': 'D20AP'}, files=stage['files'])
        self.assertTrue(made['ok'], made)
        made['steps'][0]['source'] = stage['source']
        seen = []
        purple.run(Path(self.tmp.name), made['steps'], lambda kind, data: seen.append(data),
                   runner=Runner(leaves_after_go=True), clock=FakeClock())
        first = [entry for entry in seen if entry['key'] == 'ibss'][-1]
        self.assertEqual(first['source']['version'], '16.7.16')
        self.assertIn('iBSS.d20.RELEASE.im4p', first['file'])


class TestDevices(Temp):
    def rows(self):
        img4(self.folder / 'iBSS.N71.img4', 'ibss')
        img4(self.folder / 'diag.N71.img4', 'diag')
        img4(self.folder / 'iBSS.J96.img4', 'ibss')
        img4(self.folder / 'diag.J96.img4', 'diag')
        img4(self.folder / 'iBSS.J71S.img4', 'ibss')
        return purple.table(self.folder)

    def test_phones_come_first_and_carry_their_board_and_chip(self):
        found = purple.devices(self.rows())
        kinds = [entry['kind'] for entry in found]
        self.assertEqual(kinds, sorted(kinds, key=lambda kind: kind != 'phone'))
        six_s = next(entry for entry in found if entry['name'] == 'iPhone 6s')
        self.assertEqual(six_s['board'], 'n71ap')
        self.assertEqual(six_s['chip_name'], 'A9')
        self.assertIn('n71map', six_s['boards'])

    def test_a_plus_name_is_written_the_way_apple_writes_it(self):
        names = {entry['name'] for entry in purple.devices(self.rows())}
        self.assertIn('iPhone 6s Plus', names)
        self.assertNotIn('iPhone 6s+', names)

    def test_an_ipad_carries_the_name_the_list_gives_it(self):
        found = purple.devices(self.rows())
        mini = next(entry for entry in found if entry['board'] == 'j96')
        self.assertEqual(mini['name'], 'iPad mini 4 (WiFi)')
        self.assertTrue(mini['supported'])

    def test_an_ipad_with_no_row_is_still_listed_and_marked_unsupported(self):
        found = purple.devices(self.rows())
        mini2 = next(entry for entry in found if entry['board'] == 'j85')
        self.assertEqual(mini2['name'], 'iPad mini 2 (WiFi)')
        self.assertFalse(mini2['supported'])

    def test_the_two_dies_of_the_fifth_generation_ipad_are_two_devices(self):
        found = {entry['board']: entry for entry in purple.devices(self.rows())}
        self.assertEqual(found['j71s']['name'], found['j71t']['name'])
        self.assertNotEqual(found['j71s']['key'], found['j71t']['key'])
        self.assertEqual(found['j71s']['die'], 'Samsung S8000 (14 nm)')
        self.assertEqual(found['j71t']['die'], 'TSMC S8003 (16 nm)')

    def test_the_five_ipads_he_named_carry_his_names_and_model_numbers(self):
        found = {entry['board']: entry for entry in purple.devices(self.rows())}
        five = {'j71s': ('iPad 5th Gen (2017)', 'iPad6,11 / iPad6,12', 'A9'),
                'j71t': ('iPad 5th Gen (2017)', 'iPad6,11 / iPad6,12', 'A9'),
                'j71b': ('iPad 6th Gen (2018)', 'iPad7,5 / iPad7,6', 'A10 Fusion'),
                'j120': ('iPad Pro 12.9-inch 2nd Gen (2017)', 'iPad7,1 / iPad7,2', 'A10X Fusion'),
                'j207': ('iPad Pro 10.5-inch (2017)', 'iPad7,3 / iPad7,4', 'A10X Fusion')}
        for board, (name, models, chip) in five.items():
            entry = found[board]
            self.assertEqual(entry['name'], name, board)
            self.assertEqual(entry['models'], models, board)
            self.assertEqual(entry['chip_name'], chip, board)
            self.assertFalse(entry['uncertain'], board)


class TestFallbackDiag(Temp):
    def build(self, board='d101ap'):
        img4(self.folder / 'iBSS.D101.img4', 'ibss')
        img4(self.folder / 'iBoot.D101.img4', 'ibec')
        img4(self.folder / 'iBSS.D10.img4', 'ibss')
        img4(self.folder / 'diag.D10.img4', 'diag')
        return {row['board']: row for row in purple.table(self.folder)}

    def test_a_missing_diag_is_borrowed_and_marked_as_borrowed(self):
        row = self.build()['d101ap']
        self.assertTrue(row['complete'])
        self.assertTrue(row['fallback'])
        self.assertEqual(row['diag_from'], 'd10')
        self.assertEqual(row['diag_why'], 'same-soc-different-modem')
        self.assertEqual(row['status_key'], 'Diag взят у {source}: {why}. На телефоне не проверено.')
        self.assertEqual(row['files']['diag']['borrowed_from'], 'd10')

    def test_the_loan_is_refused_when_the_switch_is_off(self):
        rows = {row['board']: row for row in purple.table(self.folder, allow_fallback=False)}
        row = rows['d101ap']
        self.assertFalse(row['complete'])
        self.assertFalse(row.get('fallback'))

    def test_a_borrowed_diag_is_never_treated_as_the_boards_own(self):
        row = self.build()['d101ap']
        made = purple.plan(row, {**DFU, 'board': 'D101AP'})
        self.assertTrue(made['ok'], made)
        diag = [step for step in made['steps'] if step['key'] == 'diag'][0]
        self.assertEqual(diag['source']['kind'], 'fallback')
        self.assertEqual(diag['source']['from'], 'd10')

    def test_the_chains_start_with_a_die_match_and_then_the_board(self):
        self.assertEqual(purple.FALLBACK_DIAG['d101'], (('d10', 'same-soc-different-modem'),))
        self.assertEqual(purple.FALLBACK_DIAG['d20'], (('d2x', 'same-soc'),))
        self.assertEqual(purple.FALLBACK_DIAG['d21'], (('d2x', 'same-soc'),))
        self.assertEqual(purple.FALLBACK_DIAG['n71m'],
                         (('n66m', 'same-die'), ('n71', 'same-board-different-die')))
        self.assertEqual(purple.FALLBACK_DIAG['n66m'],
                         (('n71m', 'same-die'), ('n66', 'same-board-different-die')))
        self.assertEqual(purple.FALLBACK_DIAG['n69'],
                         (('n71m', 'same-die'), ('n66m', 'same-die'),
                          ('n69u', 'same-board-different-die'),
                          ('n71', 'same-generation-other-die'),
                          ('n66', 'same-generation-other-die')))
        for board, chain in purple.FALLBACK_DIAG.items():
            for donor, why in chain:
                self.assertIn(why, purple.WHY_TEXT, '%s: %s has no sentence' % (board, why))


class TestClassify(Temp):
    def test_a_plain_diag_is_a_diag(self):
        img4(self.folder / 'diag.D20.img4', 'diag')
        self.assertEqual(purple.classify(self.folder / 'diag.D20.img4')[0], 'diag')

    def test_a_diag_wrapped_as_ibec_is_read_from_its_banner(self):
        path = self.folder / 'diag.img4'
        head = b'0\x83\x01\x00\x00\x16\x04IM4P\x16\x04ibec\x16\x19'
        path.write_bytes(head + b'factory_d3x_sustaining EFI HWTE Build System' + b'x' * 64)
        self.assertEqual(purple.classify(path), ('diag', 'banner'))

    def test_a_real_ibec_is_stage_two(self):
        path = self.folder / 'iBEC.N71.img4'
        head = b'0\x83\x01\x00\x00\x16\x04IM4P\x16\x04ibec\x16\x19'
        path.write_bytes(head + b'iBootStage2 for n71, Copyright 2007-2016' + b'x' * 64)
        self.assertEqual(purple.classify(path)[0], 'stage2')

    def test_the_scan_puts_a_wrapped_diag_in_the_diag_slot_not_the_stage_two_slot(self):
        path = self.folder / 'iBEC.D321.img4'
        head = b'0\x83\x01\x00\x00\x16\x04IM4P\x16\x04ibec\x16\x19'
        path.write_bytes(head + b'factory_d3x_sustaining EFI HWTE Build System' + b'x' * 64)
        found = purple.scan(self.folder)
        self.assertIn('diag', found['payloads']['D321'])
        self.assertNotIn('stage2', found['payloads']['D321'])
        self.assertEqual(found['payloads']['D321']['diag']['why'], 'banner')


class ExitClock:
    def __init__(self):
        self.slept = []

    def sleep(self, seconds):
        self.slept.append(seconds)


class FakeIrecovery:
    """irecovery as a recorder: every argv, and an answer chosen per command."""

    def __init__(self, replies=None, mode_after=''):
        self.calls = []
        self.replies = replies or {}
        self.mode_after = mode_after

    def __call__(self, args, env, timeout):
        self.calls.append(list(args))
        tail = ' '.join(args[1:]).strip()
        if tail == '-q':
            if self.mode_after:
                return 0, 'MODE: %s\n' % self.mode_after
            return 1, ''
        for key, value in self.replies.items():
            if key in tail:
                return value
        return 0, ''

    def sent(self):
        return [' '.join(call[1:]) for call in self.calls]


EXIT_READING = {'ok': True, 'reason': '', 'mode': 'DFU', 'board': 'N71AP', 'cpid': '0x8000',
           'bdid': '0x0A', 'ecid': '1234'}
EXIT_ROW = {'board': 'n71ap', 'chip': '0x8000', 'name': 'iPhone 6s'}


def make_ipsw_banner(path, board, version, build, banner, date):
    """An IPSW whose iBSS prints the build and date a real one does."""
    manifest = {'ProductVersion': version, 'ProductBuildVersion': build,
                'SupportedProductTypes': ['iPhone10,1'],
                'BuildIdentities': [{'Info': {'DeviceClass': board, 'ProductType': 'iPhone10,1'},
                                     'Manifest': {'iBSS': {'Info': {'Path': 'Firmware/dfu/iBSS.' + board + '.RELEASE.im4p'}},
                                                  'iBEC': {'Info': {'Path': 'Firmware/dfu/iBEC.' + board + '.RELEASE.im4p'}}}}]}
    head = b'0\x83\x01\x00\x00\x16\x04IM4P\x16\x04ibss\x16\x19'
    body = (' %s %s ' % (banner, date)).encode()
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr('BuildManifest.plist', plistlib.dumps(manifest))
        archive.writestr('Firmware/dfu/iBSS.' + board + '.RELEASE.im4p', head + body)
        archive.writestr('Firmware/dfu/iBEC.' + board + '.RELEASE.im4p', head.replace(b'ibss', b'ibec') + body)
    return str(path)


def fake_diag(path, tag, date, size=4096):
    """A file with a Diags banner: the tag and the build date are what the page reads."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    head = b'0\x83\x01\x00\x00\x16\x04IM4P\x16\x04diag\x16\x19'
    Path(path).write_bytes(head + (' factory_n71_pvt %s EFI BuildEng %s 0' % (tag, date)).encode()
                           + b'x' * size)
    return str(path)


class TestDies(Temp):
    def test_each_a9_board_carries_the_cpid_its_identity_gives_it(self):
        self.assertEqual(purple.A9_DIES['n69ap'], ('0x8003', 's8003'))
        self.assertEqual(purple.A9_DIES['n69uap'], ('0x8000', 's8000'))
        self.assertEqual(purple.A9_DIES['n71ap'], ('0x8000', 's8000'))
        self.assertEqual(purple.A9_DIES['n71map'], ('0x8003', 's8003'))
        self.assertEqual(purple.A9_DIES['n66ap'], ('0x8000', 's8000'))
        self.assertEqual(purple.A9_DIES['n66map'], ('0x8003', 's8003'))
        self.assertEqual(purple.A9_DIES['j71s'], ('0x8000', 's8000'))
        self.assertEqual(purple.A9_DIES['j71t'], ('0x8003', 's8003'))

    def test_the_rows_show_the_verified_die_not_the_one_number_for_all_a9(self):
        rows = {row['board']: row for row in purple.boards()}
        self.assertEqual(rows['n69ap']['chip'], '0x8003')
        self.assertEqual(rows['n69uap']['chip'], '0x8000')
        self.assertEqual(rows['n71map']['chip'], '0x8003')
        self.assertEqual(rows['n66map']['chip'], '0x8003')
        self.assertIn('ipsw.me', rows['n69ap']['chip_source'])

    def test_the_die_match_is_tried_before_the_same_board(self):
        fake_diag(self.folder / 'diag.N71m.img4', 'casaval_n71m_17C315aa', '2015/08/14')
        fake_diag(self.folder / 'diag.N66m.img4', 'casaval_n66m_17C315aa', '2015/08/14')
        fake_diag(self.folder / 'diag.N69u.img4', 'casaval_n69u_17C315aa', '2015/08/14')
        img4(self.folder / 'iBSS.N69.img4', 'ibss')
        rows = {row['board']: row for row in purple.table(str(self.folder))}
        row = rows['n69ap']
        self.assertEqual(row.get('diag_from'), 'n71m')
        self.assertEqual(row.get('diag_why'), 'same-die')

    def test_the_same_board_comes_before_another_family(self):
        fake_diag(self.folder / 'diag.N69u.img4', 'casaval_n69u_17C315aa', '2015/08/14')
        fake_diag(self.folder / 'diag.N71.img4', 'N71Casaval17C315aa', '2015/08/14')
        img4(self.folder / 'iBSS.N69.img4', 'ibss')
        rows = {row['board']: row for row in purple.table(str(self.folder))}
        row = rows['n69ap']
        self.assertEqual(row.get('diag_from'), 'n69u')
        self.assertEqual(row.get('diag_why'), 'same-board-different-die')

    def test_the_other_die_of_the_generation_is_the_last_resort(self):
        fake_diag(self.folder / 'diag.N71.img4', 'N71Casaval17C315aa', '2015/08/14')
        img4(self.folder / 'iBSS.N69.img4', 'ibss')
        rows = {row['board']: row for row in purple.table(str(self.folder))}
        row = rows['n69ap']
        self.assertEqual(row.get('diag_from'), 'n71')
        self.assertEqual(row.get('diag_why'), 'same-generation-other-die')
        self.assertEqual(row.get('status_key'), 'Diag взят у {source}: {why}. На телефоне не проверено.')

    def test_the_borrowed_row_still_says_it_was_not_tested(self):
        fake_diag(self.folder / 'diag.N71m.img4', 'casaval_n71m_17C315aa', '2015/08/14')
        img4(self.folder / 'iBSS.N69.img4', 'ibss')
        rows = {row['board']: row for row in purple.table(str(self.folder))}
        row = rows['n69ap']
        self.assertTrue(row.get('fallback'))
        self.assertIn('На телефоне не проверено', row.get('status_key', ''))


class TestGeneration(Temp):
    def test_a_diag_names_its_own_build_and_date(self):
        path = fake_diag(self.folder / 'diag.N71.img4', 'N71Casaval17C315aa', '2015/08/14')
        reading = purple.image_generation(path)
        self.assertEqual(reading['tag'], 'N71Casaval17C315aa')
        self.assertEqual(reading['date'], '2015-08-14')

    def test_a_stage_one_names_its_iboot_build(self):
        path = self.folder / 'iBSS.N71.img4'
        path.write_bytes(b'0\x83\x01\x00\x00\x16\x04IM4P\x16\x04ibss\x16\x19 iBoot-3406.50.244')
        self.assertEqual(purple.image_generation(path)['build'], 'iBoot-3406.50.244')

    def test_the_distance_is_read_from_the_two_dates(self):
        gap = purple.generation_gap({'date': '2016-07-29'}, {'date': '2018-01-24'})
        self.assertTrue(gap['known'])
        self.assertEqual(gap['years'], 2)
        self.assertFalse(gap['far'])
        gap = purple.generation_gap({'date': '2015-08-14'}, {'date': '2019-06-01'})
        self.assertEqual(gap['years'], 4)
        self.assertTrue(gap['far'])
        gap = purple.generation_gap({'date': ''}, {'date': '2019-06-01'})
        self.assertFalse(gap['known'])
        self.assertFalse(gap['far'])

    def test_the_oldest_ipsw_for_the_board_is_the_one_chosen(self):
        old = make_ipsw_banner(self.folder / 'old.ipsw', 'n71ap', '9.3.5', '13G36', 'iBoot-2817.60.2', '2016/08/10')
        new = make_ipsw_banner(self.folder / 'new.ipsw', 'n71ap', '15.7.9', '19H365', 'iBoot-7459.202.8', '2023/04/01')
        choice = purple.oldest_ipsw('n71ap', [new, old])
        self.assertTrue(choice['ok'], choice)
        self.assertEqual(choice['path'], old)
        self.assertEqual(choice['version'], '9.3.5')
        self.assertEqual(choice['count'], 2)
        self.assertEqual(choice['reason_key'], 'oldest-of-many')

    def test_an_ipsw_without_the_board_is_not_a_candidate(self):
        other = make_ipsw_banner(self.folder / 'other.ipsw', 'd22ap', '15.7.9', '19H365', 'iBoot-7459.202.8', '2023/04/01')
        self.assertEqual(purple.oldest_ipsw('n71ap', [other])['reason'], 'no-ipsw-for-board')
        only = make_ipsw_banner(self.folder / 'one.ipsw', 'n71ap', '15.7.9', '19H365', 'iBoot-7459.202.8', '2023/04/01')
        self.assertEqual(purple.oldest_ipsw('n71ap', [only])['reason_key'], 'only-one')

    def test_a_borrowed_diag_takes_its_stage_one_from_the_ipsw_even_when_the_folder_has_one(self):
        folder_ibss = self.folder / 'iBSS.N69.img4'
        img4(folder_ibss, 'ibss')
        row = {'board': 'n69ap', 'files': {'ibss': {'name': 'iBSS.N69.img4', 'path': str(folder_ibss), 'type': 'ibss'},
                                           'stage2': {'name': 'iBEC.N69.img4', 'path': str(folder_ibss), 'type': 'ibec'},
                                           'diag': {'name': 'diag.N71m.img4', 'path': str(folder_ibss), 'type': 'diag',
                                                    'borrowed_from': 'n71m', 'borrowed_why': 'same-die'}}}
        ipsw = make_ipsw_banner(self.folder / 'old.ipsw', 'n69ap', '9.3.5', '13G36', 'iBoot-2817.60.2', '2016/08/10')
        made = purple.stage_images(row, ipsw, self.folder / 'out', prefer_ipsw=True)
        self.assertTrue(made['ok'], made)
        self.assertEqual(made['source']['kind'], 'ipsw')
        self.assertEqual(made['source']['version'], '9.3.5')
        self.assertIn('iOS 9.3.5', made['files']['ibss']['name'])
        plain = purple.stage_images(row, ipsw, self.folder / 'out2')
        self.assertEqual(plain['source']['kind'], 'folder')


class TestExit(Temp):
    def test_a_clean_exit_clears_what_the_program_set_and_says_only_what_was_confirmed(self):
        made = purple.exit_plan(EXIT_READING, {'ecid': '1234', 'board': 'n71ap'}, EXIT_ROW)
        self.assertTrue(made['ok'], made)
        self.assertTrue(made['same_phone'])
        steps, runner, clock = [], FakeIrecovery(), FakeClock()
        result = purple.exit_run('/root', made['steps'], lambda kind, data: steps.append(data),
                                 runner=runner, clock=clock)
        sent = runner.sent()
        self.assertTrue(result['ok'], result)
        self.assertTrue(result['acknowledged'])
        self.assertIn('-c setenvnp boot-args', sent)
        self.assertIn('-c setenv auto-boot true', sent)
        self.assertEqual(sent.count('-c saveenv'), 2, sent)
        self.assertIn('-c reboot', sent)
        self.assertLess(sent.index('-c setenvnp boot-args'), sent.index('-c setenv auto-boot true'))
        self.assertLess(sent.index('-c setenv auto-boot true'), sent.index('-c reboot'))
        self.assertEqual(sent[-1], '-q', 'the last word is the phone, not the command')
        after = [step for step in steps if step['key'] == 'after'][0]
        self.assertEqual(after['state'], 'ok')
        self.assertEqual(after['reason'], 'not-confirmed')
        self.assertNotIn('purple', str(result).lower(),
                         'a returned command never proves the phone is out of purple')

    def test_an_exit_with_nothing_set_leaves_boot_args_alone(self):
        made = purple.exit_plan(EXIT_READING, {}, EXIT_ROW)
        self.assertTrue(made['ok'])
        self.assertFalse(made['same_phone'])
        bootargs = [step for step in made['steps'] if step['key'] == 'bootargs'][0]
        self.assertEqual(bootargs.get('skip'), 'untouched')
        steps, runner = [], FakeIrecovery()
        result = purple.exit_run('/root', made['steps'], lambda kind, data: steps.append(data),
                                 runner=runner, clock=ExitClock())
        sent = runner.sent()
        self.assertTrue(result['ok'])
        self.assertNotIn('-c setenvnp boot-args', sent, 'boot-args it never wrote must not be cleared')
        self.assertFalse(any('boot-args' in line for line in sent), sent)
        self.assertIn('-c setenv auto-boot true', sent)
        said = [step for step in steps if step['key'] == 'bootargs'][0]
        self.assertEqual(said['state'], 'skipped')
        self.assertEqual(said['reason'], 'untouched')

    def test_a_record_for_another_phone_is_not_this_phones(self):
        made = purple.exit_plan(dict(EXIT_READING, ecid='9999'), {'ecid': '1234', 'board': 'n71ap'}, EXIT_ROW)
        self.assertFalse(made['same_phone'])
        self.assertNotIn('setenvnp', str(made['steps']))

    def test_a_phone_that_does_not_answer_gets_no_commands_and_no_claim(self):
        made = purple.exit_plan({'ok': False, 'reason': 'absent'}, {'ecid': '1234'}, EXIT_ROW)
        self.assertFalse(made['ok'])
        self.assertEqual(made['reason'], 'absent')
        self.assertNotIn('steps', made)
        runner = FakeIrecovery()
        if made.get('steps'):
            purple.exit_run('/root', made['steps'], lambda kind, data: None,
                            runner=runner, clock=ExitClock())
        self.assertEqual(runner.calls, [], 'nothing is sent to a phone that is not there')

    def test_a_refused_reboot_is_reported_as_not_acknowledged(self):
        made = purple.exit_plan(EXIT_READING, {'ecid': '1234'}, EXIT_ROW)
        steps = []
        result = purple.exit_run('/root', made['steps'], lambda kind, data: steps.append(data),
                                 runner=FakeIrecovery({'reboot': (1, 'ERROR: usb write failed')}),
                                 clock=ExitClock())
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason'], 'no-reboot')
        self.assertFalse(result['acknowledged'])
        said = [step for step in steps if step['key'] == 'reboot'][0]
        self.assertEqual(said['state'], 'fail')
        self.assertIn('usb write failed', said['fields']['detail'])

    def test_a_phone_still_in_its_old_mode_is_named_rather_than_called_fixed(self):
        made = purple.exit_plan(EXIT_READING, {}, EXIT_ROW)
        steps = []
        result = purple.exit_run('/root', made['steps'], lambda kind, data: steps.append(data),
                                 runner=FakeIrecovery(mode_after='DFU'), clock=ExitClock())
        self.assertTrue(result['ok'])
        after = [step for step in steps if step['key'] == 'after'][0]
        self.assertEqual(after['state'], 'warn')
        self.assertEqual(after['reason'], 'still-in-mode')
        self.assertEqual(after['fields']['mode'], 'DFU')

    def test_a_board_with_no_recorded_combination_gets_no_guess(self):
        self.assertEqual(purple.manual_exit('n104ap', '0x8030'), '')
        self.assertEqual(purple.manual_exit('d321ap', '0x8020'), '')
        self.assertEqual(purple.manual_exit('', ''), '')
        self.assertEqual(purple.manual_exit('j120ap', '0x8001'), '')
        self.assertEqual(purple.manual_exit('n71ap', '0x8000'), 'power-home')
        self.assertEqual(purple.manual_exit('j96ap', '0x7001'), 'power-home')
        self.assertEqual(purple.manual_exit('d10ap', '0x8010'), 'power-volume-down')
        self.assertEqual(purple.manual_exit('d22ap', '0x8015'), 'volume-up-down-side')
        self.assertEqual(purple.manual_exit('j71s', '0x8000'), 'power-home')


class TestNothingIsBundled(unittest.TestCase):
    def test_no_image_ships_with_the_program(self):
        shipped = [path.name for path in core.BASE.rglob('*.img4')]
        self.assertEqual(shipped, [], 'an Apple image must never be part of the build')

    def test_the_build_script_adds_no_image(self):
        text = (core.BASE / 'BUILD_EXE.cmd').read_text(encoding='utf-8', errors='replace')
        for line in text.splitlines():
            if '--add-data' in line:
                self.assertNotIn('.img4', line)
                self.assertNotIn('.raw', line)

    def test_the_page_reads_a_folder_and_never_a_fixed_path(self):
        source = (core.BASE / 'purple.py').read_text(encoding='utf-8')
        self.assertNotIn('unlocktool', source.lower())
        self.assertNotIn('usbliter8ctl boot', source.lower())


if __name__ == '__main__':
    unittest.main()
