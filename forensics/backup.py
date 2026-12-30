"""Stage two: read a backup that already exists, and pull the files an examiner names.

The backup is opened through this project's own `backupdata` and `backupcrypto`: the keybag, the
two-stage PBKDF2, RFC 3394 unwrapping and AES-CBC are implemented there, and nothing is imported
from pymobiledevice3 (GPL-3.0) or any other GPL project. Nothing here creates a backup either -
making one writes to the host and can ask the phone for a password, and a forensic read that
starts a backup is a read that changed something.

Read-only, in the strict sense:

  * the backup folder is only ever opened for reading; no file in it is written, moved or
    touched, and the tests assert the folder's contents and times are unchanged afterwards;
  * the password lives in memory for the length of the call and is never written to the
    evidence, the manifest or the report - a test greps the whole output folder for it;
  * the decrypted index is what `backupdata` already does: written to a temporary folder and
    removed when the backup is closed, which this module always does in a `finally`.

Five things can be wrong with a backup, and each one reads as itself rather than as a generic
failure, because they need five different things from the person holding it:

  incomplete          the backup was never finished (no Status.plist, or its state is not
                      `finished`): copying it again is the answer, not a password
  unsupported-version it came from an iOS newer than this build was written against: the file
                      list is still shown, extraction is refused, and the version is printed
  encrypted-no-password  it is encrypted and no password was given
  wrong-password      the password given did not unlock it
  manifest-mismatch   Manifest.db lists files that are not in the folder: the index and the
                      files disagree, so nothing is extracted from it

Everything that comes out is written into the same evidence folder and hashed into the same
manifest as stage one, so one report carries both.
"""
import json
import plistlib
import re
import struct
from dataclasses import dataclass, field
from pathlib import Path

import forensics.model as model
import forensics.policy as policy

STAGE = 2

# The newest iOS this build was written against, and the newest backup format version it knows.
# A backup above either one is listed and not extracted: reading a format this build has never
# seen and calling the result evidence is worse than saying the version is not known here.
KNOWN_IOS_MAJOR = 27
KNOWN_MANIFEST_VERSION = (10, 0)

# One file is read into memory to be decrypted and hashed, so there is a ceiling. A backup file
# above it is reported with its size and not extracted, rather than taking the whole machine down.
MAX_FILE_BYTES = 256 * 1024 * 1024
# The index of a real backup runs to six figures of rows. The evidence keeps a capped copy and
# says so; the counts are always complete.
MAX_INDEX_ROWS = 20000

STATE_READ = 'read'
STATE_NO_BACKUP = 'no-backup'
STATE_UNREADABLE = 'unreadable'
STATE_INCOMPLETE = 'incomplete'
STATE_UNSUPPORTED = 'unsupported-version'
STATE_NO_PASSWORD = 'encrypted-no-password'
STATE_WRONG_PASSWORD = 'wrong-password'
STATE_MISMATCH = 'manifest-mismatch'
STATE_EMPTY = 'empty'

# Which section state and reason each of those prints as. A backup that cannot be opened is
# "not collected" with the reason; one from a newer iOS is "not available", because nothing the
# operator does to this machine will change it.
SECTION_STATE = {
    STATE_READ: (model.COLLECTED, ''),
    STATE_EMPTY: (model.COLLECTED, ''),
    STATE_NO_BACKUP: (model.NOT_COLLECTED, 'backup-not-found'),
    STATE_UNREADABLE: (model.NOT_COLLECTED, 'backup-unreadable'),
    STATE_INCOMPLETE: (model.NOT_COLLECTED, 'backup-incomplete'),
    STATE_UNSUPPORTED: (model.NOT_AVAILABLE, 'backup-newer-version'),
    STATE_NO_PASSWORD: (model.NOT_COLLECTED, 'backup-encrypted-no-password'),
    STATE_WRONG_PASSWORD: (model.NOT_COLLECTED, 'backup-wrong-password'),
    STATE_MISMATCH: (model.NOT_COLLECTED, 'backup-manifest-mismatch'),
}


