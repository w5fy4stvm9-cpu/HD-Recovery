"""Install a verified release, or refuse and say why.

The verification is the feature, not a step inside it. Nothing is downloaded until the release's
SHA256SUMS has checked out against the key this build ships (extensions.verified_release_sums,
which runs the same check verify_release.py does), and the bytes that arrive are hashed again
here and compared with the digest that signed file names. A release that does not verify is
never staged and never installed, and the page says it did not verify in those words.

The running program is never replaced. The verified installer is copied into the app's own
update folder with a marker beside it, and the swap happens either from a detached helper after
this process exits or on the next launch, from the copy the technician was told about. A
download that fails or arrives short leaves the current install untouched, because nothing was
written outside the update folder.
"""

import hashlib
import json
import socket
import ssl
import urllib.error
import os
import subprocess
import time
from pathlib import Path

import core as c

ASSET = 'HDRecovery_Setup.exe'
MARKER = 'pending.json'
# A ceiling on the download, so a wrong URL or a hijacked response cannot fill the disk.
LIMIT = 200 * 1024 * 1024
# Inno Setup's own switches: no window, no questions, no restart of the machine. The installer
# replaces the program files; if it fails, the previous version is what remains on disk.
SILENT = ('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART')


def update_dir(root):
    return Path(root or c.DATA) / 'update'


# A disk that cannot take the file is its own answer, not a network failure.
DISK_ERRNOS = {28: 'ENOSPC', 13: 'EACCES', 30: 'EROFS', 1: 'EPERM'}


def x_download_error():
    """The transfer error type, without importing extensions at module load."""
    import extensions
    return extensions.DownloadError


def refusal(error):
    """(reason, detail) for a download that raised.

    One word, download_failed, used to cover every one of these: no DNS, a refused or reset
    connection, a certificate that did not verify, an HTTP error, a timeout, a body that stopped
    halfway, a file over the ceiling and a disk that filled. The kind is what tells the technician
    whether to check his proxy, press the button again, or go to the release page, so the kind is
    the code now, and the exception's own name and text travel beside it in the detail.
    """
    def line(exc):
        text = str(exc).strip()
        return text.splitlines()[0][:200] if text else ''

    cause = error.__cause__ or error
    detail = ('%s: %s' % (type(cause).__name__, line(cause))) if line(cause) else type(cause).__name__
    if isinstance(cause, urllib.error.HTTPError):
        return 'download_http', '%s (HTTP %s %s)' % (detail, cause.code, cause.reason)
    if isinstance(cause, (ssl.SSLError, ssl.CertificateError)):
        return 'download_tls', detail
    if isinstance(cause, (socket.timeout, TimeoutError)):
        return 'download_timeout', detail
    if isinstance(cause, socket.gaierror):
        return 'download_offline', detail
    if isinstance(cause, ValueError):
        return 'download_too_large', ('%s (%s)' % (detail, line(error)) if line(error) else detail)
    if isinstance(cause, x_download_error()):
        return 'download_incomplete', detail
    if isinstance(cause, OSError) and cause.errno in DISK_ERRNOS:
        return 'download_disk', detail
    if isinstance(cause, OSError):
        return 'download_offline', detail
    return 'download_failed', detail


def asset_url(repo, tag, name=ASSET):
    return 'https://github.com/%s/releases/download/%s/%s' % (repo, tag, name)


def _marker_path(root):
    return update_dir(root) / MARKER


