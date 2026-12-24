"""The RAM disk route: pwn, bootchain, boot, and the ramdisk itself, on Windows, for A7-A11.

The three stages he chose, in the order the reference script does them and in one module so the
stages cannot drift apart:

  A. **boot a bootchain that already exists.** The technician supplies the six files; this module
     checks what each file actually is, builds the exact command sequence for that chip, runs it
     through a transport, and reports every step. Nothing is patched and nothing is invented.
  B. **build the bootchain here, from an IPSW.** The components are read out of the IPSW the
     technician already downloads, iBSS/iBEC are decrypted by the phone itself (the GID key never
     leaves it), the iBoot patches come from a patch set keyed by chip and build, and every file
     is wrapped as IMG4 with the IM4M from a ticket.
  C. **build the ramdisk.** A payload directory is merged into the restore ramdisk's own file
     system and written back as a bootable HFS+ image, then wrapped as `rdsk`.

Where the knowledge comes from, so a reader can check it: the sequence, the `go` chips, the
component names, the boot arguments, the IM4M-from-ticket step and the HFS+ 210 MB figure are
from `sshrd.sh` in SSHRD_Script (BSD-3-Clause, read 24 December 2026), which is the reference
implementation of this exact route. The IMG4 envelope is from `img4.py` in this tree, checked
both ways against an independent parser. Nothing in this module was run against a phone: what
it proves is the sequence, the file handling and the refusals; what needs the bench is written
in each stage's `notes` and in the report the app shows.

Two rules, the same ones the rest of the app keeps:

  * a file is described by what it contains, never by its name - an iBSS handed in as an iBEC is
    refused with the type it really is;
  * a step that cannot be run is a refusal with a reason, not a step that is quietly skipped.
"""
import hashlib
import json
import plistlib
import time
import zipfile
from pathlib import Path

import hfsplus
import img4
import udif

# The chips checkm8 opens from a computer's own USB port, with the fuse byte the phone prints
# as CPID (irecovery -q). A5/A6 are not here: their USB stack needs a host that the operating
# system's driver never touches, which is the board route that already has its own page.
CHIPS = {
    '0x8960': ('A7', 'S5L8960'),
    '0x7000': ('A8', 'T7000'),
    '0x7001': ('A8X', 'T7001'),
    '0x8000': ('A9', 'S8000'),
    '0x8003': ('A9', 'S8003'),
    '0x8010': ('A10', 'T8010'),
    '0x8011': ('A10X', 'T8011'),
    '0x8015': ('A11', 'T8015'),
}

# The chips this route must refuse by name, with the reason the technician can act on.
BOARD_CHIPS = {'0x8940': 'A5', '0x8942': 'A5', '0x8945': 'A5', '0x8950': 'A6', '0x8955': 'A6X'}
NEWER_CHIPS = {'0x8020': 'A12', '0x8030': 'A13', '0x8101': 'A14', '0x8110': 'A15',
               '0x8120': 'A16', '0x8130': 'A17'}

# The chips that need `go` after iBSS before iBEC runs. From sshrd.sh's own test, which lists
# exactly these four; 0x8012 is the T2 and is not an iPhone, so it is not in this route.
NEEDS_GO = ('0x8010', '0x8011', '0x8015')

# What iBEC is given so the phone boots from the ramdisk and not from the NAND. From sshrd.sh.
BOOTARGS = 'rd=md0 debug=0x2014e -v wdt=-1'

# The six files a bootchain is made of: the key this module uses, the BuildManifest entry that
# names it, and the four character type iBoot expects in the envelope.
COMPONENTS = (
    ('ibss', 'iBSS', 'ibss'),
    ('ibec', 'iBEC', 'ibec'),
    ('devicetree', 'DeviceTree', 'rdtr'),
    ('kernelcache', 'KernelCache', 'rkrn'),
    ('ramdisk', 'RestoreRamDisk', 'rdsk'),
    ('trustcache', 'RestoreTrustCache', 'rtsc'),
)

# The order the chain is sent in, and the command that follows each file. From sshrd.sh: the
# ramdisk goes before the device tree, and the trust cache is sent as `firmware`.
ORDER = (
    ('ibss', None),
    ('ibec', None),
    ('ramdisk', 'ramdisk'),
    ('devicetree', 'devicetree'),
    ('trustcache', 'firmware'),
    ('kernelcache', 'bootx'),
)

# Conditions recorded by projects that have run a ramdisk on these chips, kept apart from what
# this app proves. The reference script boots the ramdisk on A7-A11; OrchardLinux's ramdisk access
# route (a program of its own inside Apple's restore ramdisk, changing storage) records that A10
# and A10X go through Pongo, that A11 joined later the same way, and that an A11 needs no passcode
# set since the last restore. Their 20 December run on an iPhone 8 left iOS unable to start again
# and the phone at factory settings. None of that was reproduced here, so it is a condition the
# technician accepts before the run, not a silent footnote.
PONGO = 'На A10/A10X рамдиск в проекте OrchardLinux поднимают через Pongo: их маршрут доступа так и описан.'
PASSCODE = 'На A11 в том же проекте условие: с последнего восстановления не задан пароль.'
DATA_LOSS = 'Есть запись о потере данных: прогон 20 декабря на iPhone 8 оставил iOS неспособной загрузиться, телефон — с заводскими настройками.'