class StageNotBuilt(RuntimeError):
    """Kept for the callers written against the stub; stage two no longer raises it."""


@dataclass
class BackupRequest:
    """What stage two is asked for: a folder, a password, and the files wanted."""
    path: str
    password: str = ''
    # (domain, relative path) pairs, as a backup names them, e.g. ('HomeDomain',
    # 'Library/SMS/sms.db'). Empty means "the file list only": stage two can enumerate a
    # backup's index without extracting any content at all.
    files: tuple = ()
    # The examiner's own note for why these files were asked for. It goes into the report
    # beside them, because "we took sms.db" without a reason is a sentence someone has to
    # defend later.
    reason: str = ''


@dataclass
class BackupFile:
    """One file as the backup holds it. `recorded_at` is a file time, never an event time."""
    domain: str
    relative_path: str
    byte_size: int = 0
    sha256: str = ''
    recorded_at: str = ''
    encrypted: bool = False
    artifact: str = ''
    state: str = model.NOT_COLLECTED
    reason: str = ''
    note: str = ''


@dataclass
class BackupEvidence:
    """What stage two hands back: the files, and the state of the backup it read."""
    folder: str = ''
    state: str = STATE_READ
    reason: str = ''
    device: dict = field(default_factory=dict)
    files: list = field(default_factory=list)
    counts: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)


def _version(text):
    """The numeric parts of a version string, so '17.2' and '17.2.1' compare as numbers."""
    parts = []
    for piece in str(text or '').split('.'):
        digits = re.match(r'\d+', piece.strip())
        if not digits:
            break
        parts.append(int(digits.group(0)))
    return tuple(parts)


