"""A T2 or Apple Silicon Mac on the bench: what is cabled, which firmware, and one restore.

Two facts decide whether a technician can use this page, so both are said before the
buttons rather than after a failure:

  * Putting one of these Macs into DFU needs a USB-PD VDM conversation with its port
    controller. Windows cannot do that in software: the Mac has to be put into DFU by a
    USB-PD dongle on the cable (restorekit's open hardware, or any VDM-capable one). With no
    dongle the Mac never appears, and the page says exactly that instead of reporting a
    device as missing.
  * The restore is not ours. It is restorekit (fcjr, Apache-2.0). On Windows the published
    binary statically links the usbmuxd daemon, which is GPL-3.0-or-later, so that binary is
    GPL-3.0 as a whole. That is why nothing here bundles it: this module starts a copy the
    technician installed, as a separate process, the same way the app starts
    idevicerestore.exe. docs/mac-restore.md carries the evidence and what bundling would
    still require.

What this module can do by itself, without restorekit: read what Windows enumerated on USB
from the registry, so "nothing is cabled" and "cabled with no driver bound" are two different
answers, and read a local .ipsw's own BuildManifest so the file is identified by its contents
rather than by its name.

What it never does: no bypass, no activation or lock work, no custom firmware, no exploit
flags. The only two commands it can build are restorekit's `restore` and `revive`.
"""
import json
import os
import re
import shutil
import subprocess
import time
import zipfile
import plistlib
from pathlib import Path

import core as c
from i18n import t

# The command-line build only. On Windows the desktop app's own binary is installed as
# `restorekit.exe` (release-app.yml) and the CLI ships beside it as `restorekit-cli.exe`
# (release.yml, x86_64-pc-windows-gnullvm); starting the GUI with a subcommand would open a
# window and never answer, so it is not a candidate here.
TOOL_NAMES = ('restorekit-cli.exe', 'restorekit-cli')
ACTIONS = ('restore', 'revive')
# Apple's USB product IDs, as restorekit's own driver module lists them
# (crates/restorekit/src/driver.rs, APPLE_VID 0x05ac): 0x1227 is DFU for every device that
# has one, including a T2 or Apple Silicon Mac; 0x1280..0x1283 are the recovery modes; 0x1881
# is the dongle's own Debug USB (KIS) interface, which is the host side, not a target.
APPLE_VID = '05AC'
USB_KINDS = {0x1227: 'dfu', 0x1280: 'recovery', 0x1281: 'recovery', 0x1282: 'recovery',
             0x1283: 'recovery', 0x1881: 'kis'}
# Tokens this module must never put on a command line, whatever a caller passes. They are
# checked in test_macrestore against hostile input, not merely avoided here.
FORBIDDEN = ('--custom', '--pwn', '--ignore-errors', '--no-input', '-c', '-p')
MAC_MODEL = re.compile(r'^(Mac|iBridge)[A-Za-z]*\d+,\d+$')
ECID = re.compile(r'^0x[0-9a-fA-F]{1,16}$')


def find_tool(configured='', extra=()):
    """The restorekit program on this machine, or None. Nothing is downloaded here."""
    for candidate in [configured, *extra]:
        text = str(candidate or '').strip()
        if not text:
            continue
        path = Path(text)
        if path.is_file():
            return path
    for folder in (c.DATA / 'restorekit', c.BASE):
        for name in TOOL_NAMES:
            path = Path(folder) / name
            if path.is_file():
                return path
    for name in TOOL_NAMES:
        found = shutil.which(name)
        if found:
            return Path(found)
    return None


def _json_object(text):
    """The last line of output that is a JSON object with a device list.

    restorekit prints one object on stdout, but a Windows loader warning or a driver notice
    can arrive on the same stream, so the parse takes the last line that parses rather than
    the whole output.
    """
    for line in reversed((text or '').splitlines()):
        line = line.strip()
        if not line.startswith('{') or 'devices' not in line:
            continue
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict) and 'devices' in value:
            return value
    return None


def list_devices(tool, timeout=40):
    """What restorekit sees on USB now, as its own JSON says it."""
    rc, out = c.command([str(tool), '--json', 'list'], None, timeout)
    payload = _json_object(out)
    if payload is None:
        raise ValueError(t('restorekit вернул не JSON: {why}',
                           why=(out or '').strip()[-300:] or t('пустой ответ')))
    return payload, rc


def _model(device):
    """The model identifier restorekit resolved, or '' when it could not resolve one."""
    identity = device.get('identity') or {}
    if isinstance(identity, dict):
        return str(identity.get('identifier') or '')
    return ''


