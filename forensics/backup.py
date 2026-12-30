"""Stage two, not built: reading an existing backup and pulling files out of it.

This module is the seam, not the feature. It exists now so the shape stage two has to fit is
written down and tested while the rest of the module is fresh, and so nothing in stage one has
to be rearranged when it lands.

What stage two will do, and what it will not:

  * It reads a backup that already exists on this computer. It does not create one: making a
    backup writes to the host and can ask the phone for a password, and a forensic snapshot
    that quietly starts a backup is a snapshot that changed something.
  * It opens the backup through `backupdata` and `backupcrypto`, which are this program's own
    code: the keybag, the two-stage PBKDF2, RFC 3394 unwrapping and AES-CBC are implemented
    there and nothing is imported from pymobiledevice3 (GPL-3.0), iMobileBackup or any other
    GPL project. A capability that exists only inside a GPL tool is written here or left out.
  * It pulls the files an examiner names, by domain and relative path, and writes each one as
    an artefact with its own SHA-256 into the same evidence set stage one fills. The report
    then lists them in the same manifest, with no second report format.
  * It does not touch the keychain, the accounts database or the address book by default. Those
    are other people's data as much as the owner's, and a stage that starts with "read
    everything" is the stage that ends up in a dispute. They will be opt-in per file, recorded
    in the report as an explicit request.
  * A file's modification time inside a backup is the time the backup recorded, which is not
    the time the event happened. Stage three has to label it as a file time, and stage two
    returns it under that name so it cannot be mistaken for one.

`open_backup` raises `StageNotBuilt` today. The signature and the dataclasses are what stage two
will implement, so a caller written against them will not change.
"""
from dataclasses import dataclass, field

STAGE = 2


class StageNotBuilt(RuntimeError):
    """A stage of this module that has an interface and no implementation yet."""


@dataclass
class BackupRequest:
    """What stage two will be asked for: a folder, a password, and the files wanted."""
    path: str
    password: str = ''
    # (domain, relative path) pairs, as a backup names them, e.g. ('HomeDomain',
    # 'Library/SMS/sms.db'). Empty means "the file list only": stage two can enumerate a
    # backup's Manifest.db without extracting any content at all.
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
    note: str = ''


@dataclass
class BackupEvidence:
    """What stage two will hand back: the files, and the state of the backup it read."""
    folder: str
    state: str = 'not-read'
    reason: str = ''
    files: list = field(default_factory=list)
    notes: list = field(default_factory=list)


def open_backup(request):
    """Read an existing backup. Not built: see the module docstring for the contract."""
    raise StageNotBuilt(
        'stage 2 is an interface only: reading an existing backup and pulling files from it '
        'is not built in this stage. The contract it will implement is BackupRequest -> '
        'BackupEvidence, written into the evidence set stage 1 fills.')
