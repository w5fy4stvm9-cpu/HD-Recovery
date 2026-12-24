"""The restore ramdisk: what each chip family can do, and how one is taken out of an IPSW.

Phase A of the RAM disk design (docs/ram-disk-design.ar.md). Nothing here boots anything: the
module reads an IPSW, reads what a device says about itself, and writes down what is known and
what is not. The booting is phase B and it waits on a MODE reading from the bench.

Two rules, the same ones the rest of the app keeps:

- every capability row carries where it came from, and a family whose route is not known says
  so in the row rather than being left out or guessed;
- a value the device did not print is reported as unknown, never filled from a neighbouring
  field or from what the model usually is.
"""
import hashlib
import os
import plistlib
import zipfile
from pathlib import Path

DOC = 'docs/ram-disk-design.ar.md'
AGREEMENT = 'اتفاق 24 ديسمبر (مسار الرام ديسك)، والتسلسل من sshrd.sh في SSHRD_Script (BSD-3)'

# (family, state, needs, source). state: 'planned' is buildable in this route, 'blocked' waits on
# a board outside the app, 'unknown' is not known at all. The rows follow the decision of 24
# December: A7-A11 from the computer's own USB port, A5/A6 and A12/A13 on a board, nothing above.
CAPABILITY = (
    ('A7 – A11', 'planned',
     'Компьютер: checkm8 с USB-порта, потом цепочка из IPSW. Плата не нужна.',
     AGREEMENT),
    ('A5 / A6', 'blocked',
     'Плата: USB-стек этих чипов не открывается драйвером компьютера.',
     AGREEMENT),
    ('A12 / A13', 'blocked',
     'Плата RP2350: checkm8 эти чипы не открывает.',
     AGREEMENT),
    ('A14 и новее', 'unknown',
     'Известного способа нет. Так и написано, а не спрятано.',
     AGREEMENT),
)

# The manifest entries that carry a bootable ramdisk, in the order they are looked for.
RAMDISK_KEYS = ('RestoreRamDisk', 'RestoreSEP', 'RestoreTrustCache')

LABELS = {
    'head': 'Boot RAM disk',
    'family': 'Семейство',
    'state': 'Состояние',
    'needs': 'Что нужно',
    'source': 'Источник',
    'planned': 'Планируется',
    'blocked': 'Ждёт',
    'unknown': 'Неизвестно',
    'ok': 'Образ восстановления извлечён из IPSW.',
    'not-a-zip': 'Это не IPSW: файл не читается как zip-архив.',
    'no-manifest': 'В архиве нет BuildManifest.plist, поэтому взять из него нечего.',
    'no-ramdisk': 'В BuildManifest нет записи об образе восстановления. Ключи, которые в нём есть: {keys}.',
    'entry-missing': 'BuildManifest называет {path}, но такого файла в архиве нет.',
    'digest-mismatch': 'Хеш не совпал: в BuildManifest {expected}, у файла {actual}. Файл не записан.',
    'digest-missing': 'В BuildManifest нет хеша для этого образа, поэтому проверить его нечем: файл записан без проверки.',
    'unreadable': 'Архив не читается: {why}.',
}


def capabilities():
    """The rows the screen and the report print, with the state as a catalogue key."""
    return [{'family': family, 'state': state, 'needs': needs, 'source': source}
            for family, state, needs, source in CAPABILITY]


def _identity(manifest, product_type=''):
    """The build identity to read: the one for this ProductType, else the only one there is."""
    identities = (manifest or {}).get('BuildIdentities') or []
    if product_type:
        for identity in identities:
            if str(identity.get('ProductType') or '') == product_type:
                return identity
    return identities[0] if identities else {}