def mac_devices(payload):
    """Only the Macs in restorekit's list: iPhones and iPads are other pages' work."""
    found = []
    for device in (payload or {}).get('devices') or []:
        if not isinstance(device, dict):
            continue
        model = _model(device)
        if not MAC_MODEL.match(model):
            continue
        found.append({'name': str(device.get('name') or device.get('product') or model),
                      'model': model,
                      'mode': str(device.get('mode') or '').lower(),
                      'mode_label': str(device.get('mode_label') or device.get('mode') or ''),
                      'ecid': device.get('ecid'),
                      'serial': str(device.get('srnm') or device.get('serial') or ''),
                      'driver_ready': bool(device.get('driver_ready')),
                      'connection': str(device.get('connection') or ''),
                      'via_dongle': bool(device.get('via_dongle'))})
    return found


def _read_enum():
    """(instance, service) for every USB device Windows enumerated. Empty off Windows.

    The registry is the one view that does not need a working driver: the entry appears as
    soon as Windows sees the device, so this can tell a Mac that is not cabled from one that
    is cabled and cannot be opened.
    """
    if os.name != 'nt':
        return []
    import winreg
    rows = []
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Enum\USB')
    except OSError:
        return []
    index = 0
    while True:
        try:
            name = winreg.EnumKey(root, index)
        except OSError:
            break
        index += 1
        if not name.upper().startswith('VID_'):
            continue
        try:
            key = winreg.OpenKey(root, name)
        except OSError:
            continue
        sub = 0
        while True:
            try:
                instance = winreg.EnumKey(key, sub)
            except OSError:
                break
            sub += 1
            service = ''
            try:
                with winreg.OpenKey(key, instance) as leaf:
                    try:
                        service, _ = winreg.QueryValueEx(leaf, 'Service')
                    except OSError:
                        service = ''
            except OSError:
                service = ''
            rows.append((name + '\\' + instance, str(service or '')))
    return rows


def usb_apple(read=None):
    """Apple USB devices Windows has enumerated, with the driver bound to each."""
    found = []
    for instance, service in (read() if read else _read_enum()):
        match = re.search(r'VID_([0-9A-Fa-f]{4})&PID_([0-9A-Fa-f]{4})', str(instance))
        if not match or match.group(1).upper() != APPLE_VID:
            continue
        pid = int(match.group(2), 16)
        found.append({'pid': pid, 'pid_hex': '0x%04X' % pid, 'instance': str(instance),
                      'service': str(service or ''), 'kind': USB_KINDS.get(pid, 'other')})
    found.sort(key=lambda row: (row['kind'] != 'dfu', row['pid']))
    return found


def ipsw(path):
    """What a local .ipsw is, read from its own BuildManifest and nothing else.

    A Mac IPSW is recognised by the one field idevicerestore itself reads to choose the
    macOS restore path: Info.MacOSVariant on a build identity (src/restore.c,
    extract_macos_variant). An iPhone or iPad IPSW does not carry it, so it is refused here
    instead of failing halfway through a restore.
    """
    target = Path(str(path or ''))
    c.require(target.is_file() and target.suffix.lower() == '.ipsw',
              t('Выберите оригинальный файл IPSW.'))
    try:
        with zipfile.ZipFile(target) as archive:
            names = archive.namelist()
            c.require('BuildManifest.plist' in names,
                      t('Это не IPSW для Mac: в BuildManifest нет MacOSVariant.'))
            manifest = plistlib.loads(archive.read('BuildManifest.plist'))
    except zipfile.BadZipFile:
        raise ValueError(t('Файл не читается как IPSW: это не zip-архив Apple.')) from None
    except plistlib.InvalidFileException:
        raise ValueError(t('BuildManifest в этом IPSW не читается.')) from None
    identities = [item for item in (manifest.get('BuildIdentities') or [])
                  if isinstance(item, dict)]
    variants = sorted({str((item.get('Info') or {}).get('MacOSVariant') or '')
                       for item in identities} - {''})
    c.require(variants, t('Это не IPSW для Mac: в BuildManifest нет MacOSVariant.'))
    models = sorted({str(value) for value in (manifest.get('SupportedProductTypes') or [])
                     if MAC_MODEL.match(str(value))})
    return {'path': str(target),
            'version': str(manifest.get('ProductVersion') or ''),
            'build': str(manifest.get('ProductBuildVersion') or ''),
            'models': models,
            'variants': variants,
            'size': target.stat().st_size}


