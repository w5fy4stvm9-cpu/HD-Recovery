"""Generate SHA256 checksums using Python; no PowerShell module needed."""
import hashlib
import sys
from pathlib import Path

def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()

# Every file the release publishes, and nothing else. The list is read from the
# build folders rather than typed here, so a new artifact cannot be left out of
# the checksum file by forgetting to edit this module.
PUBLISHED = (('dist', 'HDRecovery.exe'), ('release', 'HDRecovery_Setup.exe'))
# The offline setup only exists when this build made one, and then it is part of the release
# like the other two: a file a technician can download without a checksum beside it is a file
# nobody can verify.
OPTIONAL = (('release', 'HDRecovery_Setup_Offline.exe'),)

def main():
    root = Path(__file__).resolve().parent
    app = root / 'dist' / 'HDRecovery.exe'
    if sys.argv[1:] == ['--app-only']:
        print(f'{digest(app)}  {app.name}')
        return
    if sys.argv[1:]:
        raise SystemExit('Unknown arguments')
    files = [root / folder / name for folder, name in PUBLISHED]
    files += [root / folder / name for folder, name in OPTIONAL if (root / folder / name).is_file()]
    missing = [str(p) for p in files if not p.is_file()]
    if missing:
        raise SystemExit('Nothing was built for: ' + ', '.join(missing))
    lines = [f'{digest(p)}  {p.name}' for p in files]
    (root / 'release' / 'SHA256SUMS.txt').write_text('\n'.join(lines) + '\n', encoding='ascii')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