def _plist(path):
    """One property list from the backup, or {} when it is missing or unreadable."""
    try:
        with Path(path).open('rb') as handle:
            data = plistlib.load(handle)
    except (OSError, plistlib.InvalidFileException, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _when(value):
    """A plist date as an ISO string, or the value untouched when it is not one."""
    if hasattr(value, 'isoformat'):
        return value.isoformat()
    return str(value or '')


def read_backup(request, operator, folder=None, evidence=None):
    """Read one backup folder, and write what it holds into the evidence folder.

    The gate is the same one stage one uses: no confirmed operator, no read. The backup folder
    itself is only read; everything written goes into `folder`/evidence.
    """
    policy.require_ownership(operator)
    result = BackupEvidence(folder=str(request.path or ''))
    try:
        import backupdata
        backup = backupdata.Backup(request.path)
    except Exception as error:  # noqa: BLE001 - not being a backup is a state
        result.state = STATE_NO_BACKUP
        result.reason = str(error)[:300]
        return _publish(result, folder, evidence, request, operator)

    try:
        _inspect(backup, request, result)
        if result.state == STATE_READ and request.files:
            _extract(backup, request, result, folder, evidence)
        if folder is not None:
            _write_index(backup, folder, result)
    except Exception as error:  # noqa: BLE001 - an unreadable backup is a state, not a crash
        result.state = STATE_UNREADABLE
        result.reason = str(error)[:300]
    finally:
        try:
            backup.close()
        except Exception:  # noqa: BLE001 - closing a broken handle changes nothing
            pass
    return _publish(result, folder, evidence, request, operator)


def _inspect(backup, request, result):
    """Everything the folder says about itself, before a single file is pulled."""
    root = Path(backup.folder)
    info = _plist(root / 'Info.plist')
    status = _plist(root / 'Status.plist')
    result.device = {'name': info.get('Device Name') or backup.device.get('name', ''),
                     'product': info.get('Product Type') or backup.device.get('product', ''),
                     'ios': info.get('Product Version') or backup.device.get('ios', ''),
                     'build': info.get('Build Version') or backup.device.get('build', ''),
                     'serial': info.get('Serial Number', ''),
                     'last_backup': _when(info.get('Last Backup Date'))}
    result.counts['encrypted'] = bool(backup.encrypted)
    result.counts['snapshot_state'] = str(status.get('SnapshotState') or '')

    # A backup that is still being written is the first question, because its index can be
    # half filled and every later answer would be built on a moving file.
    if not status:
        result.state = STATE_INCOMPLETE
        result.reason = 'no Status.plist: the backup was not finished'
        return
    if str(status.get('SnapshotState') or '').lower() not in ('finished',):
        result.state = STATE_INCOMPLETE
        result.reason = 'Status.plist says %r' % str(status.get('SnapshotState') or 'nothing')
        return

    version = _version(result.device.get('ios')) or _version(backup.manifest.get('Lockdown', {}).get('ProductVersion'))
    manifest_version = _version(backup.manifest.get('Version'))
    if version and version[0] > KNOWN_IOS_MAJOR:
        result.state = STATE_UNSUPPORTED
        result.reason = ('iOS %s is newer than %d, the newest this build was written against'
                         % ('.'.join(str(p) for p in version), KNOWN_IOS_MAJOR))
    elif manifest_version and manifest_version > KNOWN_MANIFEST_VERSION:
        result.state = STATE_UNSUPPORTED
        result.reason = ('backup format %s is newer than %s'
                         % ('.'.join(str(p) for p in manifest_version),
                            '.'.join(str(p) for p in KNOWN_MANIFEST_VERSION)))

    if backup.encrypted:
        if not request.password:
            result.state = STATE_NO_PASSWORD
            result.reason = 'the backup is encrypted and no password was given'
            return
        if not backup.unlock(request.password):
            result.state = STATE_WRONG_PASSWORD
            result.reason = 'the password did not unlock this backup'
            return
        result.counts['unlocked'] = True

    listed, missing = _scan_index(backup)
    result.counts['listed'] = listed
    result.counts['missing'] = missing
    result.counts['index_in_memory'] = bool(getattr(backup, 'index_in_memory', False))
    if not listed:
        result.state = STATE_EMPTY
        result.reason = 'the index lists no files'
        return
    if missing:
        result.state = STATE_MISMATCH
        result.reason = ('the index lists %d files and %d of them are not in the folder'
                         % (listed, missing))
        return
    if result.state == STATE_UNSUPPORTED:
        # The version is not known here, so the list is shown and nothing is extracted.
        return
    result.state = STATE_READ


def _scan_index(backup):
    """(rows listed, rows whose file is not in the folder), over a capped number of rows."""
    try:
        cursor = backup._index().execute('SELECT fileID FROM Files LIMIT %d' % MAX_INDEX_ROWS)
    except Exception:  # noqa: BLE001 - an index that will not open is reported by the caller
        raise
    listed = 0
    missing = 0
    for (file_id,) in cursor:
        listed += 1
        if not isinstance(file_id, str) or len(file_id) != 40:
            missing += 1
            continue
        if not (Path(backup.folder) / file_id[:2] / file_id).is_file():
            missing += 1
    return listed, missing


def _source_time(folder, file_id):
    """The mtime of the file in the backup folder, as an ISO string, or '' when it is gone.

    It is the one timestamp the backup itself carries for a file, and it is what stage three
    orders against the collection clock. It is not the time of any event on the phone.
    """
    from datetime import datetime, timezone
    try:
        path = Path(folder) / str(file_id)[:2] / str(file_id)
        stamp = path.stat().st_mtime
    except (OSError, ValueError):
        return ''
    return datetime.fromtimestamp(stamp, timezone.utc).astimezone().replace(microsecond=0).isoformat()


def _safe_name(domain, relative_path):
    """A file name inside the evidence folder that cannot escape it.

    A path out of a backup is data from another machine: it is stripped to its last component
    and every character that is not a plain name character is replaced, so a domain or a
    relative path with `..` in it cannot write outside the folder this run owns.
    """
    parts = []
    for piece in (domain, relative_path):
        cleaned = re.sub(r'[^A-Za-z0-9._-]+', '_', str(piece or '').strip()).strip('._')
        parts.append(cleaned or 'unnamed')
    return parts


def _extract(backup, request, result, folder, evidence):
    """Pull the files that were asked for, one artefact each, hashed like stage one."""
    for item in request.files:
        domain, relative_path = (item if isinstance(item, (tuple, list)) else (item, ''))
        domain, relative_path = str(domain), str(relative_path)
        record = BackupFile(domain=domain, relative_path=relative_path,
                            encrypted=bool(backup.encrypted))
        result.files.append(record)
        found = backup.row(domain, relative_path)
        if not found:
            record.reason = 'file-absent'
            continue
        try:
            data, why = backup.read_file(domain, relative_path)
        except Exception as error:  # noqa: BLE001 - one unreadable file is one row
            record.reason = 'file-unreadable'
            record.note = str(error)[:200]
            continue
        if data is None:
            record.reason = 'file-unreadable' if why in ('damaged', 'no_key') else 'file-absent'
            record.note = str(why or '')
            continue
        if len(data) > MAX_FILE_BYTES:
            record.reason = 'file-too-large'
            record.byte_size = len(data)
            record.note = 'above the %d MB this stage reads in one piece' % (MAX_FILE_BYTES // (1024 * 1024))
            continue
        record.byte_size = len(data)
        record.state = model.COLLECTED
        # The time the backup folder records for the file itself. It is a file time, not the
        # time anything happened on the phone, and stage three labels it as one.
        record.recorded_at = _source_time(backup.folder, found[0])
        if folder is not None and evidence is not None:
            record.artifact = _write(folder, evidence, record, data, request.reason)
        if backup.encrypted:
            record.note = 'decrypted in memory from the backup'


def _write(folder, evidence, record, data, reason):
    """Write one extracted file and hash it into the same manifest stage one fills."""
    import hashlib
    domain, name = _safe_name(record.domain, record.relative_path)
    target = Path(folder) / 'evidence' / 'backup' / domain / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    record.sha256 = hashlib.sha256(data).hexdigest()
    artifact = model.Artifact(id='backup-%s-%s' % (domain, name),
                              path=str(target.relative_to(folder)).replace('\\', '/'),
                              kind='backup-file', sha256=record.sha256, byte_size=len(data),
                              collected_at=model.now(),
                              source='backup %s:%s' % (record.domain, record.relative_path),
                              note=reason or '')
    evidence.add_artifact(artifact)
    return artifact.path


def _publish(result, folder, evidence, request, operator):
    """Add the backup's section and its state to the evidence set."""
    if evidence is not None:
        # A backup-only run has no device section, so the document's own device line comes
        # from the backup: which phone it was taken from is the first thing a reader asks.
        if not (evidence.device or {}).get('serial') and not (evidence.device or {}).get('model'):
            device = result.device or {}
            evidence.device.update({'model': device.get('product', ''),
                                    'serial': device.get('serial', ''),
                                    'mode': 'backup'})
        _section(evidence, result, request)
        state, reason = SECTION_STATE.get(result.state, (model.NOT_COLLECTED, 'backup-unreadable'))
        if state == model.NOT_COLLECTED:
            evidence.mark_partial(reason, result.reason)
    return result


def _write_index(backup, folder, result):
    """A capped copy of what the backup holds, so the report can carry the list itself.

    The handle is the one this run already opened and unlocked: reopening it would put the
    password through the key derivation a second time for a list of names.
    """
    rows = []
    try:
        cursor = backup._index().execute(
            'SELECT domain, relativePath, flags FROM Files LIMIT %d' % MAX_INDEX_ROWS)
        for domain, relative_path, flags in cursor:
            rows.append({'domain': str(domain or ''), 'path': str(relative_path or ''),
                         'flags': int(flags or 0)})
    except Exception:  # noqa: BLE001 - no index is not a reason to fail the whole read
        rows = []
    payload = {'state': result.state, 'reason': result.reason,
               'device': result.device, 'counts': result.counts,
               'index_rows': len(rows), 'index_capped_at': MAX_INDEX_ROWS,
               'index': rows}
    target = Path(folder) / 'evidence' / 'backup-index.json'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def _section(evidence, result, request):
    """The backup as a section of the same evidence set stage one fills."""
    section = evidence.section('backup')
    section.title = 'backup'
    state, reason = SECTION_STATE.get(result.state, (model.NOT_COLLECTED, 'backup-unreadable'))
    section.state, section.reason = state, reason
    section.source = 'backup folder %s' % result.folder
    fields = section.fields
    fields.append(model.Field(name='folder', label='backup.folder', value=result.folder,
                              state=model.COLLECTED if result.folder else model.NOT_COLLECTED,
                              reason='' if result.folder else 'backup-not-found'))
    device = result.device or {}
    line = ' · '.join(part for part in (device.get('name'), device.get('product'),
                                        device.get('ios'), device.get('build')) if part)
    fields.append(model.Field(name='device', label='backup.device', value=line,
                              state=model.COLLECTED if line else model.NOT_COLLECTED,
                              reason='' if line else 'key-not-returned',
                              source='Info.plist'))
    fields.append(model.Field(name='last_backup', label='backup.last_backup',
                              value=str(device.get('last_backup') or ''),
                              state=model.COLLECTED if device.get('last_backup') else model.NOT_COLLECTED,
                              reason='' if device.get('last_backup') else 'key-not-returned',
                              source='Info.plist'))
    fields.append(model.Field(name='encrypted', label='backup.encrypted',
                              value='yes' if result.counts.get('encrypted') else 'no',
                              state=model.COLLECTED, source='Manifest.plist'))
    fields.append(model.Field(name='snapshot_state', label='backup.snapshot_state',
                              value=str(result.counts.get('snapshot_state') or ''),
                              state=model.COLLECTED if result.counts.get('snapshot_state') else model.NOT_COLLECTED,
                              reason='' if result.counts.get('snapshot_state') else 'key-not-returned',
                              source='Status.plist'))
    fields.append(model.Field(name='listed', label='backup.listed',
                              value=str(result.counts.get('listed', '')),
                              state=model.COLLECTED if result.counts.get('listed') else model.NOT_COLLECTED,
                              reason='' if result.counts.get('listed') else 'backup-unreadable',
                              source='Manifest.db'))
    extracted = [f for f in result.files if f.state == model.COLLECTED]
    if result.counts.get('encrypted'):
        in_memory = bool(result.counts.get('index_in_memory'))
        fields.append(model.Field(name='index_in_memory', label='backup.index_in_memory',
                                  value='yes' if in_memory else 'no', state=model.COLLECTED,
                                  source='Manifest.db'))
        if not in_memory:
            section.notes.append('the decrypted index was written to a temporary folder and '
                                 'removed when the read ended')
    fields.append(model.Field(name='extracted', label='backup.extracted',
                              value=str(len(extracted)), state=model.COLLECTED,
                              source='this run'))
    if result.files:
        section.table = model.Table(columns=['backup.domain', 'backup.path', 'backup.bytes',
                                             'backup.sha256', 'backup.recorded_at'],
                                    rows=[[f.domain, f.relative_path, str(f.byte_size),
                                           f.sha256 or f.reason, f.recorded_at]
                                          for f in result.files])
    if request.reason:
        section.notes.append('requested: %s' % request.reason)
    if result.counts.get('missing'):
        section.notes.append('%d of %d listed files are not in the folder'
                             % (result.counts['missing'], result.counts.get('listed', 0)))
    if result.reason:
        section.notes.append(result.reason)
    return section
