"""Everything in a local backup, and pulling any of it out.

backupdata.py answers "what accounts and contacts are in this backup" by reading two named
databases. This module answers the wider question the technician asks next: what is actually
in the folder, and can I take a file out of it. Same folder, same password, same read-only
rule: nothing here writes to the backup, and the source is never modified or moved.

An encrypted backup is opened with the password the phone's owner set, through the keybag
code that already exists in backupdata/backupcrypto. A wrong password is a refusal with a
sentence, not an empty list. A backup with no Manifest.db is named as damaged rather than
reported as empty.

The layout written out is domain/relativePath, which is how the backup itself names a file
in its manifest. That is deliberate: a technician comparing what came out with what Apple's
own tools show needs the same names, not a flattened pile.
"""
from pathlib import Path

import backupdata
import core as c
from i18n import t

MAX_LIST = 5000
MAX_FILES = 20000
MAX_BYTES = 8 * 1024 ** 3
# flags in Manifest.db: bit 1 is a file, bit 2 a directory, bit 4 a symlink. Only files are
# written out; a directory row carries no content and a symlink row would point outside.
DIRECTORY = 2
SYMLINK = 4


def open_backup(folder, password=None):
    """A backup folder, unlocked when it is encrypted. Refuses instead of half-opening."""
    backup = backupdata.Backup(folder)
    if backup.encrypted:
        c.require(password, t('Копия зашифрована: нужен пароль копии.'))
        c.require(backup.unlock(str(password)), t('Пароль копии не подошёл.'))
    return backup


def rows(backup, query='', domain='', limit=MAX_LIST):
    """The file table, filtered by a domain and a substring of the path.

    Sizes come from the manifest row rather than from the file on disk, because for an
    encrypted backup the file on disk is padded ciphertext and would read as the wrong size.
    """
    database = backup.index()
    sql = 'SELECT fileID, domain, relativePath, flags, file FROM Files WHERE 1 = 1'
    params = []
    if domain:
        sql += ' AND domain = ?'
        params.append(domain)
    if query:
        sql += ' AND relativePath LIKE ?'
        params.append('%' + str(query).replace('%', '') + '%')
    sql += ' ORDER BY domain, relativePath LIMIT ?'
    params.append(int(limit))
    out = []
    for file_id, item_domain, relative, flags, blob in database.execute(sql, params):
        entry = backupdata._record(blob) if blob else {'size': 0}
        out.append({'fileID': file_id, 'domain': item_domain, 'path': relative,
                    'size': int(entry.get('size') or 0), 'flags': int(flags or 0),
                    'dir': bool(int(flags or 0) & DIRECTORY),
                    'link': bool(int(flags or 0) & SYMLINK)})
    return out


def domains(backup):
    """The domains in the backup and how many files each holds, largest first."""
    database = backup.index()
    out = []
    for domain, count in database.execute(
            'SELECT domain, COUNT(*) FROM Files GROUP BY domain ORDER BY COUNT(*) DESC'):
        out.append({'domain': domain, 'files': int(count)})
    return out


def _safe(destination, domain, relative):
    """The path a row is written to, refused if it would land outside the destination."""
    parts = [p for p in str(relative).replace('\\', '/').split('/') if p not in ('', '.', '..')]
    target = Path(destination) / str(domain).replace('/', '_') / Path(*parts)
    root = Path(destination).resolve()
    c.require(str(target.resolve()).startswith(str(root)), t('Путь файла выходит за папку назначения.'))
    return target


def extract(backup, destination, query='', domain='', limit=MAX_FILES, progress=None):
    """Write the matching files out under domain/relativePath. Read only on the backup side."""
    selected = rows(backup, query=query, domain=domain, limit=limit)
    files = [row for row in selected if not row['dir'] and not row['link']]
    c.require(files, t('В копии нет файлов по этому отбору.'))
    folder = Path(destination)
    folder.mkdir(parents=True, exist_ok=True)
    written, skipped, total = [], [], 0
    for index, row in enumerate(files, 1):
        if total >= MAX_BYTES:
            skipped.append({'path': row['path'], 'why': t('достигнут предел объёма за один раз')})
            continue
        data = backup.read_entry(row['fileID'], None if not backup.encrypted else _blob(backup, row))
        if data is None:
            skipped.append({'path': row['path'], 'why': t('файла нет в папке копии')})
            continue
        target = _safe(folder, row['domain'], row['path'])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        total += len(data)
        written.append({'domain': row['domain'], 'path': row['path'], 'size': len(data),
                        'local': str(target)})
        if progress:
            progress(index, len(files), len(written))
    c.require(written, t('Ни один файл не записан: все пропущены.'))
    return {'folder': str(folder), 'written': written, 'count': len(written), 'bytes': total,
            'skipped': skipped[:200], 'skipped_count': len(skipped)}


def _blob(backup, row):
    """The manifest row's own plist, which read_entry needs to unwrap an encrypted file."""
    found = backup.index().execute(
        'SELECT file FROM Files WHERE fileID = ? LIMIT 1', (row['fileID'],)).fetchone()
    return found[0] if found else None