CONDITIONS = {
    '0x8010': [PONGO],
    '0x8011': [PONGO],
    '0x8015': [PONGO, PASSCODE],
}
EVERY_CHIP = [DATA_LOSS]

SSH_PORT = 2222
SSH_PASSWORD = 'alpine'

LABELS = {
    'pwn': 'Запуск эксплойта',
    'pwn-check': 'Проверка, что загрузчик открыт',
    'send': 'Отправка файла',
    'command': 'Команда iBoot',
    'wait': 'Пауза',
    'pwned': 'Устройство объявило: {marker}',
    'not-pwned': 'Устройство не объявило об открытии загрузчика после эксплойта: {why}',
    'need-dfu': 'Для этого маршрута телефон должен быть в DFU (чёрный экран), а он в режиме {mode}.',
    'no-chip': 'Этого чипа нет в маршруте: {cpid}.',
    'board-chip': '{chip} требует плату: USB-стек этого чипа не открывается драйвером компьютера.',
    'newer-chip': '{chip} не открывается checkm8: нужна плата RP2350, это отдельное решение.',
    'unknown-chip': 'Чип {cpid} неизвестен: маршрут не может сказать, открывается он или нет.',
    'missing': 'Не хватает файлов: {names}.',
    'wrong-type': '{name}: ожидался {wanted}, а в файле {found}.',
    'no-type': '{name}: в файле нет типа IMG4, это не образ загрузки.',
    'step-failed': 'Шаг {n} не выполнен: {why}',
    'ok': 'Все шаги выполнены.',
    'need-ack': 'Перед запуском нужно подтвердить условия: {conditions}',
}


def chip(cpid):
    """What a CPID is, and whether this route covers it. Never guesses from the model name."""
    key = str(cpid or '').strip().lower()
    if key in CHIPS:
        name, soc = CHIPS[key]
        return {'ok': True, 'chip': name, 'soc': soc, 'cpid': key, 'state': 'route'}
    if key in BOARD_CHIPS:
        return {'ok': False, 'chip': BOARD_CHIPS[key], 'cpid': key, 'state': 'board',
                'message': LABELS['board-chip'].replace('{chip}', BOARD_CHIPS[key]),
                'message_key': LABELS['board-chip'], 'fields': {'chip': BOARD_CHIPS[key]}}
    if key in NEWER_CHIPS:
        return {'ok': False, 'chip': NEWER_CHIPS[key], 'cpid': key, 'state': 'board',
                'message': LABELS['newer-chip'].replace('{chip}', NEWER_CHIPS[key]),
                'message_key': LABELS['newer-chip'], 'fields': {'chip': NEWER_CHIPS[key]}}
    return {'ok': False, 'chip': '', 'cpid': key, 'state': 'unknown',
            'message': LABELS['unknown-chip'].replace('{cpid}', key or '—'),
            'message_key': LABELS['unknown-chip'], 'fields': {'cpid': key or '—'}}


def needs_go(cpid):
    return str(cpid or '').strip().lower() in NEEDS_GO


# ---------------------------------------------------------------------------- stage A: the plan

def check_files(files):
    """What each supplied file actually is, by its own IMG4 type rather than by its name.

    `files` maps the component key to a path. Every file that is present is read; the answer
    names a file whose type is not the one its key needs, and a file that is not an IMG4 at all.
    """
    report, problems = {}, []
    for key, _entry, wanted in COMPONENTS:
        path = files.get(key)
        if not path:
            continue
        try:
            data = Path(path).read_bytes()
        except OSError as error:
            problems.append({'key': key, 'reason': 'unreadable', 'message': str(error)[:200]})
            continue
        info = img4.read(data)
        report[key] = {'path': str(path), 'format': info['format'], 'type': info['type'],
                       'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest(),
                       'manifest': bool(info['manifest'])}
        if info['format'] == 'raw':
            problems.append({'key': key, 'reason': 'no-type',
                             'message': LABELS['no-type'].replace('{name}', Path(path).name)})
        elif info['type'] != wanted:
            problems.append({'key': key, 'reason': 'wrong-type',
                             'message': LABELS['wrong-type'].replace('{name}', Path(path).name)
                             .replace('{wanted}', wanted).replace('{found}', info['type'] or '—')})
    return {'files': report, 'problems': problems}


def missing(files, trustcache_optional=True):
    """The components a boot needs and were not supplied."""
    need = ['ibss', 'ibec', 'ramdisk', 'devicetree', 'kernelcache']
    if not trustcache_optional:
        need.append('trustcache')
    return [key for key in need if not files.get(key)]


