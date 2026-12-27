"""What macrestore promises, checked without a Mac and without restorekit.

Every test here runs on a machine with no Apple hardware: the restorekit answers are strings
this file wrote, and the USB rows are what Windows would have enumerated. That is the whole
point - the parts that need a real T2 or Apple Silicon Mac on the bench are named in
docs/mac-restore.md as unverified, and nothing in this file pretends otherwise.
"""
import io
import json
import plistlib
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import core as c
import macrestore as m


def make_ipsw(folder, mac=True, model='MacBookPro18,3'):
    """A zip shaped like an IPSW: a BuildManifest with or without the macOS variant."""
    identity = {'Info': {'Variant': 'Customer Erase Install (IPSW)'}}
    if mac:
        identity['Info']['MacOSVariant'] = 'macOS Customer'
    manifest = {'ProductVersion': '15.2', 'ProductBuildVersion': '24C101',
                'BuildIdentities': [identity]}
    if mac:
        manifest['SupportedProductTypes'] = [model, 'MacBookAir10,1']
    path = Path(folder) / ('mac.ipsw' if mac else 'iphone.ipsw')
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr('BuildManifest.plist', plistlib.dumps(manifest))
        archive.writestr('Firmware/all_flash/DeviceTree.dummy', b'x')
    return path


def payload(devices):
    return {'devices': devices, 'host_ports': [], 'dongles': []}


MAC = {'name': 'MacBook Pro (14-inch, M1 Pro, 2021)', 'mode': 'Dfu', 'mode_label': 'DFU',
       'ecid': 0xc60a812345678, 'srnm': 'C02XX0000000', 'driver_ready': True,
       'connection': 'direct', 'via_dongle': False,
       'identity': {'cpid': 0x6001, 'bdid': 2, 'board': 'J314sAP',
                    'identifier': 'MacBookPro18,3'}}
PHONE = {'name': 'iPhone 17', 'mode': 'Dfu', 'mode_label': 'DFU', 'ecid': 0x1234,
         'driver_ready': True, 'identity': {'identifier': 'iPhone18,3'}}


class TestFindingTheProgram(unittest.TestCase):
    def test_a_configured_path_wins(self):
        with tempfile.TemporaryDirectory() as folder:
            tool = Path(folder) / 'restorekit.exe'
            tool.write_bytes(b'MZ')
            self.assertEqual(m.find_tool(str(tool)), tool)

    def test_the_data_folder_is_searched(self):
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(m.c, 'DATA', Path(folder)), \
                patch.object(m.c, 'BASE', Path(folder) / 'nowhere'):
            (Path(folder) / 'restorekit').mkdir()
            tool = Path(folder) / 'restorekit' / 'restorekit-cli.exe'
            tool.write_bytes(b'MZ')
            with patch.object(m.shutil, 'which', return_value=None):
                self.assertEqual(m.find_tool(''), tool)

    def test_nothing_installed_is_none_not_a_guess(self):
        with patch.object(m.c, 'DATA', Path('/nonexistent-a')), \
                patch.object(m.c, 'BASE', Path('/nonexistent-b')), \
                patch.object(m.shutil, 'which', return_value=None):
            self.assertIsNone(m.find_tool(''))

    def test_a_missing_configured_path_falls_through(self):
        with patch.object(m.c, 'DATA', Path('/nonexistent-a')), \
                patch.object(m.c, 'BASE', Path('/nonexistent-b')), \
                patch.object(m.shutil, 'which', return_value='/usr/bin/restorekit.exe'):
            self.assertEqual(m.find_tool('/no/such/restorekit.exe'), Path('/usr/bin/restorekit.exe'))


class TestReadingRestorekit(unittest.TestCase):
    def test_the_last_device_object_wins_over_noise(self):
        text = ('warning: something the loader printed\n'
                '{"devices": [], "host_ports": [], "dongles": []}\n'
                '{"devices": [{"name": "x"}], "host_ports": [], "dongles": []}\n')
        self.assertEqual(m._json_object(text)['devices'], [{'name': 'x'}])

    def test_no_json_at_all_is_none(self):
        self.assertIsNone(m._json_object('restorekit: no such device\n'))

    def test_only_macs_are_taken_from_the_list(self):
        rows = m.mac_devices(payload([MAC, PHONE]))
        self.assertEqual([row['model'] for row in rows], ['MacBookPro18,3'])
        self.assertEqual(rows[0]['mode'], 'dfu')
        self.assertTrue(rows[0]['driver_ready'])

    def test_an_ibridge_is_a_t2_mac(self):
        t2 = dict(MAC, identity={'identifier': 'iBridge2,1'}, name='MacBook Pro (16-inch, 2019)')
        self.assertEqual(len(m.mac_devices(payload([t2]))), 1)

    def test_an_unresolved_device_is_not_claimed_as_a_mac(self):
        unknown = {'name': 'Apple Mobile Device (DFU Mode)', 'mode': 'Dfu', 'ecid': 1}
        self.assertEqual(m.mac_devices(payload([unknown])), [])

    def test_a_refused_list_is_a_sentence_not_a_traceback(self):
        with patch.object(m.c, 'command', return_value=(1, 'restorekit: access denied')):
            with self.assertRaises(ValueError) as caught:
                m.list_devices(Path('/x/restorekit.exe'))
        self.assertIn('access denied', str(caught.exception))


