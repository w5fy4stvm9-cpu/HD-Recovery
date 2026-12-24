"""Check the HFS+ writer and the DMG writer against an independent reader.

Not part of the test suite: 7-Zip is not a dependency of the application. The point is that a
program we did not write opens what we produce, lists the same tree and extracts the same bytes.

    python tools/verify_hfsplus.py

It writes into a temporary directory, needs `7z` on the path, and prints what each step found.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import hfsplus  # noqa: E402
import udif  # noqa: E402

TREE = {'usr/bin/hello': b'hello world\n',
        'usr/lib/libx.dylib': b'X' * 9000,
        'sbin/launchd': b'L' * 100,
        'etc/link': {'link': '/usr/bin/hello'},
        'etc/empty': b''}


def seven_zip(*args):
    return subprocess.run(['7z'] + list(args), capture_output=True, text=True)


def main():
    if not shutil.which('7z'):
        print('7z is not on the path: nothing to check against')
        return 2
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        image = hfsplus.build(TREE, size=8 * 1024 * 1024, label='ramdisk')
        (tmp / 'volume.hfs').write_bytes(image)
        listed = seven_zip('l', str(tmp / 'volume.hfs'))
        ok = listed.returncode == 0 and 'Headers Error' not in listed.stdout
        print('7z opens the volume: %s' % ok)
        for name in ('usr/bin/hello', 'usr/lib/libx.dylib', 'etc/link', 'etc/empty'):
            print('   %-22s listed: %s' % (name, name in listed.stdout))
        assert ok, listed.stdout[-2000:]

        dmg = udif.write(image)
        (tmp / 'ramdisk.dmg').write_bytes(dmg)
        listed = seven_zip('l', str(tmp / 'ramdisk.dmg'))
        print('7z opens the image: %s' % (listed.returncode == 0))
        assert listed.returncode == 0, listed.stdout[-2000:] + listed.stderr[-2000:]

        out = tmp / 'x'
        out.mkdir()
        extracted = seven_zip('x', '-y', '-o' + str(out), str(tmp / 'ramdisk.dmg'))
        assert extracted.returncode == 0, extracted.stderr[-2000:]
        for path, spec in TREE.items():
            wanted = spec if isinstance(spec, bytes) else spec['link'].encode()
            found = list(out.rglob(Path(path).name))
            got = found[0].read_bytes() if found else None
            print('   %-22s extracted: %s' % (path, got == wanted))
            assert got == wanted, (path, got)
        print('OK: an independent reader agrees with both writers')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
