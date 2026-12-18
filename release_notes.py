"""Compose the release notes for one version, or refuse to.

The notes used to be a literal block inside build.yml, which is how 1.13.0 shipped
with the previous version's text: nothing failed when it went stale. They are now
composed from three parts, and each part is checked:

  * the fixed preamble, which is the same sentence every release,
  * the English bullets, taken from CHANGELOG.md for this exact version, so a
    version with no changelog entry cannot produce notes at all,
  * the Arabic block from release-notes.ar.md, which must carry {version} so that
    someone has to look at it for every release.

Nothing here talks to the network and nothing is guessed: a missing changelog
entry, a section with fewer than two bullets, or an Arabic file without the
placeholder is an error, not a shorter notes file.
"""

import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent

PREAMBLE = (
    "Windows 10/11 64-bit. Run HDRecovery_Setup.exe to install, or use HDRecovery.exe "
    "as a portable build. SHA256SUMS.txt is signed: verify it with "
    "minisign -Vm SHA256SUMS.txt -p hd-recovery.pub."
)


class NotesError(Exception):
    pass


def changelog_section(text, version):
    """The bullets of one version's entry, or an error naming what is missing."""
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        if re.fullmatch(r'##\s+' + re.escape(version) + r'\s+-\s+.*', line.strip()):
            start = index + 1
            break
    if start is None:
        raise NotesError('CHANGELOG.md has no entry for ' + version)
    body = []
    for line in lines[start:]:
        if line.startswith('## '):
            break
        body.append(line)
    # The changelog wraps its bullets, so a bullet runs until the next one starts.
    bullets, current = [], None
    for line in body:
        stripped = line.strip()
        if stripped.startswith('- '):
            if current:
                bullets.append(' '.join(current))
            current = [stripped]
        elif stripped and current:
            current.append(stripped)
    if current:
        bullets.append(' '.join(current))
    if len(bullets) < 2:
        raise NotesError('the changelog entry for ' + version + ' has fewer than two bullets')
    return bullets


def arabic_block(text, version):
    """The Arabic part, which must carry the version so it cannot be reused silently."""
    if '{version}' not in text:
        raise NotesError('release-notes.ar.md has no {version} placeholder')
    filled = text.replace('{version}', version).strip()
    if version not in filled:
        raise NotesError('the Arabic notes do not name ' + version)
    return filled


def compose(version, changelog_text, arabic_text):
    bullets = changelog_section(changelog_text, version)
    return '\n\n'.join([
        'HD Recovery ' + version,
        PREAMBLE,
        '\n'.join(bullets),
        arabic_block(arabic_text, version),
        'Hamedo dev · حميدو ديف',
    ]) + '\n'


def main(argv):
    if len(argv) != 4:
        print('usage: release_notes.py VERSION CHANGELOG.md OUT.md', file=sys.stderr)
        return 2
    version, changelog_path, out_path = argv[1], Path(argv[2]), Path(argv[3])
    arabic_path = BASE / 'release-notes.ar.md'
    try:
        notes = compose(version,
                        changelog_path.read_text(encoding='utf-8'),
                        arabic_path.read_text(encoding='utf-8'))
    except NotesError as exc:
        print('release notes: ' + str(exc), file=sys.stderr)
        return 1
    out_path.write_text(notes, encoding='utf-8')
    print('release notes for ' + version + ': ' + str(len(notes.splitlines())) + ' lines')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