def stage(root, tag, repo=c.OFFICIAL_REPO, sums_reader=None, downloader=None, progress=None):
    """Verify the release, download it, verify the bytes, and stage them.

    `sums_reader(tag)` returns (sums_text, role) for a release whose signature checked out.
    `downloader(url, path, limit, report)` streams the asset into `path`, continuing a
    partial file it finds there, and returns {'bytes','resumed_from','sha256'}. Both are
    injectable so the refusals can be tested without a network, and both default to the real
    functions.

    `progress(info)` is called with the phase and the bytes as the work moves, which is what
    the page draws its bar from. A download that breaks keeps its partial file, so pressing
    the button again asks the server for the rest instead of the whole installer.
    """
    import extensions as x

    def say(phase, done=0, total=None, **extra):
        if progress:
            progress({'phase': phase, 'done': done, 'total': total, **extra})

    if not tag or not str(tag).strip():
        return {'ok': False, 'reason': 'no_release', 'detail': ''}
    tag = str(tag).strip()
    sums_reader = sums_reader or (lambda t: x.verified_release_sums(t))
    downloader = downloader or x.download_to
    say('sums')
    try:
        sums_text, role = sums_reader(tag)
    except Exception as error:  # noqa: BLE001 - a signature that does not check out is a refusal
        return {'ok': False, 'reason': 'not_verified', 'detail': str(error)[:200]}
    expected = x.sums_entry(sums_text, ASSET)
    if not expected:
        return {'ok': False, 'reason': 'no_asset_in_sums', 'detail': ASSET}
    url = asset_url(repo, tag)
    folder = update_dir(root)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / ASSET
    part = folder / (ASSET + '.part')
    sidecar = folder / (ASSET + '.part.json')
    # A tail left by a different release is not this file's beginning, so it is not kept.
    try:
        previous = json.loads(sidecar.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        previous = {}
    if not isinstance(previous, dict) or previous.get('url') != url:
        part.unlink(missing_ok=True)
    try:
        sidecar.write_text(json.dumps({'url': url, 'tag': tag}), encoding='utf-8')
    except OSError:
        pass
    try:
        got = downloader(url, part, LIMIT, report=say)
    except Exception as error:  # noqa: BLE001 - a failed download is a refusal, not a crash
        reason, detail = refusal(error)
        return {'ok': False, 'reason': reason, 'detail': detail}
    if got.get('sha256') != expected:
        # A resumed file can be a splice of two builds, so a mismatch after a resume gets one
        # clean fetch of the whole file before the release is refused.
        if got.get('resumed_from'):
            part.unlink(missing_ok=True)
            say('restart')
            try:
                got = downloader(url, part, LIMIT, report=say)
            except Exception as error:  # noqa: BLE001
                reason, detail = refusal(error)
                return {'ok': False, 'reason': reason, 'detail': detail}
        if got.get('sha256') != expected:
            part.unlink(missing_ok=True)
            sidecar.unlink(missing_ok=True)
            return {'ok': False, 'reason': 'digest_mismatch',
                    'detail': '%s != %s' % (got.get('sha256'), expected)}
    size = got.get('bytes') or 0
    say('verify', size, size)
    try:
        os.replace(part, target)
        sidecar.unlink(missing_ok=True)
    except OSError as error:
        part.unlink(missing_ok=True)
        return {'ok': False, 'reason': 'stage_failed', 'detail': str(error)[:200]}
    marker = {'tag': tag, 'path': str(target), 'sha256': expected, 'size': size,
              'signed_by': role, 'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    _marker_path(root).write_text(json.dumps(marker, ensure_ascii=False, indent=1), encoding='utf-8')
    return {'ok': True, 'reason': '', 'tag': tag, 'path': str(target), 'sha256': expected,
            'size': size, 'signed_by': role, 'resumed_from': got.get('resumed_from') or 0}


def pending(root):
    """The staged update, if the file is still there and still hashes to what was verified."""
    marker = _marker_path(root)
    try:
        data = json.loads(marker.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    path = Path(data.get('path') or '')
    try:
        if not path.is_file():
            marker.unlink(missing_ok=True)
            return None
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None
    if digest != data.get('sha256'):
        marker.unlink(missing_ok=True)
        return None
    return data


def clear_pending(root):
    """Forget the staged update, the copy, and any half-downloaded part. The install is untouched."""
    data = pending(root)
    folder = update_dir(root)
    removed = []
    if data:
        try:
            Path(data['path']).unlink(missing_ok=True)
            removed.append(data['path'])
        except OSError:
            pass
    _marker_path(root).unlink(missing_ok=True)
    # The part file is a download in progress or a download that broke. "Later" means forget
    # it, so the next attempt starts from zero and nothing half-arrived is left on the disk.
    for leftover in (folder / (ASSET + '.part'), folder / (ASSET + '.part.json')):
        try:
            leftover.unlink(missing_ok=True)
        except OSError:
            pass
    try:
        folder.rmdir()
    except OSError:
        pass
    return {'ok': True, 'removed': removed}


def install_command(path):
    """The detached helper that installs after this process has exited.

    The pause is not politeness: the installer must not start while the exe it replaces is
    still running, and this process closes immediately after the helper is spawned.
    """
    return ('/c ping -n 4 127.0.0.1 >nul & start "" /wait "%s" %s'
            % (str(path), ' '.join(SILENT)))


def launch(path, spawn=None):
    """Start the installer detached from this process, and say exactly what was started."""
    target = Path(str(path))
    if not target.is_file():
        return {'ok': False, 'reason': 'not_staged', 'detail': str(target)}
    command = install_command(target)
    try:
        if spawn is not None:
            spawn(command)
        else:
            flags = getattr(subprocess, 'DETACHED_PROCESS', 0) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
            subprocess.Popen(['cmd.exe', command], creationflags=flags, close_fds=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
    except Exception as error:  # noqa: BLE001
        return {'ok': False, 'reason': 'spawn_failed', 'detail': str(error)[:200]}
    return {'ok': True, 'reason': '', 'command': command, 'path': str(target)}
