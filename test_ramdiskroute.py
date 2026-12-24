"""The RAM disk route: the sequence it builds, the files it accepts, and every place it refuses.

These tests never touch a phone. What they prove is the part a phone cannot prove for us: that
the command sequence is the reference's sequence and changes with the chip, that a file is
judged by what it contains, and that a build stops at the first thing it cannot do instead of
producing a chain that would fail at bootx.
"""
import hashlib
import json
import plistlib
import tempfile
import unittest
import zipfile
from pathlib import Path

import hfsplus
import img4
import ramdiskroute as R
import udif

TICKET = img4._sequence(img4._ia5('IM4M'), img4._tlv(0x02, b'\x00'),
                        img4._tlv(0x31, b''), img4._tlv(0x04, b'signature'))

DFU_STATE = {'mode': 'dfu', 'pwned': False, 'cpid': '0x8010', 'product': 'iPhone9,3'}


def file_set(tmp, types=None, omit=()):
    """A bootchain on disk, each file an IMG4 of the type its key needs unless told otherwise."""
    types = dict(types or {})
    wanted = {'ibss': 'ibss', 'ibec': 'ibec', 'ramdisk': 'rdsk', 'devicetree': 'rdtr',
              'kernelcache': 'rkrn', 'trustcache': 'rtsc'}
    out = {}
    for key, fourcc in wanted.items():
        if key in omit:
            continue
        path = Path(tmp) / ('%s.img4' % key)
        path.write_bytes(img4.wrap(types.get(key, fourcc), ('body of %s' % key).encode()))
        out[key] = str(path)
    return out


class TestChip(unittest.TestCase):
    def test_the_eight_chips_of_the_route_are_open_from_a_computer(self):
        for cpid in ('0x8960', '0x7000', '0x7001', '0x8000', '0x8003', '0x8010', '0x8011', '0x8015'):
            self.assertTrue(R.chip(cpid)['ok'], cpid)

    def test_a5_and_a6_are_refused_with_the_board_as_the_reason(self):
        for cpid in ('0x8940', '0x8942', '0x8945', '0x8950', '0x8955'):
            answer = R.chip(cpid)
            self.assertFalse(answer['ok'])
            self.assertEqual(answer['state'], 'board')
            self.assertIn('плату', answer['message'])

    def test_a12_and_later_are_refused_as_a_separate_decision(self):
        answer = R.chip('0x8020')
        self.assertEqual(answer['state'], 'board')
        self.assertIn('A12', answer['message'])
        self.assertIn('RP2350', answer['message'])

    def test_an_unknown_cpid_is_unknown_and_not_guessed(self):
        answer = R.chip('0x1234')
        self.assertFalse(answer['ok'])
        self.assertEqual(answer['state'], 'unknown')