def conditions(cpid):
    """What other projects recorded about this chip, and the risk that comes with the run."""
    return list(CONDITIONS.get(str(cpid or '').lower(), [])) + list(EVERY_CHIP)


def plan(state, files, bootargs=BOOTARGS, setenv=False, acknowledged=False):
    """The command sequence for this phone and this file set, or the reason there is none.

    `state` is a reading from `devicestate.read` (mode, pwned, cpid). Nothing here touches the
    phone: the answer is a list of steps, which is what makes it checkable before it runs.
    """
    state = state or {}
    mode = str(state.get('mode') or '')
    info = chip(state.get('cpid'))
    if not info['ok']:
        return {'ok': False, 'reason': 'chip', 'message': info['message'], 'chip': info,
                'message_key': info.get('message_key', ''), 'message_fields': info.get('fields', {})}
    if mode != 'dfu':
        return {'ok': False, 'reason': 'mode', 'chip': info,
                'message': LABELS['need-dfu'].replace('{mode}', mode or '—'),
                'message_key': LABELS['need-dfu'], 'message_fields': {'mode': mode or '—'}}
    absent = missing(files)
    if absent:
        return {'ok': False, 'reason': 'files', 'chip': info,
                'message': LABELS['missing'].replace('{names}', ', '.join(absent)),
                'message_key': LABELS['missing'], 'message_fields': {'names': ', '.join(absent)},
                'missing': absent}
    checked = check_files(files)
    if checked['problems']:
        first = checked['problems'][0]
        return {'ok': False, 'reason': 'files', 'chip': info, 'message': first['message'],
                'message_key': first.get('message_key', ''), 'problems': checked['problems'],
                'files': checked['files']}

    steps = []

    def add(kind, tool, args, label, detail='', **extra):
        # The label is a catalogue key the page translates; the detail is what the tool prints
        # and stays as it is, because a command line is not a sentence.
        step = {'n': len(steps) + 1, 'kind': kind, 'tool': tool, 'args': list(args),
                'label': label, 'detail': detail}
        step.update(extra)
        steps.append(step)
        return step

    add('pwn', 'gaster', ['pwn'], LABELS['pwn'], 'gaster pwn')
    add('pwn', 'gaster', ['reset'], LABELS['pwn'], 'gaster reset')
    add('check', 'irecovery', ['-q'], LABELS['pwn-check'], 'irecovery -q', expect='pwnd')
    add('send', 'irecovery', ['-f', str(files['ibss'])], LABELS['send'], 'iBSS', component='ibss')
    add('wait', None, [], LABELS['wait'], '2 s', seconds=2)
    add('send', 'irecovery', ['-f', str(files['ibec'])], LABELS['send'], 'iBEC', component='ibec')
    if needs_go(info['cpid']):
        add('command', 'irecovery', ['-c', 'go'], LABELS['command'], 'go', chip_rule=True)
    if setenv:
        add('command', 'irecovery', ['-c', 'setenv boot-args ' + bootargs], LABELS['command'],
            'setenv boot-args', optional=True)
    for key, command in ORDER[2:]:
        path = files.get(key)
        if not path:
            continue
        add('send', 'irecovery', ['-f', str(path)], LABELS['send'], key, component=key)
        add('command', 'irecovery', ['-c', command], LABELS['command'], command, component=key)
    return {'ok': True, 'reason': 'ok', 'chip': info, 'steps': steps, 'files': checked['files'],
            'bootargs': bootargs, 'setenv': bool(setenv),
            'conditions': conditions(info['cpid']),
            'acknowledged': bool(acknowledged),
            'notes': [
                'Эксплойт запускается с компьютера; A5 и A6 в этот маршрут не входят.',
                'Драйвер DFU-устройства должен быть WinUSB или libusbK, иначе эксплойт не откроет устройство.',
                'Порт USB 2.0: на порту только USB 3 эксплойт часто не успевает.',
            ]}


# The extension is named once, so a tool is looked for as a tool rather than as a file name with
# a suffix in it. Three of the tools this route starts are deliberately not in engine/payload.txt:
# gaster (the pwn, Apache-2.0 and installable), iBoot64Patcher and KPlooshFinder (unlicensed, so
# they are never shipped and the build says so when they are absent).
EXTENSION = '.exe'


