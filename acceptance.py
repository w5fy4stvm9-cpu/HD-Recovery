"""The half of the Windows acceptance checklist that a machine can answer.

The checklist in WINDOWS_VALIDATION.md has nineteen items. Some of them can be
checked here, against the built release folder, and are checked on every build so
that a release cannot ship without them. The rest need a person and a phone, and
this prints them as a numbered list so that sitting down to finish them is one
pass rather than an exercise in reading a markdown file.

Usage: python acceptance.py [release_folder]
Exit 0 when every automatic check passes, 1 otherwise. A missing file is a
failure with the name of the file, never a silent skip.
"""

import hashlib
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
# 23 since the Arduino checkm8 A5 page was added; the count is a tripwire, not a target.
# 28 since the Apple diagnostics page was added.
# 29 since the MID lookup page was added.
# 30 since the forensic snapshot page was added.
# 27 since the menu was regrouped: Firmware Center and Log check became cards on the page that
# does the same job, and the Device Toolbox card moved onto Device. Their modules are untouched.
SECTIONS_EXPECTED = 27


def _hash(path):
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def check_self_test(folder, version):
    path = folder / 'self-test.json'
    if not path.is_file():
        return ('self-test.json exists', False, 'missing from ' + str(folder))
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        return ('self-test.json is readable', False, str(exc)[:120])
    problems = []
    if data.get('ok') is not True:
        problems.append('ok is not true')
    if data.get('frozen') is not True:
        problems.append('frozen is not true')
    if data.get('platform') != 'nt':
        problems.append('platform is ' + repr(data.get('platform')))
    if data.get('version') != version:
        problems.append('version is ' + repr(data.get('version')) + ', expected ' + version)
    # The self-test reports its findings under 'checks', not at the top level.
    cryptex = (data.get('checks') or {}).get('cryptex_mib')
    if not isinstance(cryptex, int) or cryptex <= 0:
        problems.append('checks.cryptex_mib is ' + repr(cryptex))
    return ('the packaged self-test says ok, frozen, nt, ' + version, not problems, '; '.join(problems))


def check_sums(folder, extra_roots=()):
    path = folder / 'SHA256SUMS.txt'
    if not path.is_file():
        return ('SHA256SUMS.txt exists', False, 'missing from ' + str(folder))
    lines = [line.strip() for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
    if not lines:
        return ('SHA256SUMS.txt lists files', False, 'the file is empty')
    problems, seen = [], []
    for line in lines:
        match = re.fullmatch(r'([0-9a-fA-F]{64})\s+\*?(.+)', line)
        if not match:
            problems.append('unreadable line: ' + line[:40])
            continue
        want, name = match.group(1).lower(), match.group(2).strip()
        target = folder / name
        if not target.is_file():
            # The build keeps the app exe in dist/ and the installer in release/, and the
            # checksum file names both. Look where the file is, not where it should be.
            for root in extra_roots:
                if (Path(root) / name).is_file():
                    target = Path(root) / name
                    break
        seen.append(name)
        if not target.is_file():
            problems.append(name + ' is listed but not in the folder')
        elif _hash(target) != want:
            problems.append(name + ' does not match its hash')
    for needed in ('HDRecovery.exe', 'HDRecovery_Setup.exe'):
        if needed not in seen:
            problems.append(needed + ' is not listed in the sums')
    return ('every file in SHA256SUMS.txt is present and hashes correctly', not problems, '; '.join(problems))


def check_interface():
    text = (BASE / 'ui.html').read_text(encoding='utf-8')
    problems = []
    if re.search(r'data-page=["\']?support', text) or re.search(r'data-view=["\']?support', text):
        problems.append('a support page is still wired in the interface')
    sections = len(re.findall(r'<section class="page" data-view=', text))
    if sections != SECTIONS_EXPECTED:
        problems.append('the interface has ' + str(sections) + ' pages, expected ' + str(SECTIONS_EXPECTED))
    return ('the interface has ' + str(SECTIONS_EXPECTED) + ' pages and no support page', not problems,
            '; '.join(problems))


def check_languages():
    import i18n
    catalog = i18n.Catalog()
    missing = catalog.missing()
    if missing:
        first = missing[:3]
        return ('every declared language carries every string', False,
                str(len(missing)) + ' missing, first ' + repr(first))
    return ('every declared language carries every string', True, '')


AUTOMATIC = (check_self_test, check_sums)


def run(folder, version):
    extra = (Path(folder).parent / 'dist',)
    results = [check_self_test(folder, version), check_sums(folder, extra),
               check_interface(), check_languages()]
    return results


def human_items(path=None):
    """The checklist lines that need a person, in the order the file has them."""
    text = (path or (BASE / 'WINDOWS_VALIDATION.md')).read_text(encoding='utf-8')
    return [line.strip()[len('- [ ] '):] for line in text.splitlines() if line.strip().startswith('- [ ] ')]


def main(argv):
    import core
    folder = Path(argv[1]) if len(argv) > 1 else BASE / 'release'
    version = core.VERSION
    print('HD Recovery ' + version + ' — automatic acceptance checks against ' + str(folder))
    failed = 0
    for name, ok, detail in run(folder, version):
        print(('  PASS  ' if ok else '  FAIL  ') + name + ('' if ok else '\n        ' + detail))
        failed += 0 if ok else 1
    items = human_items()
    print('')
    print('Needs a person (' + str(len(items)) + '), in the order of WINDOWS_VALIDATION.md:')
    for index, item in enumerate(items, 1):
        print('  ' + str(index) + '. ' + item)
    print('')
    print('Automatic checks: ' + ('all passed' if not failed else str(failed) + ' failed'))
    return 0 if not failed else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
