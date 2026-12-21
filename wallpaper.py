"""The phone's own home-screen wallpaper, read once and kept on this computer.

The image is the customer's screen, and the technician recognises a phone by it faster than by
its model number. It is served by SpringBoard over the lockdown service
`com.apple.springboardservices`; the engine carries a small tool that asks for it
(`tools/wallpaper_fetch.c`, built by `build_engine.sh`), and this module runs that tool and
keeps what came back.

Three rules decide everything here:

  * It reads. The tool sends two read commands and nothing else: there is no setter for a
    wallpaper in this program, and none in libimobiledevice either.
  * It never fails loudly. A phone that is locked, unpaired, in Recovery or older than the
    service gets the plain outline the card already drew, and the reason goes to the log,
    where explanations belong. Nothing on the card explains why there is no picture.
  * A phone that has no wallpaper is not an error. The card shows the outline, the log says
    nothing it does not need to.

What it costs: one process and one round trip, only when a phone is connected in Normal mode.
The file is cached under the serial, so repainting the card does not ask the phone again.
"""
import hashlib
import os
from pathlib import Path

import core as c

# The tool the engine carries. A build without it answers 'no-tool', and the card keeps its
# outline: an engine from before this feature must not stop the page from drawing.
TOOL = 'wallpaper_fetch.exe'

# The PNG signature, and the ceiling: a phone wallpaper is a few megabytes, and anything past
# this is not one.
PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'
MAX_BYTES = 16 * 1024 * 1024

# Why there is no picture. These are catalogue keys: the log line is read in the technician's
# language like every other sentence the program writes.
REASONS = {
    'no-tool': 'Инструмент обоев не установлен: движок старше этой возможности. Подготовьте движок заново.',
    'no-device': 'Обоев нет: телефон не ответил в обычном режиме.',
    'not-paired': 'Обоев нет: телефон заблокирован или не доверяет этому компьютеру.',
    'no-service': 'Обоев нет: в этом режиме у телефона нет SpringBoard.',
    'no-image': 'Обоев нет: телефон ответил, но картинки в ответе не было.',
    'write-failed': 'Обоев нет: файл не записался.',
    'bad-usage': 'Обоев нет: инструмент вызван неправильно.',
    'error': 'Обоев нет: инструмент завершился с ошибкой.',
}

# The tool's exit code, as the reason it stands for.
BY_CODE = {
    2: 'no-device',
    3: 'not-paired',
    4: 'no-service',
    5: 'no-image',
    6: 'write-failed',
    7: 'bad-usage',
}


def tool(root):
    """The wallpaper tool in this engine, or None."""
    path = Path(str(root or '')) / 'deps' / 'bin' / TOOL
    return path if path.is_file() else None


def cache_name(udid, data):
    """The cached file's name: this phone, and this image.

    The hash is in the name so a repaint never shows yesterday's picture out of a cache, and
    so two phones on the same computer never overwrite each other.
    """
    serial = str(udid or '').strip()
    digest = hashlib.sha256(data).hexdigest()[:10]
    safe = ''.join(ch for ch in serial if ch.isalnum() or ch in '-_')[:40] or 'phone'
    return 'wallpaper-%s-%s.png' % (safe, digest)


def keep(folder, name, data):
    """Write the image under its name and drop this phone's older ones."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    tmp = folder / (name + '.tmp')
    tmp.write_bytes(data)
    os.replace(tmp, path)
    serial = name.split('-')[1] if name.count('-') >= 2 else ''
    for old in folder.glob('wallpaper-*.png'):
        if old.name != name and serial and old.name.startswith('wallpaper-%s-' % serial):
            try:
                old.unlink()
            except OSError:
                pass
    return path


def card(root, udid, folder, runner=None, timeout=25):
    """{'state': 'ok', 'file': name, 'bytes': n} or {'state': 'none', 'reason': key}.

    `runner` is injected for tests: anything that takes (argv, timeout) and returns
    (code, stdout, stderr). The real one is a subprocess.
    """
    path = tool(root)
    if not path:
        return {'state': 'none', 'reason': 'no-tool'}
    if not str(udid or '').strip():
        return {'state': 'none', 'reason': 'no-device'}
    folder = Path(folder)
    stem = ''.join(ch for ch in str(udid) if ch.isalnum() or ch in '-_')[:40]
    out = folder / ('wallpaper-%s.pending.png' % stem)
    folder.mkdir(parents=True, exist_ok=True)
    argv = [str(path), '-o', str(out), '-u', str(udid), '-k', 'homescreen']
    if runner is None:
        import subprocess
        def runner(args, timeout):
            done = subprocess.run(args, capture_output=True, timeout=timeout)
            return done.returncode, done.stdout or b'', done.stderr or b''
    try:
        code, _stdout, stderr = runner(argv, timeout)
    except Exception as error:  # noqa: BLE001 - a tool that will not run is a reason, not a fault
        _drop(out)
        return {'state': 'none', 'reason': 'error', 'detail': str(error)[:200]}
    if code != 0:
        _drop(out)
        return {'state': 'none', 'reason': BY_CODE.get(int(code), 'error'),
                'detail': _last_status(stderr)}
    try:
        data = out.read_bytes()
    except OSError:
        return {'state': 'none', 'reason': 'no-image'}
    finally:
        _drop(out)
    if not data or len(data) > MAX_BYTES or not data.startswith(PNG_SIGNATURE):
        return {'state': 'none', 'reason': 'no-image'}
    name = cache_name(udid, data)
    keep(folder, name, data)
    return {'state': 'ok', 'file': name, 'bytes': len(data)}


def _drop(path):
    try:
        Path(path).unlink()
    except OSError:
        pass


def _last_status(stderr):
    """The tool's own last STATUS line, for the log. Never the whole trace."""
    text = stderr.decode('utf-8', 'replace') if isinstance(stderr, bytes) else str(stderr or '')
    lines = [line.strip()[len('STATUS: '):] for line in text.splitlines()
             if line.strip().startswith('STATUS: ')]
    return (lines[-1] if lines else '')[:200]