class Transport:
    """Runs one tool from the engine's own bin directory and returns its exit code and output.

    The app already carries `irecovery.exe` there. `gaster.exe` is the pwn step and is not
    shipped - it is Apache-2.0 and can be, but a binary in the installer is a decision for the
    owner, so a missing one is reported as missing rather than worked around.
    """

    def __init__(self, root, runner=None, timeout=60):
        self.root = Path(root)
        self.runner = runner
        self.timeout = timeout

    def path(self, tool):
        return self.root / 'deps' / 'bin' / (str(tool) + EXTENSION)

    def available(self, tool):
        return self.path(tool).is_file()

    def run(self, tool, args):
        if not self.available(tool):
            return {'ok': False, 'code': -1, 'out': '',
                    'why': 'no %s in %s' % (tool, self.path(tool).parent)}
        if self.runner is not None:
            code, out = self.runner(str(self.path(tool)), list(args))
            return {'ok': code == 0, 'code': code, 'out': out, 'why': '' if code == 0 else 'exit %d' % code}
        import subprocess
        try:
            done = subprocess.run([str(self.path(tool))] + [str(a) for a in args],
                                  capture_output=True, text=True, timeout=self.timeout)
        except (OSError, subprocess.SubprocessError) as error:
            return {'ok': False, 'code': -1, 'out': '', 'why': str(error)[:200]}
        out = (done.stdout or '') + (done.stderr or '')
        return {'ok': done.returncode == 0, 'code': done.returncode, 'out': out,
                'why': '' if done.returncode == 0 else 'exit %d' % done.returncode}


class FakeTransport:
    """A transport that answers from a script, so the sequence can be tested without a phone.

    `answers` maps a tool name to the text it returns; `fail` names a step number that must
    fail. Every call is kept, which is what the tests assert on.
    """

    def __init__(self, answers=None, fail=None, missing=(), effect=None):
        self.answers = dict(answers or {})
        self.fail = fail
        self.missing = set(missing)
        self.effect = effect
        self.calls = []

    def available(self, tool):
        return tool not in self.missing

    def run(self, tool, args):
        self.calls.append((tool, [str(a) for a in args]))
        if tool in self.missing:
            return {'ok': False, 'code': -1, 'out': '', 'why': 'missing'}
        if self.fail is not None and len(self.calls) == self.fail:
            return {'ok': False, 'code': 1, 'out': 'boom', 'why': 'exit 1'}
        if self.effect is not None:
            self.effect(tool, [str(a) for a in args])
        return {'ok': True, 'code': 0, 'out': self.answers.get(tool, ''), 'why': ''}


PWND_TOKEN = 'PWND:['


def run(transport, plan_steps, sleeper=None):
    """Run a plan, in order, stopping at the first failure and saying which step it was.

    The check step is read, not assumed: after the pwn the phone has to say it is open, and a
    phone that says nothing is a failure here even though the tool exited zero.
    """
    if plan_steps.get('conditions') and not plan_steps.get('acknowledged'):
        # A run that can leave a phone unable to start is not started on a default: the page asks,
        # and the answer travels with the plan.
        return {'ok': False, 'step': 0, 'steps': [],
                'message': LABELS['need-ack'].replace('{conditions}', ' '.join(plan_steps['conditions'])),
                'message_key': LABELS['need-ack'],
                'message_fields': {'conditions': ' '.join(plan_steps['conditions'])}}
    sleep = sleeper or time.sleep
    done = []
    for step in plan_steps['steps']:
        if step['kind'] == 'wait':
            sleep(step.get('seconds') or 0)
            done.append(dict(step, ok=True, out=''))
            continue
        result = transport.run(step['tool'], step['args'])
        out = result.get('out') or ''
        if step.get('expect') == 'pwnd':
            if PWND_TOKEN not in out:
                why = result.get('why') or out.strip()[:200] or '—'
                return {'ok': False, 'step': step['n'], 'steps': done,
                        'message': LABELS['not-pwned'].replace('{why}', why),
                        'message_key': LABELS['not-pwned'], 'message_fields': {'why': why}}
            done.append(dict(step, ok=True, out=out))
            continue
        if not result['ok']:
            why = result.get('why') or '—'
            return {'ok': False, 'step': step['n'], 'steps': done,
                    'message': LABELS['step-failed'].replace('{n}', str(step['n'])).replace('{why}', why),
                    'message_key': LABELS['step-failed'],
                    'message_fields': {'n': str(step['n']), 'why': why}}
        done.append(dict(step, ok=True, out=out))
    return {'ok': True, 'steps': done, 'message': LABELS['ok']}


# ------------------------------------------------------------------- stage B: build the chain

def _cpid_int(cpid):
    try:
        return int(str(cpid), 16)
    except (TypeError, ValueError):
        return None


def identity(manifest, product_type='', cpid=''):
    """The build identity this phone needs, or the reason the IPSW is not for it.

    A manifest can hold several identities (one per board). Picking the wrong one builds a chain
    for another phone, so the chip is compared rather than assumed, and a manifest whose single
    identity is for a different chip is refused instead of used because it was the only one.
    """
    identities = (manifest or {}).get('BuildIdentities') or []
    if not identities:
        return {'ok': False, 'reason': 'no-identities'}
    chosen = None
    if product_type:
        for item in identities:
            if str(item.get('ProductType') or '') == str(product_type):
                chosen = item
                break
    if chosen is None:
        if len(identities) == 1:
            chosen = identities[0]
        else:
            return {'ok': False, 'reason': 'no-identity', 'product_type': str(product_type),
                    'have': [str(i.get('ProductType') or '') for i in identities]}
    wanted = _cpid_int(cpid)
    found = chosen.get('ApChipID')
    if wanted is not None and isinstance(found, int) and found != wanted:
        return {'ok': False, 'reason': 'chip-mismatch', 'expected': hex(wanted),
                'found': hex(found), 'product_type': str(chosen.get('ProductType') or '')}
    return {'ok': True, 'identity': chosen, 'product_type': str(chosen.get('ProductType') or ''),
            'build': str(chosen.get('BuildNumber') or ''), 'version': str(chosen.get('ProductVersion') or ''),
            'chip': found, 'board': chosen.get('ApBoardID')}


