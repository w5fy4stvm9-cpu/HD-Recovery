"""The phone's own media files: list a folder, copy files off it, and nothing else.

AFC is the file service a normal, unlocked, trusted iPhone offers to a paired computer.
It is the same service Finder and iTunes use to show the phone's storage, and it needs no
exploit, no jailbreak and no pairing bypass: a phone that is not trusted simply refuses the
session, and the answer says so instead of showing an empty folder.

The tool is `afcclient` from libimobiledevice, LGPL-2.1, shipped as its own exe beside the
DLLs in the engine payload and named in the notices. Nothing here links against it and no
GPL code is involved.

Read and copy only. This module builds the command list, and the only verbs it can emit are
`ls` and `get`: there is no code path that writes, renames, creates or deletes anything on
the phone. That is a property of the module, not of the caller, and test_devicefiles checks
it by running the builder against hostile input.

Two limits worth stating plainly, because they are the tool's and not ours:
  * afcclient splits a command line on spaces, so a file whose own name contains a space is
    listed but cannot be fetched by name. It is reported as unsupported rather than skipped
    silently.
  * the media service shows /var/mobile/Media. The crash reports and the app data live
    elsewhere and are read by their own services.
"""
import re
import subprocess
from pathlib import Path

import core as c
from i18n import t

TOOL = 'afcclient'
# The listing afcclient prints for `ls -l`: mode, links, owner, group, size, date, name.
# The name is taken as the rest of the line because it may contain spaces; everything
# before it is fixed width and is what the regex pins down.
LINE = re.compile(r'^([dlbcps-][rwxsStT-]{9})\s+(\d+)\s+(\S+)\s+(\S+)\s+(\d+)\s+'
                  r'(\d{2} \w{3} \d{4} \d{2}:\d{2}:\d{2}) (.*)$')
ANSI = re.compile(r'\x1b\[[0-9;]*m')
MAX_ENTRIES = 2000
MAX_FILE = 4 * 1024 ** 3
MAX_TOTAL = 32 * 1024 ** 3


def available(root):
    """Whether this engine carries afcclient. An older payload does not, and says so."""
    return (Path(root) / 'deps/bin' / (TOOL + '.exe')).is_file()


def _tool(root):
    p = Path(root) / 'deps/bin' / (TOOL + '.exe')
    c.require(p.is_file(), t('В движке нет afcclient: файлы телефона этим движком не читаются. Соберите движок заново.'))
    return p


def _clean(path):
    """One remote path, refused unless it is absolute and free of anything a line can carry."""
    text = str(path or '/').strip()
    c.require(text.startswith('/'), t('Путь на телефоне должен начинаться с «/».'))
    c.require('\n' not in text and '\r' not in text and '\x00' not in text,
              t('В пути недопустимый символ.'))
    return text


def script(commands):
    """The stdin afcclient reads: one command per line, then quit.

    Kept as a function of its own so the tests can prove that no caller, however it is
    fed, can produce a line that is not `ls` or `get`.
    """
    lines = []
    for command in commands:
        verb, _, rest = str(command).partition(' ')
        c.require(verb in ('ls', 'get'), t('Недопустимая команда для файлов телефона: {verb}.', verb=verb))
        c.require('\n' not in rest and '\r' not in rest, t('В команде недопустимый символ.'))
        lines.append((verb + ' ' + rest).strip())
    lines.append('quit')
    return '\n'.join(lines) + '\n'


def _run(root, udid, commands, timeout=120):
    """Spawn afcclient with the script on stdin and return its combined output."""
    tool = _tool(root)
    args = [str(tool), '-u', str(udid)]
    env = c.env_for(root)
    try:
        done = subprocess.run(args, input=script(commands).encode('utf-8'), env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              timeout=timeout, creationflags=c.NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise ValueError(t('Телефон не ответил за {n} секунд. Проверьте кабель и повторите.', n=timeout)) from None
    except FileNotFoundError:
        raise ValueError(t('Не удалось запустить afcclient: файл не найден.')) from None
    return done.returncode, done.stdout.decode('utf-8', errors='replace')


def _failure(text):
    """The tool's own refusal line, so the card can name what the phone said."""
    for line in (text or '').splitlines():
        clean = ANSI.sub('', line).strip()
        if clean.lower().startswith('afcclient:') or 'Failed to' in clean:
            return clean[:300]
    return ''


def listdir(root, udid, path='/'):
    """One folder: name, kind, size, modification time. Nothing is read from the files."""
    remote = _clean(path)
    rc, out = _run(root, udid, ['ls -l ' + remote], timeout=90)
    rows = []
    for line in (out or '').splitlines():
        clean = ANSI.sub('', line).rstrip()
        found = LINE.match(clean)
        if not found:
            continue
        mode, links, owner, group, size, when, name = found.groups()
        if name in ('.', '..'):
            continue
        try:
            stamp = int(__import__('datetime').datetime.strptime(when, '%d %b %Y %H:%M:%S').timestamp())
        except ValueError:
            stamp = 0
        base = remote.rstrip('/')
        rows.append({'name': name, 'path': (base + '/' + name) if base else '/' + name,
                     'dir': mode.startswith('d'), 'size': int(size), 'mtime': stamp})
    if not rows:
        told = _failure(out)
        # An empty answer and a refused one are different things: a phone that is locked or
        # not trusted must not read as "this folder is empty".
        c.require(rc == 0 and not told,
                  t('Телефон не отдал список файлов: {why}', why=told or t('afcclient завершился с кодом {rc}.', rc=rc)))
    rows.sort(key=lambda r: (not r['dir'], r['name'].lower()))
    return rows[:MAX_ENTRIES]


def fetchable(name):
    """afcclient splits on spaces, so a name with a space cannot be fetched by name."""
    return bool(name) and ' ' not in name


def pull(root, udid, files, dest, timeout=600):
    """Copy the named files off the phone into dest. Read only, on both sides.

    The caller passes paths the listing produced. Every one is checked again here, and a
    name afcclient cannot address is reported instead of being attempted and half-copied.
    """
    folder = Path(dest)
    folder.mkdir(parents=True, exist_ok=True)
    wanted, refused = [], []
    for item in files or ():
        remote = _clean(item)
        if not fetchable(Path(remote).name):
            refused.append({'path': remote, 'why': t('в имени пробел: afcclient не умеет такое имя')})
            continue
        wanted.append(remote)
    c.require(wanted, t('Нечего копировать: все выбранные файлы с пробелом в имени, а afcclient такое имя не отдаёт.'))
    c.require(len(wanted) <= MAX_ENTRIES, t('Слишком много файлов за один раз: {n}.', n=len(wanted)))
    commands = ['get %s %s' % (remote, str(folder / Path(remote).name)) for remote in wanted]
    rc, out = _run(root, udid, commands, timeout=timeout)
    copied, total = [], 0
    for remote in wanted:
        local = folder / Path(remote).name
        if local.is_file():
            size = local.stat().st_size
            total += size
            copied.append({'path': remote, 'name': local.name, 'size': size, 'local': str(local)})
        else:
            refused.append({'path': remote, 'why': t('телефон не отдал файл')})
    if not copied:
        told = _failure(out)
        raise ValueError(t('Ни один файл не скопирован: {why}', why=told or t('afcclient завершился с кодом {rc}.', rc=rc)))
    return {'folder': str(folder), 'files': copied, 'count': len(copied), 'bytes': total,
            'skipped': refused, 'exit': rc, 'tool': TOOL}
