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

def main():
    root = Path(__file__).resolve().parent
    app = root / 'dist' / 'HDRecovery.exe'
    setup = root / 'release' / 'HDRecovery_Setup.exe'
    if sys.argv[1:] == ['--app-only']:
        print(f'{digest(app)}  {app.name}')
        return
    if sys.argv[1:]:
        raise SystemExit('Unknown arguments')
    # Only the distributed installer is listed in the public release checksum file.
    line = f'{digest(setup)}  {setup.name}'
    (root / 'release' / 'SHA256SUMS.txt').write_text(line + '\n', encoding='ascii')
    print(line)

if __name__ == '__main__':
    main()