def components(manifest, product_type='', cpid=''):
    """Where each of the six files is inside the IPSW, and the hash the manifest holds for it."""
    picked = identity(manifest, product_type, cpid)
    if not picked['ok']:
        return picked
    entry = (picked['identity'].get('Manifest') or {})
    out = {}
    for key, name, fourcc in COMPONENTS:
        node = entry.get(name) or {}
        info = node.get('Info') or {}
        path = str(info.get('Path') or '')
        digest = node.get('Digest') or {}
        kind = 'sha256' if digest.get('sha256') else ('sha1' if digest.get('sha1') else '')
        if key == 'trustcache' and not path:
            # The trust cache is not its own manifest entry on most builds: it sits beside the
            # restore ramdisk with its name and `.trustcache` appended, which is how sshrd.sh
            # finds it.
            restore = (entry.get('RestoreRamDisk') or {}).get('Info') or {}
            if restore.get('Path'):
                path = str(restore['Path']) + '.trustcache'
        out[key] = {'entry': name, 'path': path, 'fourcc': fourcc,
                    'digest_kind': kind, 'digest': str(digest.get(kind) or '') if kind else ''}
    return {'ok': True, 'components': out,
            'identity': {k: picked[k] for k in ('product_type', 'build', 'version', 'chip', 'board')}}