class TestWindowsUsb(unittest.TestCase):
    def test_only_apple_devices_with_their_driver(self):
        rows = [('USB\\VID_05AC&PID_1227\\ABC', ''),
                ('USB\\VID_05AC&PID_1281\\DEF', 'usbaapl64'),
                ('USB\\VID_0BDA&PID_8153\\GHI', 'usbhub3')]
        found = m.usb_apple(lambda: rows)
        self.assertEqual([row['pid_hex'] for row in found], ['0x1227', '0x1281'])
        self.assertEqual([row['service'] for row in found], ['', 'usbaapl64'])
        self.assertEqual([row['kind'] for row in found], ['dfu', 'recovery'])

    def test_the_dongles_own_interface_is_not_a_target(self):
        found = m.usb_apple(lambda: [('USB\\VID_05AC&PID_1881\\J', 'WinUSB')])
        self.assertEqual(found[0]['kind'], 'kis')

    def test_off_windows_there_is_nothing_to_read(self):
        with patch.object(m.os, 'name', 'posix'):
            self.assertEqual(m.usb_apple(), [])


class TestTheFirmwareFile(unittest.TestCase):
    def test_a_mac_ipsw_is_identified_by_its_own_manifest(self):
        with tempfile.TemporaryDirectory() as folder:
            info = m.ipsw(make_ipsw(folder))
        self.assertEqual(info['version'], '15.2')
        self.assertEqual(info['build'], '24C101')
        self.assertEqual(info['variants'], ['macOS Customer'])
        self.assertIn('MacBookPro18,3', info['models'])

    def test_an_iphone_ipsw_is_refused_by_name(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError) as caught:
                m.ipsw(make_ipsw(folder, mac=False))
        self.assertIn('MacOSVariant', str(caught.exception))

    def test_a_file_that_is_not_an_ipsw_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'notes.ipsw'
            path.write_bytes(b'not a zip')
            with self.assertRaises(ValueError):
                m.ipsw(path)
            with self.assertRaises(ValueError):
                m.ipsw(Path(folder) / 'absent.ipsw')

    def test_an_ipsw_built_for_other_macs_says_so(self):
        with tempfile.TemporaryDirectory() as folder:
            info = m.ipsw(make_ipsw(folder))
        self.assertEqual(m.model_refusal(info, 'MacBookPro18,3'), '')
        self.assertEqual(m.model_refusal(info, 'MacBookAir10,1'), '')
        self.assertIn('MacBookPro18,3', m.model_refusal(info, 'Mac14,2'))
        self.assertEqual(m.model_refusal({'models': []}, 'Mac14,2'), '')


