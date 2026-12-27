"""The reports the phone already wrote: crash logs, panic reports, sysdiagnose archives.

Two different things, and the card says which is which instead of treating them alike.

What the app can do by itself, on a supported path: copy the reports the phone keeps. That
is `idevicecrashreport` from libimobiledevice (LGPL-2.1, its own exe in the payload), which
asks the phone's Crash Reporter service for its own directory. `-k` keeps the phone's copies,
so this never removes evidence from a customer's device, and nothing here can write to it.

What the app cannot do, and will not pretend to: make the phone produce a sysdiagnose. The
libimobiledevice at the pinned version has no sysdiagnose request in the diagnostics relay
(it answers All, WiFi, GasGauge, NAND, MobileGestalt, IORegistry and restart/shutdown/sleep,
and that is the whole list), so there is no supported call that starts one. The phone makes
it itself: with the phone unlocked, press and hold volume-up, volume-down and the side button
together for about a second and a half, then wait for it to finish. The archive then lands in
the same Crash Reporter directory this module copies, which is why pulling and reading it here
is still one flow rather than two: the technician presses the buttons, then presses pull.

A phone that is locked, untrusted or in a bootloader mode is named as such, because an empty
folder and a refused service mean opposite things.
"""
import re
import time
from pathlib import Path

import core as c
import extensions as x
from i18n import t

TOOL = 'idevicecrashreport'
KINDS = ('panic', 'sysdiagnose', 'crash', 'other')


def classify(name):
    """Which of the four kinds a file in the crash directory is."""
    low = name.lower()
    if low.startswith('sysdiagnose'):
        return 'sysdiagnose'
    if low.startswith('panic'):
        return 'panic'
    if low.endswith('.ips') or low.endswith('.panic') or low.endswith('.synced'):
        return 'crash'
    return 'other'


def rows(folder):
    """Every file the pull left behind, newest first, with its kind and size."""
    found = []
    for path in Path(folder).rglob('*'):
        if not path.is_file():
            continue
        try:
            stat = path.stat()
        except OSError:
            continue
        found.append({'name': path.name, 'path': str(path), 'kind': classify(path.name),
                      'size': stat.st_size, 'mtime': int(stat.st_mtime),
                      'folder': str(path.parent.relative_to(folder)) if path.parent != Path(folder) else ''})
    found.sort(key=lambda r: (r['mtime'], r['name']), reverse=True)
    return found


def counts(items):
    """How many of each kind, so the card can say "no sysdiagnose" instead of showing nothing."""
    out = {kind: 0 for kind in KINDS}
    for item in items:
        out[item['kind']] = out.get(item['kind'], 0) + 1
    return out


def _fresh(base):
    """A folder name that cannot collide with one this app made a second earlier."""
    stamp = time.strftime('%Y%m%d-%H%M%S')
    folder = Path(base) / stamp
    number = 1
    while folder.exists():
        number += 1
        folder = Path(base) / (stamp + '-' + str(number))
    return folder


def pull(root, dest=None, timeout=600):
    """Copy every report the phone keeps into a folder of our own, then list what arrived."""
    try:
        udid = x.normal_id(root)
    except ValueError:
        mode = c.attached_mode(root)
        if mode == 'booted':
            raise
        raise c.mode_error(mode, 'normal')
    folder = Path(dest) if dest else _fresh(c.DATA / 'logs')
    folder.mkdir(parents=True, exist_ok=False)
    # No -f filter: the panic card copies only panic reports because that is all it reads,
    # and this one is the whole directory. Never --remove-all and never without -k: both
    # would take the reports off somebody's phone.
    rc, out = c.command([str(x.tool(root, TOOL)), '-u', udid, '-k', str(folder)],
                        c.env_for(root), timeout)
    items = rows(folder)
    told = (out or '').strip()
    if not items:
        c.require(rc == 0, t('Телефон не отдал журналы: {why}', why=told[:300] or t('код выхода {rc}.', rc=rc)))
        raise ValueError(t('Телефон ответил, но отчётов в папке Crash Reporter нет: он мог не сохранить ни одного.'))
    return {'folder': str(folder), 'items': items, 'counts': counts(items), 'count': len(items),
            'exit': rc, 'log': told[-600:]}


SYSDIAGNOSE_KEY = ('Sysdiagnose с телефона приложение не запускает: у libimobiledevice нет такой команды. '
                   'Разблокируйте телефон и зажмите одновременно громкость+, громкость− и боковую кнопку примерно '
                   'на полторы секунды, отпустите и подождите. Архив появится в папке Crash Reporter, и кнопка '
                   '«Скопировать журналы» заберёт его вместе с остальными.')


def sysdiagnose_instruction():
    """What the technician has to do on the phone, in the phone's own terms.

    Written out here rather than left to a page string, because the same sentence is what
    the report prints when the archive is missing.
    """
    return t(SYSDIAGNOSE_KEY)


def newest(items, kind):
    """The newest item of one kind, or None. Used to open the sysdiagnose straight away."""
    matching = [item for item in items if item['kind'] == kind]
    return max(matching, key=lambda r: (r.get('mtime') or 0, r.get('name') or '')) if matching else None


def open_sysdiagnose(item):
    """Read the panic report out of a pulled sysdiagnose with the reader the app already has."""
    c.require(item and Path(item['path']).is_file(), t('Архив sysdiagnose не выбран или уже удалён.'))
    return x.sysdiagnose_panic(item['path'])