def extract(ipsw, comps, out_dir):
    """Copy the components out of the IPSW, each checked against the manifest's own hash.

    A file whose hash does not match is not written: a truncated download is the commonest
    reason a build fails, and it should fail here, with the name of the file, not at bootx.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    result = {}
    try:
        archive = zipfile.ZipFile(ipsw)
    except (OSError, zipfile.BadZipFile) as error:
        return {'ok': False, 'reason': 'not-a-zip', 'message': str(error)[:200]}
    with archive:
        names = set(archive.namelist())
        for key, node in comps.items():
            path = node.get('path') or ''
            if not path:
                result[key] = {'ok': False, 'reason': 'no-entry'}
                continue
            if path not in names:
                result[key] = {'ok': False, 'reason': 'entry-missing', 'path': path}
                continue
            data = archive.read(path)
            kind, digest = node.get('digest_kind'), node.get('digest')
            actual = hashlib.new(kind, data).hexdigest() if kind else ''
            if kind and actual.lower() != digest.lower():
                result[key] = {'ok': False, 'reason': 'digest-mismatch', 'path': path,
                               'expected': digest, 'actual': actual}
                continue
            target = out_dir / Path(path).name
            target.write_bytes(data)
            result[key] = {'ok': True, 'path': str(target), 'bytes': len(data),
                           'checked': bool(kind), 'sha256': hashlib.sha256(data).hexdigest()}
    return {'ok': True, 'files': result}


def _find_all(haystack, needle):
    out, start = [], 0
    while True:
        at = haystack.find(needle, start)
        if at < 0:
            return out
        out.append(at)
        start = at + 1


def apply_patches(data, patches):
    """Apply a patch set, or refuse the whole set.

    A set that half applies is worse than no set: the image would boot with a patch nobody
    asked for and without the one that matters. So every patch must land exactly the number of
    times it declares, and the first one that does not stops the build with its name.
    """
    out = bytearray(data)
    report = []
    for patch in patches or []:
        name = str(patch.get('name') or 'patch')
        try:
            find = bytes.fromhex(str(patch['find']))
            replace = bytes.fromhex(str(patch['replace']))
        except (KeyError, ValueError):
            return {'ok': False, 'reason': 'malformed', 'patch': name}
        if len(find) != len(replace) or not find:
            return {'ok': False, 'reason': 'length', 'patch': name}
        want = int(patch.get('count', 1))
        hits = _find_all(bytes(out), find)
        if len(hits) != want:
            return {'ok': False, 'reason': 'find-count', 'patch': name,
                    'expected': want, 'found': len(hits)}
        for at in hits:
            out[at:at + len(find)] = replace
        report.append({'patch': name, 'offsets': hits, 'why': str(patch.get('why') or '')})
    return {'ok': True, 'data': bytes(out), 'report': report}


def load_patch_set(directory, soc, build):
    """The patch set for one chip and one build, or None when there is no file for it.

    The file is `patches/iboot/<soc>-<build>.json` and holds `ibss`, `ibec` and `kernelcache`
    lists in the shape `apply_patches` takes. Patch sets are data, not code: Apple changes the
    kernel every build, so a set is produced per build and confirmed on a phone.
    """
    if not directory or not soc or not build:
        return None
    path = Path(directory) / ('%s-%s.json' % (soc.lower(), build))
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    data['source'] = str(path)
    return data


def ticket_manifest(ticket):
    """The IM4M out of a saved ticket: an SHSH plist, or a bare IM4M file.

    A pwned phone does not check this signature, but iBoot still wants a manifest in the
    envelope, so it is carried as it is and never invented here.
    """
    if not ticket:
        return {'ok': False, 'reason': 'no-ticket'}
    try:
        data = Path(ticket).read_bytes()
    except OSError as error:
        return {'ok': False, 'reason': 'unreadable', 'message': str(error)[:200]}
    if data[:1] == b'<' or data[:6] == b'bplist':
        try:
            blob = plistlib.loads(data)
        except Exception:
            return {'ok': False, 'reason': 'unreadable'}
        value = blob.get('ApImg4Ticket') if isinstance(blob, dict) else None
        if not value:
            return {'ok': False, 'reason': 'no-ticket-in-plist'}
        data = bytes(value)
    info = img4.read(data)
    if info['format'] != 'IM4M':
        return {'ok': False, 'reason': 'not-im4m', 'found': info['format']}
    return {'ok': True, 'manifest': info['manifest'], 'bytes': len(data)}


class ExternalPatcher:
    """A patcher the engineer installs beside irecovery, used only if it is there.

    The patchers this route needs are unlicensed (iBoot64Patcher, KPlooshFinder), so they are
    not shipped. When they are present the build uses them and says so; when they are not, the
    build refuses at that step with the file it looked for.
    """

    def __init__(self, transport, patcher='iBoot64Patcher', kernel_patcher='KPlooshFinder'):
        self.transport = transport
        self.patcher = patcher
        self.kernel_patcher = kernel_patcher

    def available(self):
        return (self.transport is not None
                and self.transport.available(self.patcher)
                and self.transport.available(self.kernel_patcher))

    def iboot(self, source, target, kind, bootargs=''):
        args = [str(source), str(target)]
        if kind == 'ibec':
            args += ['-b', bootargs, '-n']
        return self.transport.run(self.patcher, args)

    def kernel(self, source, target):
        return self.transport.run(self.kernel_patcher, [str(source), str(target)])


def build(ipsw, out_dir, product_type='', cpid='', ticket='', transport=None,
          patch_dir=None, bootargs=BOOTARGS, decryptor='gaster'):
    """Build the six files for one phone from one IPSW. Writes them and a manifest beside them.

    Order matters and is the reference's: the phone is pwned first, because iBSS and iBEC are
    encrypted with a key the phone holds and only the phone can use it. That is why a build is
    not fully offline - it needs the phone in DFU, and no key database is shipped or needed.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        archive = zipfile.ZipFile(ipsw)
    except (OSError, zipfile.BadZipFile) as error:
        return {'ok': False, 'reason': 'not-a-zip', 'message': str(error)[:200]}
    with archive:
        try:
            manifest = plistlib.loads(archive.read('BuildManifest.plist'))
        except KeyError:
            return {'ok': False, 'reason': 'no-manifest'}
        except Exception as error:  # a manifest that is not a plist is a malformed IPSW
            return {'ok': False, 'reason': 'unreadable', 'message': str(error)[:200]}
    comps = components(manifest, product_type, cpid)
    if not comps['ok']:
        return comps
    found = extract(ipsw, comps['components'], out_dir / 'work')
    if not found['ok']:
        return found
    files = found['files']
    for key in ('ibss', 'ibec', 'ramdisk', 'devicetree', 'kernelcache'):
        if not files.get(key, {}).get('ok'):
            return {'ok': False, 'reason': 'component', 'component': key,
                    'detail': files.get(key, {})}
    stamp = ticket_manifest(ticket)
    if not stamp['ok']:
        return {'ok': False, 'reason': 'ticket', 'detail': stamp}
    if transport is None:
        return {'ok': False, 'reason': 'needs-device',
                'message': 'iBSS и iBEC зашифрованы ключом, который есть только у телефона: '
                           'подключите телефон в DFU, откройте загрузчик и повторите сборку.'}

    # 1) decrypt iBSS and iBEC by asking the phone itself
    decrypted = {}
    for key in ('ibss', 'ibec'):
        source = Path(files[key]['path'])
        target = source.with_suffix(source.suffix + '.dec')
        done = transport.run(decryptor, ['decrypt', str(source), str(target)])
        if not done['ok'] or not target.is_file():
            return {'ok': False, 'reason': 'decrypt', 'component': key,
                    'detail': done.get('why') or done.get('out', '')[:200]}
        decrypted[key] = target

    # 2) patch iBoot: a patch set if we have one for this build, else the installed patcher
    soc = CHIPS.get(str(cpid).lower(), ('', ''))[1]
    sets = load_patch_set(patch_dir, soc, comps['identity']['build']) or {}
    patcher = ExternalPatcher(transport)
    patched = {}
    for key in ('ibss', 'ibec'):
        entries = sets.get(key) or []
        if entries:
            result = apply_patches(decrypted[key].read_bytes(), entries)
            if not result['ok']:
                return {'ok': False, 'reason': 'patch', 'component': key, 'detail': result}
            target = out_dir / ('%s.patched' % key)
            target.write_bytes(result['data'])
            patched[key] = {'path': target, 'how': 'patch-set', 'report': result['report']}
        elif patcher.available():
            target = out_dir / ('%s.patched' % key)
            done = patcher.iboot(decrypted[key], target, key, bootargs)
            if not done['ok'] or not target.is_file():
                return {'ok': False, 'reason': 'patch', 'component': key,
                        'detail': done.get('why') or done.get('out', '')[:200]}
            patched[key] = {'path': target, 'how': 'external', 'report': []}
        else:
            return {'ok': False, 'reason': 'no-patcher', 'component': key,
                    'message': 'Нет набора патчей для этой сборки и нет установленного патчера: '
                               'без патча подписи iBSS не примет iBEC.'}

    # 3) the kernelcache, patched the same way
    kernel = Path(files['kernelcache']['path'])
    kernel_raw = out_dir / 'kernelcache.raw'
    kernel_raw.write_bytes(img4.payload(kernel.read_bytes()))
    entries = sets.get('kernelcache') or []
    if entries:
        result = apply_patches(kernel_raw.read_bytes(), entries)
        if not result['ok']:
            return {'ok': False, 'reason': 'patch', 'component': 'kernelcache', 'detail': result}
        kernel_patched = out_dir / 'kernelcache.patched'
        kernel_patched.write_bytes(result['data'])
        kernel_how = 'patch-set'
    elif patcher.available():
        kernel_patched = out_dir / 'kernelcache.patched'
        done = patcher.kernel(kernel_raw, kernel_patched)
        if not done['ok'] or not kernel_patched.is_file():
            return {'ok': False, 'reason': 'patch', 'component': 'kernelcache',
                    'detail': done.get('why') or done.get('out', '')[:200]}
        kernel_how = 'external'
    else:
        return {'ok': False, 'reason': 'no-patcher', 'component': 'kernelcache'}

    # 4) wrap everything, carrying the ticket's manifest untouched
    im4m = stamp['manifest']
    written = {}

    def write(key, fourcc, body, description=''):
        target = out_dir / ('%s.img4' % key)
        target.write_bytes(img4.wrap(fourcc, body, manifest=im4m, description=description))
        written[key] = {'path': str(target), 'fourcc': fourcc,
                        'bytes': target.stat().st_size,
                        'sha256': hashlib.sha256(target.read_bytes()).hexdigest()}

    write('ibss', 'ibss', patched['ibss']['path'].read_bytes(), 'iBSS %s' % product_type)
    write('ibec', 'ibec', patched['ibec']['path'].read_bytes(), 'iBEC %s' % product_type)
    write('devicetree', 'rdtr', img4.payload(Path(files['devicetree']['path']).read_bytes()))
    write('kernelcache', 'rkrn', kernel_patched.read_bytes())
    write('ramdisk', 'rdsk', img4.payload(Path(files['ramdisk']['path']).read_bytes()))
    if files.get('trustcache', {}).get('ok'):
        write('trustcache', 'rtsc', Path(files['trustcache']['path']).read_bytes())
    summary = {'product_type': comps['identity']['product_type'],
               'build': comps['identity']['build'], 'version': comps['identity']['version'],
               'chip': comps['identity']['chip'], 'board': comps['identity']['board'],
               'bootargs': bootargs, 'files': written,
               'patched': {k: v['how'] for k, v in patched.items()} | {'kernelcache': kernel_how},
               'patch_set': sets.get('source', ''), 'ticket': stamp['bytes']}
    (out_dir / 'bootchain.json').write_text(json.dumps(summary, indent=1), encoding='utf-8')
    return {'ok': True, 'reason': 'ok', 'bootchain': summary, 'dir': str(out_dir),
            'files': written,
            'notes': ['Подпись не проверяется, потому что загрузчик открыт; манифест перенесён из тикета как есть.',
                      'Сборка требует телефон в DFU: ключ для iBSS и iBEC есть только у него.',
                      'Набор патчей привязан к чипу и сборке; новый iOS требует нового набора и проверки на телефоне.']}


