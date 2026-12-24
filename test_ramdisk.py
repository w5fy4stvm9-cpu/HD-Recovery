"""The ramdisk parser: what an IPSW says, and how it fails when it says nothing usable."""
import hashlib
import plistlib
import tempfile
import unittest
import zipfile
from pathlib import Path

import ramdisk

RAM = b'koly' + b'\x00' * 200


def manifest(path='038-12345-001.dmg', digest=True, product='iPhone14,2', entry='RestoreRamDisk'):
    node = {'Info': {'Path': path}}
    if digest:
        node['Digest'] = {'sha1': hashlib.sha1(RAM).hexdigest()}
    return {'BuildIdentities': [{'ProductType': product, 'Manifest': {entry: node}}]}


def ipsw(tmp, files):
    path = Path(tmp) / 'test.ipsw'
    with zipfile.ZipFile(path, 'w') as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return path


class TestCapabilities(unittest.TestCase):
    def test_every_row_carries_a_source_and_the_unknown_family_is_marked(self):
        rows = ramdisk.capabilities()
        self.assertEqual([row['family'] for row in rows],
                         ['A7 – A11', 'A5 / A6', 'A12 / A13', 'A14 и новее'])
        self.assertTrue(all(row['source'] for row in rows))
        self.assertEqual(rows[0]['state'], 'planned')
        self.assertEqual(rows[1]['state'], 'blocked')
        self.assertEqual(rows[2]['state'], 'blocked')
        self.assertEqual(rows[3]['state'], 'unknown')


class TestFind(unittest.TestCase):
    def test_the_restore_ramdisk_is_found_with_its_path_and_digest(self):
        found = ramdisk.find_ramdisk(manifest())
        self.assertTrue(found['ok'])
        self.assertEqual(found['key'], 'RestoreRamDisk')
        self.assertEqual(found['path'], '038-12345-001.dmg')
        self.assertEqual(found['digest_kind'], 'sha1')

    def test_a_manifest_without_a_ramdisk_entry_says_what_it_does_have(self):
        found = ramdisk.find_ramdisk({'BuildIdentities': [{'Manifest': {'RestoreRamDiskX': {}}}]})
        self.assertFalse(found['ok'])
        self.assertEqual(found['reason'], 'no-ramdisk')

    def test_the_identity_for_the_product_type_is_the_one_read(self):
        two = {'BuildIdentities': [
            {'ProductType': 'iPhone14,2', 'Manifest': {'RestoreRamDisk': {'Info': {'Path': 'a.dmg'}}}},
            {'ProductType': 'iPhone15,3', 'Manifest': {'RestoreRamDisk': {'Info': {'Path': 'b.dmg'}}}}]}
        self.assertEqual(ramdisk.find_ramdisk(two, 'iPhone15,3')['path'], 'b.dmg')


class TestExtract(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name) / 'out'

    def test_a_good_ipsw_gives_the_file_and_the_hash_it_checked(self):
        path = ipsw(self.tmp.name, {'BuildManifest.plist': plistlib.dumps(manifest()),
                                    '038-12345-001.dmg': RAM})
        result = ramdisk.extract(path, self.out)
        self.assertTrue(result['ok'])
        self.assertEqual(Path(result['path']).read_bytes(), RAM)
        self.assertTrue(result['checked'])
        self.assertEqual(result['bytes'], len(RAM))

    def test_a_file_that_is_not_a_zip_is_named_as_such(self):
        bad = Path(self.tmp.name) / 'x.ipsw'
        bad.write_bytes(b'not a zip at all')
        result = ramdisk.extract(bad, self.out)
        self.assertFalse(result['ok'])
        self.assertEqual(result['reason'], 'not-a-zip')

    def test_an_archive_without_a_manifest_says_so(self):
        path = ipsw(self.tmp.name, {'System.dmg': b'x'})
        self.assertEqual(ramdisk.extract(path, self.out)['reason'], 'no-manifest')

    def test_a_manifest_that_names_a_missing_file_does_not_half_extract(self):
        path = ipsw(self.tmp.name, {'BuildManifest.plist': plistlib.dumps(manifest())})
        result = ramdisk.extract(path, self.out)
        self.assertEqual(result['reason'], 'entry-missing')
        self.assertFalse((self.out / '038-12345-001.dmg').exists())

    def test_a_hash_that_does_not_match_leaves_nothing_behind(self):
        wrong = manifest()
        wrong['BuildIdentities'][0]['Manifest']['RestoreRamDisk']['Digest']['sha1'] = '00' * 20
        path = ipsw(self.tmp.name, {'BuildManifest.plist': plistlib.dumps(wrong),
                                    '038-12345-001.dmg': RAM})
        result = ramdisk.extract(path, self.out)
        self.assertEqual(result['reason'], 'digest-mismatch')
        self.assertEqual(sorted(p.name for p in self.out.glob('*')) if self.out.exists() else [], [])

    def test_a_manifest_without_a_hash_extracts_and_says_it_could_not_check(self):
        path = ipsw(self.tmp.name, {'BuildManifest.plist': plistlib.dumps(manifest(digest=False)),
                                    '038-12345-001.dmg': RAM})
        result = ramdisk.extract(path, self.out)
        self.assertTrue(result['ok'])
        self.assertFalse(result['checked'])
        self.assertIn('нечем', result['message'])


class TestReportSection(unittest.TestCase):
    def test_the_section_carries_the_rows_and_refuses_to_answer_without_a_reading(self):
        section = ramdisk.section(None)
        self.assertEqual(section['answer'], 'not-read')
        self.assertEqual(len(section['rows']), 4)
        self.assertTrue(section['sources'])

    def test_a_device_in_the_bootloader_and_an_absent_one_read_differently(self):
        self.assertEqual(ramdisk.section(None)['head'], 'Boot RAM disk')
        self.assertEqual(ramdisk.section({'mode': 'dfu'})['answer'], 'device-in-bootloader')
        self.assertEqual(ramdisk.section({'mode': 'absent'})['answer'], 'no-device')


if __name__ == '__main__':
    unittest.main()