def _ecid(value):
    """One unambiguous hex ECID, from the forms restorekit itself accepts.

    A bare all-digit string is decimal to restorekit (its parse_ecid tries decimal first for
    digits), so it is converted here rather than prefixed, which would read "12345" as
    0x12345 and target a different Mac.
    """
    if isinstance(value, int) and not isinstance(value, bool):
        c.require(0 < value <= 0xFFFFFFFFFFFFFFFF,
                  t('ECID этого Mac прочитан не был: выберите его в списке устройств.'))
        return '0x%x' % value
    text = str(value if value is not None else '').strip()
    if re.fullmatch(r'[0-9]+', text):
        c.require(0 < int(text, 10) <= 0xFFFFFFFFFFFFFFFF,
                  t('ECID этого Mac прочитан не был: выберите его в списке устройств.'))
        return '0x%x' % int(text, 10)
    if not text.lower().startswith('0x'):
        text = '0x' + text
    c.require(ECID.match(text),
              t('ECID этого Mac прочитан не был: выберите его в списке устройств.'))
    return text


def command_for(action, tool, path, ecid):
    """The exact command line for one restore or one revive. Nothing else can be built.

    restorekit's own options are used as published: `restore` erases (its --yes skips the
    prompt this page has already shown), `revive` reinstalls firmware and keeps user data.
    No exploit, custom-firmware or ignore-errors option is ever emitted.
    """
    c.require(action in ACTIONS, t('Неизвестное действие: {action}.', action=str(action)))
    c.require(tool and Path(str(tool)).is_file(), t('restorekit не найден. Установите его и нажмите «Проверить снова».'))
    text = _ecid(ecid)
    info = ipsw(path)
    args = [str(tool), '--json', action, '--ipsw', info['path'], '--ecid', text]
    if action == 'restore':
        args.append('--yes')
    for token in args:
        c.require(token not in FORBIDDEN, t('Недопустимый параметр: {token}.', token=token))
    return args


def model_refusal(info, model):
    """The sentence for an IPSW built for other Macs, or '' when it fits or cannot be told."""
    if not info.get('models') or not model:
        return ''
    if model in info['models']:
        return ''
    return t('IPSW собран для {model}, а подключён {device}.',
             model=', '.join(info['models'][:4]), device=model)


def _event(line):
    """(name, fields) for one NDJSON line restorekit printed, or ('', {}) for anything else.

    restorekit serialises its progress enum with serde's default representation, so a line
    looks like {"RestoreStep":{"step":3,"name":"...","progress":0.5}}. Both that and a
    tagged {"event":..} shape are accepted, because a report must not depend on which one a
    future release picks.
    """
    text = (line or '').strip()
    if not text.startswith('{'):
        return '', {}
    try:
        value = json.loads(text)
    except ValueError:
        return '', {}
    if not isinstance(value, dict):
        return '', {}
    if isinstance(value.get('event'), str):
        fields = dict(value)
        return fields.pop('event'), fields
    for key, inner in value.items():
        if isinstance(inner, dict):
            return str(key), dict(inner)
        return str(key), {}
    return '', {}


def run(action, tool, path, ecid, folder, timeout=10800, spawn=None, on_step=None, confirmed=False):
    """Run one restore or revive, keep every line, and report exactly what happened.

    The command line is the only thing handed to the process: no shell, so a path with a
    space or a quote is one argument and cannot become a second command.
    """
    c.require(action != 'restore' or confirmed,
              t('Restore стирает диск этого Mac. Данные вернуть нельзя. Нажмите «Стереть и восстановить» ещё раз, чтобы подтвердить.'))
    args = command_for(action, tool, path, ecid)
    work = Path(folder)
    work.mkdir(parents=True, exist_ok=True)
    log = work / ('%s-%s.ndjson' % (action, time.strftime('%Y%m%d-%H%M%S')))
    started = time.time()
    steps = []
    last = ''
    env = c.env_for(c.BASE)
    handle = open(log, 'wb')
    try:
        proc = (spawn or _spawn)(args, env)
        for raw in proc.stdout:
            handle.write(raw if isinstance(raw, bytes) else str(raw).encode('utf-8', 'replace'))
            handle.flush()
            line = raw.decode('utf-8', 'replace') if isinstance(raw, bytes) else str(raw)
            name, fields = _event(line)
            if name:
                steps.append({'event': name, **{k: v for k, v in fields.items() if k != 'device'}})
                if name in ('RestoreStep', 'DeviceOperation') and fields.get('name'):
                    last = str(fields['name'])
                    if on_step:
                        on_step(last, fields.get('progress'))
            elif line.strip():
                last = line.strip()[:300]
        code = proc.wait()
    finally:
        handle.close()
    seconds = int(time.time() - started)
    result = {'action': action, 'argv': args, 'exit': code, 'steps': steps,
              'step_count': len(steps), 'last': last, 'seconds': seconds,
              'minutes': max(1, round(seconds / 60)),
              'log': str(log), 'summary': str(work / ('%s-%s.txt' % (action, time.strftime('%Y%m%d-%H%M%S'))))}
    Path(result['summary']).write_text(summary(result), encoding='utf-8')
    return result