# ------------------------------------------------------------------- stage C: build the ramdisk

# What the reference script grows the image to, and what it uses for the T2. A ramdisk needs room
# for the payload and for the file system's own metadata, not for a whole system.
RAMDISK_SIZE = 210 * 1000 * 1000
T2_SIZE = 127 * 1000 * 1000


def ramdisk(payload, base='', size=None, label='ramdisk', ticket=''):
    """A ramdisk: the base image's own file system, with `payload` merged into it.

    `payload` maps a path to bytes, or to a dict with `link`, `mode` and `data`. `base` is the
    restore ramdisk from the IPSW, or the DMG the technician keeps: its files are carried, so the
    image still holds the system that makes it bootable, and the payload is added on top.

    Without a base the image holds only the payload, which is a file system but not a ramdisk a
    phone can boot: that is reported as a warning rather than refused, because it is exactly what
    a test of the writer needs.
    """
    from pathlib import Path as _Path
    entries, carried, unsupported = {}, 0, []
    base_bytes = b''
    if base:
        try:
            base_bytes = _Path(base).read_bytes() if not isinstance(base, (bytes, bytearray)) else bytes(base)
        except OSError as error:
            return {'ok': False, 'reason': 'unreadable', 'message': str(error)[:200]}
        disk = base_bytes
        if disk[-512:-508] == b'koly':
            try:
                disk = udif.read(disk)
            except udif.ImageError as error:
                return {'ok': False, 'reason': 'image', 'detail': str(error), 'message': str(error)}
        try:
            volume = udif.volume(disk)
        except udif.ImageError:
            return {'ok': False, 'reason': 'apfs',
                    'message': 'Образ не HFS+: с iOS 16.1 рамдиск стал APFS, и записать такой '
                               'образ эта сборка не умеет. Возьмите образ 16.0 или раньше.'}
        try:
            read = hfsplus.read(volume, on_unsupported='report')
        except hfsplus.VolumeError as error:
            return {'ok': False, 'reason': error.reason, 'name': error.name, 'message': str(error)}
        entries = dict(read['entries'])
        carried = len(read['files'])
        unsupported = read['unsupported']
    merged = 0
    for path, value in (payload or {}).items():
        entries[str(path).replace('\\', '/').strip('/')] = value
        merged += 1
    wanted = int(size) if size else max(RAMDISK_SIZE, len(base_bytes))
    try:
        image = hfsplus.build(entries, size=wanted, label=label,
                              compare=(read.get('compare') if base else hfsplus.CATALOG_COMPARE))
    except hfsplus.VolumeError as error:
        return {'ok': False, 'reason': error.reason, 'message': str(error)}
    dmg = udif.write(image)
    result = {'ok': True, 'reason': 'ok', 'image': image, 'dmg': dmg,
              'bytes': len(image), 'dmg_bytes': len(dmg), 'entries': len(entries),
              'carried': carried, 'merged': merged, 'unsupported': unsupported,
              'expanded': list(read.get('expanded') or []) if base else [],
              'notes': []}
    if not base:
        result['notes'].append('Без базового образа в образе только полезная нагрузка: файловая '
                               'система верная, но загружаться телефону в ней не с чего.')
    if result['expanded']:
        result['notes'].append('Сжатые системой файлы распакованы в образе: их содержимое то же, '
                               'место на образе больше.')
    if unsupported:
        result['notes'].append('В базовом образе есть то, что эта сборка не переносит; список в '
                               'поле unsupported.')
    if ticket:
        stamp = ticket_manifest(ticket)
        if not stamp['ok']:
            return {'ok': False, 'reason': 'ticket', 'detail': stamp}
        result['img4'] = img4.wrap('rdsk', dmg, manifest=stamp['manifest'], description=label)
    return result