class TestTheCommandLine(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.tool = Path(self.folder.name) / 'restorekit.exe'
        self.tool.write_bytes(b'MZ')
        self.ipsw = make_ipsw(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def test_restore_erases_and_says_so(self):
        args = m.command_for('restore', self.tool, self.ipsw, '0xc60a812345678')
        self.assertEqual(args[1:], ['--json', 'restore', '--ipsw', str(self.ipsw),
                                    '--ecid', '0xc60a812345678', '--yes'])

    def test_revive_has_no_erase_confirmation(self):
        args = m.command_for('revive', self.tool, self.ipsw, 12345)
        self.assertIn('revive', args)
        self.assertNotIn('--yes', args)
        self.assertEqual(args[-2:], ['--ecid', '0x3039'])

    def test_no_exploit_or_ignore_option_can_be_reached(self):
        for action in m.ACTIONS:
            args = m.command_for(action, self.tool, self.ipsw, '0x1')
            self.assertEqual([token for token in args if token in m.FORBIDDEN], [])

    def test_a_hostile_ecid_cannot_add_an_argument(self):
        for hostile in ('0x1 --pwn', '0x1; rm -rf /', '0x1\n--custom', 'pwn'):
            with self.assertRaises(ValueError):
                m.command_for('restore', self.tool, self.ipsw, hostile)

    def test_an_unknown_action_is_refused(self):
        with self.assertRaises(ValueError):
            m.command_for('obliterate', self.tool, self.ipsw, '0x1')

    def test_a_missing_tool_is_refused(self):
        with self.assertRaises(ValueError):
            m.command_for('restore', Path('/no/restorekit.exe'), self.ipsw, '0x1')

    def test_an_iphone_ipsw_never_reaches_the_command(self):
        phone = make_ipsw(self.folder.name, mac=False)
        with self.assertRaises(ValueError):
            m.command_for('restore', self.tool, phone, '0x1')


class TestTheVerdict(unittest.TestCase):
    def test_without_the_program_the_page_says_so(self):
        answer = m.verdict({'devices': []}, [], None)
        self.assertEqual(answer['state'], 'notool')
        self.assertIn('restorekit', answer['text'])

    def test_a_mac_in_dfu_names_its_ecid(self):
        answer = m.verdict(payload([MAC]), [], Path('/x/restorekit.exe'))
        self.assertEqual(answer['state'], 'dfu')
        self.assertIn('0xc60a812345678', answer['text'])

    def test_a_mac_in_another_mode_is_not_called_missing(self):
        mac = dict(MAC, mode='Recovery', mode_label='Recovery')
        answer = m.verdict(payload([mac]), [], Path('/x/restorekit.exe'))
        self.assertEqual(answer['state'], 'nomode')
        self.assertIn('Recovery', answer['text'])

    def test_a_device_windows_sees_without_a_driver_is_its_own_answer(self):
        usb = [{'pid': 0x1227, 'pid_hex': '0x1227', 'instance': 'USB\\VID_05AC&PID_1227\\A',
                'service': '', 'kind': 'dfu'}]
        answer = m.verdict({'devices': []}, usb, Path('/x/restorekit.exe'))
        self.assertEqual(answer['state'], 'nodriver')
        self.assertIn('setup-driver', answer['text'])

    def test_an_empty_bench_says_empty(self):
        answer = m.verdict({'devices': []}, [], Path('/x/restorekit.exe'))
        self.assertEqual(answer['state'], 'absent')

    def test_the_dongle_sentence_accompanies_every_empty_answer(self):
        for usb in ([], [{'pid': 0x1227, 'pid_hex': '0x1227', 'instance': 'x',
                          'service': '', 'kind': 'dfu'}]):
            answer = m.verdict({'devices': []}, usb, Path('/x/restorekit.exe'))
            self.assertIn('USB-PD', answer['hint'])


class FakeProc:
    def __init__(self, lines, code=0):
        self.stdout = io.BytesIO(b''.join(line.encode() + b'\n' for line in lines))
        self._code = code

    def wait(self):
        return self._code


class TestTheRun(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.tool = Path(self.folder.name) / 'restorekit.exe'
        self.tool.write_bytes(b'MZ')
        self.ipsw = make_ipsw(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def test_steps_are_read_from_the_stream_and_the_log_kept(self):
        lines = [json.dumps({'DeviceDetected': {'device': {'mode': 'Dfu', 'ecid': 1}}}),
                 json.dumps({'RestoreStep': {'step': 1, 'name': 'Sending FDR Trust', 'progress': 0.5}}),
                 'not json at all']
        seen = []
        result = m.run('revive', self.tool, self.ipsw, '0x1', self.folder.name,
                       spawn=lambda args, env: FakeProc(lines, 0),
                       on_step=lambda name, progress: seen.append(name))
        self.assertEqual(result['exit'], 0)
        self.assertEqual(result['step_count'], 2)
        self.assertEqual(result['last'], 'not json at all')
        self.assertEqual(seen, ['Sending FDR Trust'])
        self.assertTrue(Path(result['log']).is_file())
        self.assertIn('Sending FDR Trust', Path(result['log']).read_text())
        self.assertTrue(Path(result['summary']).is_file())

    def test_a_restore_without_the_second_press_never_starts(self):
        started = []
        with self.assertRaises(ValueError):
            m.run('restore', self.tool, self.ipsw, '0x1', self.folder.name,
                  spawn=lambda args, env: started.append(args) or FakeProc([], 0))
        self.assertEqual(started, [])

    def test_a_failed_run_still_reports_its_code_and_log(self):
        result = m.run('restore', self.tool, self.ipsw, '0x1', self.folder.name, confirmed=True,
                       spawn=lambda args, env: FakeProc(['{"RestoreStep": {"name": "Failed"}}'], 2))
        self.assertEqual(result['exit'], 2)
        self.assertEqual(result['last'], 'Failed')
        self.assertIn('2', Path(result['summary']).read_text())

    def test_the_command_handed_to_the_process_is_the_one_checked(self):
        captured = {}

        def spawn(args, env):
            captured['args'] = args
            return FakeProc([], 0)

        m.run('restore', self.tool, self.ipsw, '0x1', self.folder.name, spawn=spawn, confirmed=True)
        self.assertEqual(captured['args'], m.command_for('restore', self.tool, self.ipsw, '0x1'))

    def test_a_tagged_event_shape_is_read_too(self):
        name, fields = m._event('{"event": "RestoreStep", "name": "x", "progress": 1.0}')
        self.assertEqual((name, fields.get('name')), ('RestoreStep', 'x'))


class TestThePageState(unittest.TestCase):
    def test_without_the_program_no_command_is_run(self):
        with patch.object(m.c, 'DATA', Path('/nonexistent-a')), \
                patch.object(m.c, 'BASE', Path('/nonexistent-b')), \
                patch.object(m.shutil, 'which', return_value=None):
            answer = m.state('', read=lambda: [])
        self.assertFalse(answer['found'])
        self.assertEqual(answer['state'], 'notool')
        self.assertEqual(answer['macs'], [])


if __name__ == '__main__':
    unittest.main()
