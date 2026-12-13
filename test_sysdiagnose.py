import io, json, tarfile, tempfile, unittest, zipfile
from pathlib import Path
import extensions as x

PANIC = (json.dumps({'bug_type': '210', 'os_version': 'iPhone OS 15.5 (19F77)'}) + '\n'
         + json.dumps({'product': 'iPhone13,2', 'build': '19F77',
                       'panicString': 'userspace watchdog timeout: no successful checkins from thermalmonitord'}))

ROOT = 'sysdiagnose_2026.12.13_20-40-11'
BUG = ROOT + '/logs/Apple/Bug Type/'
MEMBERS = [
    (BUG + 'panic-full-2026-12-13-041500.ips', PANIC, 1_800_000_000),
    (BUG + 'panic-base-2026-12-12-220000.ips', PANIC, 1_799_000_000),
    (ROOT + '/logs/Other/panic-full-2026-12-01-010101.ips', PANIC, 1_798_000_000),
    (BUG + 'some-other.txt', 'nothing to do with a panic', 1_800_000_500),
]


def tarball(directory, members=MEMBERS):
    path = Path(directory) / 'sysdiagnose.tar.gz'
    with tarfile.open(path, 'w:gz') as tar:
        for name, text, mtime in members:
            data = text.encode('utf-8')
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mtime = mtime
            tar.addfile(info, io.BytesIO(data))
    return path


def zipball(directory, members=MEMBERS):
    path = Path(directory) / 'sysdiagnose.zip'
    with zipfile.ZipFile(path, 'w') as z:
        for name, text, mtime in members:
            z.writestr(name, text)
    return path


class TestSysdiagnose(unittest.TestCase):
    def test_the_bug_type_report_wins_over_an_older_one_elsewhere(self):
        with tempfile.TemporaryDirectory() as d:
            info = x.sysdiagnose_panic(tarball(d))
            self.assertEqual(info['member'], 'logs/Apple/Bug Type/panic-full-2026-12-13-041500.ips')
            self.assertEqual(info['folder'], 'logs/Apple/Bug Type')
            self.assertEqual(info['others'], 2)
            self.assertIn(b'thermalmonitord', info['data'])
            self.assertNotIn(ROOT, info['member'])

    def test_the_newest_report_wins_inside_the_bug_type_folder(self):
        rows = [(name, mtime) for name, _, mtime in MEMBERS]
        self.assertEqual(x.pick_panic_member(rows)[0], BUG + 'panic-full-2026-12-13-041500.ips')
        # Reverse the times and the other Bug Type report becomes the one that is read.
        flipped = [(name, -mtime) for name, _, mtime in MEMBERS]
        self.assertEqual(x.pick_panic_member(flipped)[0], BUG + 'panic-base-2026-12-12-220000.ips')

    def test_a_zip_is_read_the_same_way_as_a_tar(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(x.sysdiagnose_panic(zipball(d))['member'],
                             'logs/Apple/Bug Type/panic-full-2026-12-13-041500.ips')

    def test_an_archive_with_no_panic_is_refused_by_name(self):
        with tempfile.TemporaryDirectory() as d:
            only = [(ROOT + '/logs/Apple/Bug Type/some-other.txt', 'x', 1)]
            with self.assertRaises(ValueError) as error:
                x.sysdiagnose_panic(tarball(d, only))
            self.assertIn('panic', str(error.exception))

    def test_a_plain_file_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'panic-full.ips'
            p.write_text(PANIC, encoding='utf-8')
            with self.assertRaises(ValueError):
                x.sysdiagnose_panic(p)


if __name__ == '__main__':
    unittest.main(verbosity=2)