def write_ramdisk(out_dir, result, name='ramdisk'):
    """Save what `ramdisk` produced, so the technician has the files and not just an answer."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written = {}
    for key, suffix in (('image', '.hfs'), ('dmg', '.dmg'), ('img4', '.img4')):
        body = result.get(key)
        if not body:
            continue
        target = out_dir / (name + suffix)
        target.write_bytes(body)
        written[key] = {'path': str(target), 'bytes': len(body),
                        'sha256': hashlib.sha256(body).hexdigest()}
    summary = {'entries': result.get('entries'), 'carried': result.get('carried'),
               'merged': result.get('merged'), 'bytes': result.get('bytes'),
               'unsupported': result.get('unsupported'), 'files': written}
    (out_dir / 'ramdisk.json').write_text(json.dumps(summary, indent=1), encoding='utf-8')
    return {'ok': True, 'files': written, 'dir': str(out_dir)}


def files_in(folder):
    """The bootchain in a folder, each file placed by the type it declares rather than its name.

    A technician's folder comes from anywhere: a tool's output, a colleague's zip, an older
    build. Reading the type means `iBSS.img4` and `ibss.bin` land in the same place, and a file
    that declares nothing is left out rather than guessed at.
    """
    out = {}
    folder = Path(folder or '')
    if not folder.is_dir():
        return out
    for path in sorted(folder.iterdir()):
        if not path.is_file():
            continue
        try:
            info = img4.read(path.read_bytes())
        except OSError:
            continue
        if info['format'] == 'raw' or not info['type']:
            continue
        for key, _entry, fourcc in COMPONENTS:
            if info['type'] == fourcc and key not in out:
                out[key] = str(path)
    return out