def _spawn(args, env):
    """Start restorekit with no console window and its output on one pipe."""
    return subprocess.Popen([str(item) for item in args], env=env, cwd=str(c.DATA),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, creationflags=c.NO_WINDOW)


def summary(result):
    """The report as text, so it travels with the log and outlives this window."""
    lines = [t('Действие: {action}', action=result.get('action', '')),
             t('Команда: {argv}', argv=' '.join(result.get('argv') or [])),
             t('Код выхода: {rc}', rc=result.get('exit')),
             t('Шагов: {n}', n=result.get('step_count', 0)),
             t('Время: {minutes} мин', minutes=result.get('minutes', 0)),
             t('Последний шаг: {last}', last=result.get('last') or t('нет')),
             t('Журнал: {log}', log=result.get('log', ''))]
    return '\n'.join(lines) + '\n'


def verdict(payload, usb, tool):
    """One sentence for the page: what is on the bench and what stands in the way.

    The order is deliberate. A missing program is not a missing Mac; a Mac Windows can see
    but cannot open is not a Mac that is absent; and a Mac that is simply not in DFU says so
    rather than being called missing.
    """
    if not tool:
        return {'state': 'notool', 'text': t('restorekit не найден. Установите его и нажмите «Проверить снова».'),
                'hint': t('Перевести Mac в DFU с Windows может только аппаратный ключ USB-PD: программно это невозможно, и без ключа Mac в DFU не появится.')}
    macs = mac_devices(payload)
    dfu = [item for item in macs if item['mode'] == 'dfu']
    if dfu:
        return {'state': 'dfu', 'text': t('Mac в DFU: {name}, ECID {ecid}, драйвер готов.',
                                          name=dfu[0]['name'],
                                          ecid=('0x%x' % dfu[0]['ecid']) if dfu[0]['ecid'] else t('нет')), 'hint': ''}
    if macs:
        return {'state': 'nomode', 'text': t('Этот Mac не в DFU: {mode}. Восстановление начинается только из DFU.',
                                             mode=macs[0]['mode_label'] or macs[0]['mode'] or t('неизвестно')), 'hint': ''}
    apple = [row for row in usb if row['kind'] in ('dfu', 'recovery')]
    if apple and not apple[0]['service']:
        return {'state': 'nodriver', 'text': t('Windows видит устройство Apple VID 05AC PID {pid}, но драйвер к нему не привязан. Привяжите WinUSB командой restorekit setup-driver и проверьте снова.',
                                               pid=apple[0]['pid_hex']),
                'hint': t('Перевести Mac в DFU с Windows может только аппаратный ключ USB-PD: программно это невозможно, и без ключа Mac в DFU не появится.')}
    if apple:
        return {'state': 'notlisted', 'text': t('Windows видит устройство Apple VID 05AC PID {pid} с драйвером {driver}, а restorekit его не перечислил. Нажмите «Проверить снова»; если оно не появится, закройте iTunes и повторите.',
                                                pid=apple[0]['pid_hex'], driver=apple[0]['service']),
                'hint': t('Перевести Mac в DFU с Windows может только аппаратный ключ USB-PD: программно это невозможно, и без ключа Mac в DFU не появится.')}
    return {'state': 'absent', 'text': t('Windows не видит ни одного устройства Apple на USB.'),
            'hint': t('Перевести Mac в DFU с Windows может только аппаратный ключ USB-PD: программно это невозможно, и без ключа Mac в DFU не появится.')}


def words():
    """The few words the page itself puts around a device, so the page holds no language.

    The page is script, not markup, and a sentence written there would be shown in the
    language the file was written in whatever the technician chose.
    """
    return {'mode': t('Режим'), 'driver': t('драйвер'), 'ready': t('готов'),
            'nobind': t('не привязан'), 'none': t('нет'), 'empty': t('Mac в DFU не найден.'),
            'busy': t('Идёт операция: дождитесь её завершения.'),
            'pick': t('Выберите файл IPSW для Mac.'),
            'confirm': t('Restore стирает диск этого Mac. Данные вернуть нельзя. Нажмите «Стереть и восстановить» ещё раз, чтобы подтвердить.')}


def state(tool_path='', read=None):
    """Everything the page needs before a button is pressed."""
    tool = find_tool(tool_path)
    usb = usb_apple(read)
    payload = {'devices': []}
    error = ''
    if tool:
        try:
            payload, _rc = list_devices(tool)
        except ValueError as failure:
            error = str(failure)
    answer = verdict(payload, usb, tool)
    return {'tool': str(tool) if tool else '', 'found': bool(tool), 'error': error,
            'usb': usb, 'macs': mac_devices(payload), 'devices': len(payload.get('devices') or []),
            'state': answer['state'], 'text': answer['text'], 'hint': answer['hint'],
            'words': words()}