def find_ramdisk(manifest, product_type=''):
    """What the manifest says the restore ramdisk is, or a reason it says nothing."""
    identity = _identity(manifest, product_type)
    entry = identity.get('Manifest') or {}
    for key in RAMDISK_KEYS:
        node = entry.get(key) or {}
        info = node.get('Info') or {}
        path = str(info.get('Path') or '')
        if path:
            digest = node.get('Digest') or {}
            kind = 'sha256' if digest.get('sha256') else ('sha1' if digest.get('sha1') else '')
            return {'ok': True, 'key': key, 'path': path,
                    'digest_kind': kind, 'digest': str(digest.get(kind) or '') if kind else '',
                    'product_type': str(identity.get('ProductType') or '')}
    return {'ok': False, 'reason': 'no-ramdisk',
            'keys': sorted(k for k in entry if 'amdisk' in k or 'SEP' in k)}


def extract(ipsw, out_dir, product_type=''):
    """Take the restore ramdisk out of an IPSW, checking it against the manifest first.

    Nothing half-written is left behind: the bytes go to a temporary name and are renamed only
    after the hash matches, and a mismatch leaves the directory as it was.
    """
    ipsw = Path(ipsw)
    out_dir = Path(out_dir)
    try:
        archive = zipfile.ZipFile(ipsw)
    except (OSError, zipfile.BadZipFile):
        return {'ok': False, 'reason': 'not-a-zip', 'message': LABELS['not-a-zip']}
    with archive:
        names = set(archive.namelist())
        if 'BuildManifest.plist' not in names:
            return {'ok': False, 'reason': 'no-manifest', 'message': LABELS['no-manifest']}
        try:
            manifest = plistlib.loads(archive.read('BuildManifest.plist'))
        except Exception as exc:  # a manifest that is not a plist is a malformed IPSW
            return {'ok': False, 'reason': 'unreadable', 'message': LABELS['unreadable'].replace('{why}', str(exc))}
        found = find_ramdisk(manifest, product_type)
        if not found['ok']:
            return {'ok': False, 'reason': found['reason'],
                    'message': LABELS['no-ramdisk'].replace('{keys}', ', '.join(found['keys']) or '—'),
                    'keys': found['keys']}
        if found['path'] not in names:
            return {'ok': False, 'reason': 'entry-missing',
                    'message': LABELS['entry-missing'].replace('{path}', found['path'])}
        data = archive.read(found['path'])
        kind = found['digest_kind']
        actual = hashlib.new(kind, data).hexdigest() if kind else ''
        if kind and actual.lower() != found['digest'].lower():
            return {'ok': False, 'reason': 'digest-mismatch',
                    'message': LABELS['digest-mismatch'].replace('{expected}', found['digest'][:16])
                               .replace('{actual}', actual[:16]),
                    'expected': found['digest'], 'actual': actual}
        out_dir.mkdir(parents=True, exist_ok=True)
        target = out_dir / Path(found['path']).name
        partial = target.with_name(target.name + '.part')
        partial.write_bytes(data)
        os.replace(partial, target)
        result = {'ok': True, 'reason': 'ok', 'message': LABELS['ok'], 'path': str(target),
                  'bytes': len(data), 'entry': found['key'], 'manifest_path': found['path'],
                  'digest_kind': kind, 'digest': actual, 'checked': bool(kind),
                  'product_type': found['product_type']}
        if not kind:
            result['message'] = LABELS['digest-missing']
        return result


def section(state=None):
    """The rows the combined report prints for the Boot RAM disk, and what it says about this phone.

    The report builder is not built yet; this is the section it will print, so the wording and
    the refusal live in one place instead of being written a second time later.
    """
    rows = [{'label': LABELS['family'], 'value': row['family'],
             'state': row['state'], 'source': row['source']} for row in capabilities()]
    if not state:
        answer = 'not-read'
    elif state.get('mode') in ('dfu', 'recovery', 'portdfu', 'restore'):
        answer = 'device-in-bootloader'
    elif state.get('mode') == 'absent':
        answer = 'no-device'
    else:
        answer = 'booted'
    return {'head': LABELS['head'], 'rows': rows, 'answer': answer,
            'sources': [AGREEMENT]}