class TestPlan(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.files = file_set(self.tmp.name)

    def test_a10_gets_the_go_step_and_a9_does_not(self):
        ten = R.plan(dict(DFU_STATE), self.files)
        nine = R.plan(dict(DFU_STATE, cpid='0x8000'), self.files)
        self.assertTrue(ten['ok'], ten)
        self.assertTrue(nine['ok'], nine)
        self.assertIn(['-c', 'go'], [s['args'] for s in ten['steps']])
        self.assertNotIn(['-c', 'go'], [s['args'] for s in nine['steps']])

    def test_the_sequence_is_the_reference_sequence_in_order(self):
        plan = R.plan(dict(DFU_STATE), self.files)
        commands = [s['args'][1] for s in plan['steps'] if s['kind'] == 'command']
        self.assertEqual(commands, ['go', 'ramdisk', 'devicetree', 'firmware', 'bootx'])
        sent = [Path(s['args'][1]).stem for s in plan['steps'] if s['kind'] == 'send']
        self.assertEqual(sent, ['ibss', 'ibec', 'ramdisk', 'devicetree', 'trustcache', 'kernelcache'])

    def test_the_pwn_is_the_first_thing_that_runs_and_the_reading_comes_between(self):
        plan = R.plan(dict(DFU_STATE), self.files)
        kinds = [s['kind'] for s in plan['steps'][:3]]
        self.assertEqual(kinds, ['pwn', 'pwn', 'check'])
        self.assertEqual(plan['steps'][0]['args'], ['pwn'])
        self.assertEqual(plan['steps'][1]['args'], ['reset'])

    def test_a_phone_that_is_not_in_dfu_is_refused_with_the_mode_it_is_in(self):
        for mode in ('recovery', 'booted', 'absent', 'unknown'):
            plan = R.plan(dict(DFU_STATE, mode=mode), self.files)
            self.assertFalse(plan['ok'], mode)
            self.assertEqual(plan['reason'], 'mode')

    def test_a_missing_component_is_named_before_anything_runs(self):
        files = file_set(self.tmp.name, omit=('kernelcache',))
        plan = R.plan(dict(DFU_STATE), files)
        self.assertFalse(plan['ok'])
        self.assertEqual(plan['missing'], ['kernelcache'])

    def test_a_file_that_is_not_the_type_its_name_says_is_refused_by_its_real_type(self):
        files = file_set(self.tmp.name, types={'ibec': 'ibss'})
        plan = R.plan(dict(DFU_STATE), files)
        self.assertFalse(plan['ok'])
        self.assertIn('ibss', plan['message'])
        self.assertIn('ibec', plan['message'])

    def test_a_raw_file_is_refused_rather_than_sent(self):
        path = Path(self.tmp.name) / 'raw.img4'
        path.write_bytes(b'not an img4 at all')
        files = file_set(self.tmp.name)
        files['devicetree'] = str(path)
        plan = R.plan(dict(DFU_STATE), files)
        self.assertFalse(plan['ok'])
        self.assertEqual(plan['problems'][0]['reason'], 'no-type')

    def test_the_trust_cache_step_disappears_when_there_is_no_trust_cache(self):
        files = file_set(self.tmp.name, omit=('trustcache',))
        plan = R.plan(dict(DFU_STATE), files)
        self.assertTrue(plan['ok'], plan)
        self.assertNotIn('firmware', [s['args'][1] for s in plan['steps'] if s['kind'] == 'command'])

    def test_a_chip_outside_the_route_gets_no_sequence_at_all(self):
        plan = R.plan(dict(DFU_STATE, cpid='0x8020'), self.files)
        self.assertFalse(plan['ok'])
        self.assertEqual(plan['reason'], 'chip')


class TestConditions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.files = file_set(self.tmp.name)

    def test_every_chip_carries_the_data_loss_record(self):
        for cpid in ('0x8960', '0x8000', '0x8015'):
            self.assertTrue(R.conditions(cpid))

    def test_a10_and_a11_carry_the_pongo_condition_and_a11_also_the_passcode(self):
        ten = ' '.join(R.conditions('0x8010'))
        eleven = ' '.join(R.conditions('0x8015'))
        self.assertIn('Pongo', ten)
        self.assertNotIn('пароль', ten)
        self.assertIn('Pongo', eleven)
        self.assertIn('пароль', eleven)

    def test_a_run_without_the_conditions_accepted_does_not_start(self):
        plan = R.plan(dict(DFU_STATE), self.files)
        result = R.run(R.FakeTransport(answers={'irecovery': 'PWND:[checkm8]'}), plan,
                       sleeper=lambda seconds: None)
        self.assertFalse(result['ok'])
        self.assertEqual(result['step'], 0)

    def test_the_same_run_goes_ahead_once_the_conditions_are_accepted(self):
        plan = R.plan(dict(DFU_STATE), self.files, acknowledged=True)
        result = R.run(R.FakeTransport(answers={'irecovery': 'PWND:[checkm8]'}), plan,
                       sleeper=lambda seconds: None)
        self.assertTrue(result['ok'], result)


class TestRun(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.files = file_set(self.tmp.name)
        self.plan = R.plan(dict(DFU_STATE), self.files, acknowledged=True)

    def test_every_step_runs_in_order_and_the_calls_are_the_plan(self):
        transport = R.FakeTransport(answers={'irecovery': 'PWND:[checkm8]'})
        result = R.run(transport, self.plan, sleeper=lambda seconds: None)
        self.assertTrue(result['ok'], result)
        expected = [(s['tool'], s['args']) for s in self.plan['steps'] if s['kind'] != 'wait']
        self.assertEqual(transport.calls, expected)

    def test_a_phone_that_does_not_announce_itself_open_stops_the_run(self):
        transport = R.FakeTransport(answers={'irecovery': 'MODE: DFU'})
        result = R.run(transport, self.plan, sleeper=lambda seconds: None)
        self.assertFalse(result['ok'])
        self.assertEqual(result['step'], 3)
        self.assertEqual(len(transport.calls), 3)

    def test_a_failing_tool_stops_at_its_step_and_names_it(self):
        transport = R.FakeTransport(answers={'irecovery': 'PWND:[checkm8]'}, fail=5)
        result = R.run(transport, self.plan, sleeper=lambda seconds: None)
        self.assertFalse(result['ok'])
        self.assertEqual(result['step'], 6)
        self.assertIn('6', result['message'])

    def test_the_wait_after_ibss_is_a_wait_and_not_a_call(self):
        transport = R.FakeTransport(answers={'irecovery': 'PWND:[checkm8]'})
        waited = []
        R.run(transport, self.plan, sleeper=waited.append)
        self.assertEqual(waited, [2])


PATHS = {'ibss': 'Firmware/dfu/iBSS.d10.RELEASE.im4p',
         'ibec': 'Firmware/dfu/iBEC.d10.RELEASE.im4p',
         'devicetree': 'Firmware/all_flash/DeviceTree.d10ap.im4p',
         'kernelcache': 'kernelcache.release.iphone9',
         'ramdisk': '038-12345-001.dmg'}


def manifest(product='iPhone9,3', chip=0x8010, build='14A1', files=None, paths=None):
    files = files or {}
    paths = dict(PATHS, **(paths or {}))
    entry = {}
    for key, name, _fourcc in R.COMPONENTS:
        if name == 'RestoreTrustCache':
            continue
        path = paths[key]
        entry[name] = {'Info': {'Path': path}}
        if path in files:
            entry[name]['Digest'] = {'sha1': hashlib.sha1(files[path]).hexdigest()}
    return {'ProductBuildVersion': build, 'BuildIdentities': [
        {'ProductType': product, 'ApChipID': chip, 'ApBoardID': 0x0a, 'BuildNumber': build,
         'ProductVersion': '14.0', 'Manifest': entry}]}


class TestIdentityAndComponents(unittest.TestCase):
    def test_the_identity_for_the_product_type_is_the_one_used(self):
        two = {'BuildIdentities': [
            {'ProductType': 'iPhone9,1', 'ApChipID': 0x8010, 'Manifest': {}},
            {'ProductType': 'iPhone9,3', 'ApChipID': 0x8010, 'Manifest': {}}]}
        picked = R.identity(two, 'iPhone9,3')
        self.assertTrue(picked['ok'])
        self.assertEqual(picked['product_type'], 'iPhone9,3')

    def test_an_ipsw_for_another_chip_is_refused_by_the_chip_it_carries(self):
        picked = R.identity(manifest(), 'iPhone9,3', '0x8015')
        self.assertFalse(picked['ok'])
        self.assertEqual(picked['reason'], 'chip-mismatch')

    def test_the_six_paths_come_out_of_the_manifest_and_the_trust_cache_is_derived(self):
        comps = R.components(manifest(), 'iPhone9,3', '0x8010')
        self.assertTrue(comps['ok'])
        self.assertEqual(comps['components']['ibss']['path'], PATHS['ibss'])
        self.assertEqual(comps['components']['trustcache']['path'],
                         PATHS['ramdisk'] + '.trustcache')
        self.assertEqual(comps['components']['ramdisk']['fourcc'], 'rdsk')


class TestExtractAndPatch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_a_member_whose_hash_does_not_match_is_not_written(self):
        comps = {'ibss': {'path': 'Firmware/iBSS.im4p', 'digest_kind': 'sha1', 'digest': '00' * 20}}
        ipsw = Path(self.tmp.name) / 'x.ipsw'
        with zipfile.ZipFile(ipsw, 'w') as archive:
            archive.writestr('Firmware/iBSS.im4p', b'bytes')
        out = Path(self.tmp.name) / 'work'
        result = R.extract(ipsw, comps, out)
        self.assertEqual(result['files']['ibss']['reason'], 'digest-mismatch')
        self.assertFalse((out / 'iBSS.im4p').exists())

    def test_a_patch_that_lands_the_declared_number_of_times_is_applied(self):
        data = b'AAA' + b'XXXX' + b'BBB'
        result = R.apply_patches(data, [{'name': 'sigcheck', 'find': b'XXXX'.hex(),
                                         'replace': b'YYYY'.hex(), 'count': 1}])
        self.assertTrue(result['ok'])
        self.assertEqual(result['data'], b'AAAYYYYBBB')

    def test_a_patch_that_is_not_there_refuses_the_whole_set(self):
        result = R.apply_patches(b'AAA', [{'name': 'sigcheck', 'find': b'ZZZZ'.hex(),
                                           'replace': b'YYYY'.hex()}])
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason'], 'find-count')
        self.assertEqual(result['patch'], 'sigcheck')

    def test_a_patch_that_appears_twice_when_it_declared_once_refuses(self):
        result = R.apply_patches(b'XX..XX', [{'name': 'one', 'find': b'XX'.hex(),
                                              'replace': b'YY'.hex(), 'count': 1}])
        self.assertFalse(result['ok'])
        self.assertEqual(result['found'], 2)

    def test_a_patch_that_changes_the_length_is_refused(self):
        result = R.apply_patches(b'XX', [{'name': 'grow', 'find': b'XX'.hex(),
                                          'replace': b'YYYY'.hex()}])
        self.assertEqual(result['reason'], 'length')


class TestTicket(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_a_bare_im4m_file_is_the_manifest(self):
        path = Path(self.tmp.name) / 'ticket.im4m'
        path.write_bytes(TICKET)
        result = R.ticket_manifest(path)
        self.assertTrue(result['ok'])
        self.assertEqual(result['manifest'], TICKET)

    def test_a_shsh_plist_is_read_for_its_ticket(self):
        path = Path(self.tmp.name) / 'x.shsh'
        path.write_bytes(plistlib.dumps({'ApImg4Ticket': TICKET}))
        self.assertTrue(R.ticket_manifest(path)['ok'])

    def test_a_plist_without_a_ticket_is_refused_rather_than_used(self):
        path = Path(self.tmp.name) / 'x.shsh'
        path.write_bytes(plistlib.dumps({'BBTicket': b'x'}))
        self.assertEqual(R.ticket_manifest(path)['reason'], 'no-ticket-in-plist')


class TestBuild(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def _ipsw(self, payloads):
        members = {PATHS['ibss']: img4.wrap('ibss', payloads['ibss']),
                   PATHS['ibec']: img4.wrap('ibec', payloads['ibec']),
                   PATHS['devicetree']: img4.wrap('dtre', b'DT'),
                   PATHS['kernelcache']: img4.wrap('krnl', payloads['kernelcache']),
                   PATHS['ramdisk']: b'koly' + b'\x00' * 60}
        path = self.root / 'iPhone9,3_14.0.ipsw'
        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr('BuildManifest.plist', plistlib.dumps(manifest(files=members)))
            for name, data in members.items():
                archive.writestr(name, data)
        return path

    def _transport(self, missing=()):
        def effect(tool, args):
            if tool == 'gaster' and args and args[0] == 'decrypt':
                Path(args[2]).write_bytes(b'HEAD' + b'DECRYPTED' + b'TAIL')
        return R.FakeTransport(answers={'irecovery': 'PWND:[checkm8]'}, effect=effect,
                               missing=missing)

    def test_a_build_produces_six_envelopes_of_the_right_types_and_a_manifest(self):
        ipsw = self._ipsw({'ibss': b'HEADXTAIL', 'ibec': b'HEADXTAIL', 'kernelcache': b'HEADDECRYPTEDTAIL'})
        patches = self.root / 'patches'
        patches.mkdir()
        (patches / 't8010-14A1.json').write_text(json.dumps({
            'ibss': [{'name': 'skip-sigcheck', 'find': b'DECRYPTED'.hex(),
                      'replace': b'PATCHED!!'.hex()}],
            'ibec': [{'name': 'skip-sigcheck', 'find': b'DECRYPTED'.hex(),
                      'replace': b'PATCHED!!'.hex()}],
            'kernelcache': [{'name': 'amfi', 'find': b'DECRYPTED'.hex(),
                             'replace': b'KERNELPWN'.hex()}]}))
        ticket = self.root / 'ticket.im4m'
        ticket.write_bytes(TICKET)
        result = R.build(ipsw, self.root / 'out', product_type='iPhone9,3', cpid='0x8010',
                         ticket=ticket, transport=self._transport(), patch_dir=patches)
        self.assertTrue(result['ok'], result)
        for key, fourcc in (('ibss', 'ibss'), ('ibec', 'ibec'), ('devicetree', 'rdtr'),
                            ('kernelcache', 'rkrn'), ('ramdisk', 'rdsk')):
            data = (self.root / 'out' / ('%s.img4' % key)).read_bytes()
            info = img4.read(data)
            self.assertEqual(info['type'], fourcc, key)
            self.assertEqual(info['manifest'], TICKET, key)
        self.assertTrue((self.root / 'out' / 'bootchain.json').is_file())
        self.assertEqual(result['bootchain']['patched']['ibss'], 'patch-set')

    def test_without_a_patcher_the_build_stops_and_says_which_step(self):
        ipsw = self._ipsw({'ibss': b'HEADXTAIL', 'ibec': b'HEADXTAIL', 'kernelcache': b'HEADDECRYPTEDTAIL'})
        ticket = self.root / 'ticket.im4m'
        ticket.write_bytes(TICKET)
        result = R.build(ipsw, self.root / 'out', product_type='iPhone9,3', cpid='0x8010',
                         ticket=ticket,
                         transport=self._transport(missing=('iBoot64Patcher', 'KPlooshFinder')))
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason'], 'no-patcher')
        self.assertEqual(result['component'], 'ibss')

    def test_without_a_phone_the_build_refuses_before_decrypting_anything(self):
        ipsw = self._ipsw({'ibss': b'HEADXTAIL', 'ibec': b'HEADXTAIL', 'kernelcache': b'HEADDECRYPTEDTAIL'})
        ticket = self.root / 'ticket.im4m'
        ticket.write_bytes(TICKET)
        result = R.build(ipsw, self.root / 'out', product_type='iPhone9,3', cpid='0x8010',
                         ticket=ticket, transport=None)
        self.assertEqual(result['reason'], 'needs-device')

    def test_without_a_ticket_the_build_refuses_before_the_phone_is_asked(self):
        ipsw = self._ipsw({'ibss': b'HEADXTAIL', 'ibec': b'HEADXTAIL', 'kernelcache': b'HEADDECRYPTEDTAIL'})
        result = R.build(ipsw, self.root / 'out', product_type='iPhone9,3', cpid='0x8010',
                         transport=self._transport())
        self.assertEqual(result['reason'], 'ticket')


class TestFilesIn(unittest.TestCase):
    def test_a_folder_is_read_by_the_type_each_file_declares(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'weird-name.bin').write_bytes(img4.wrap('ibss', b'i'))
            (Path(tmp) / 'iBEC.img4').write_bytes(img4.wrap('ibec', b'c'))
            (Path(tmp) / 'notes.txt').write_text('not an image')
            found = R.files_in(tmp)
            self.assertEqual(sorted(found), ['ibec', 'ibss'])
            self.assertTrue(found['ibss'].endswith('weird-name.bin'))

    def test_a_folder_that_is_not_there_gives_nothing_rather_than_an_error(self):
        self.assertEqual(R.files_in('/nowhere/at/all'), {})


class TestRamdisk(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def _base(self):
        """A stand-in for the restore ramdisk: a small volume with a system file in it."""
        image = hfsplus.build({'usr/lib/dyld': b'DYLD' * 100, 'sbin/launchd': b'L' * 40},
                              size=2 * 1024 * 1024, label='base')
        path = self.root / 'RestoreRamDisk.dmg'
        path.write_bytes(udif.write(image))
        return path

    def test_the_payload_is_added_and_the_base_files_are_carried(self):
        result = R.ramdisk({'usr/local/bin/mytool': b'#!/bin/sh\necho hi\n'},
                           base=self._base(), size=4 * 1024 * 1024)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['carried'], 2)
        self.assertEqual(result['merged'], 1)
        volume = hfsplus.read(udif.read(result['dmg']))
        self.assertEqual(volume['entries']['usr/local/bin/mytool']['data'], b'#!/bin/sh\necho hi\n')
        self.assertEqual(volume['entries']['usr/lib/dyld']['data'], b'DYLD' * 100)

    def test_a_payload_on_its_own_is_a_file_system_but_says_it_is_not_bootable(self):
        result = R.ramdisk({'tool': b'x'}, size=4096 * 64)
        self.assertTrue(result['ok'])
        self.assertEqual(result['carried'], 0)
        self.assertIn('полезная нагрузка', result['notes'][0])

    def test_a_base_that_is_not_hfs_is_refused_as_the_apfs_case(self):
        path = self.root / 'ramdisk.dmg'
        path.write_bytes(b'\x00' * 8192)
        result = R.ramdisk({'tool': b'x'}, base=path)
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason'], 'apfs')

    def test_a_ticket_wraps_the_image_as_an_rdsk_envelope(self):
        ticket = self.root / 'ticket.im4m'
        ticket.write_bytes(TICKET)
        result = R.ramdisk({'tool': b'x'}, size=4096 * 64, ticket=ticket)
        self.assertTrue(result['ok'], result)
        info = img4.read(result['img4'])
        self.assertEqual(info['type'], 'rdsk')
        self.assertEqual(info['manifest'], TICKET)
        self.assertEqual(info['payload'], result['dmg'])

    def test_the_files_are_written_with_their_hashes(self):
        result = R.ramdisk({'tool': b'x'}, size=4096 * 64)
        saved = R.write_ramdisk(self.root / 'out', result)
        self.assertTrue(saved['ok'])
        for key in ('image', 'dmg'):
            path = Path(saved['files'][key]['path'])
            self.assertTrue(path.is_file())
            self.assertEqual(saved['files'][key]['sha256'],
                             hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertTrue((self.root / 'out' / 'ramdisk.json').is_file())


if __name__ == '__main__':
    unittest.main()
