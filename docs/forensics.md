# Forensic evidence module

A read-only evidence snapshot of a connected iPhone, taken from inside HD Recovery and written
as one document plus the files it was built from. Stage one (the device) and stage two (an
existing backup) are built, and both feed one evidence set, one manifest and one report. Stage
three orders the files those two collected into a timeline.

In the app it is the **Forensic snapshot** page: operator name, case reference, the ownership
confirmation, one button, and the report opened from the page. From the command line it is
`py -m forensics collect` and `py -m forensics backup`.

    py -m forensics collect --engine-root "<engine folder>" --out "<folder>" \
        --operator "<name>" --case "<reference>" --confirm-ownership

    py -m forensics verify --folder "<folder>"

From Python, the same thing in one call:

    import forensics
    operator = forensics.confirm_ownership(forensics.Operator(name='Hamedo', case='C-1'))
    result = forensics.snapshot(engine_root, folder, operator, language='en')
    # result['status'] is 'complete' or 'partial'; result['report'] is the HTML file

## What one snapshot contains

| Section | Read | Source |
| --- | --- | --- |
| Device identity | model identifier, model number, serial, UDID, ECID (decimal and hex), iOS version and build, board, device name/class, CPU architecture, connection mode | `ideviceinfo` global answer; `irecovery -q` when the phone is in recovery or DFU; the model's marketing name from the local `device_names.json` (labelled as a local table, not the device) |
| Pairing state | whether this computer holds a valid pairing record | `idevicepair validate` — `validate` only, never `pair` |
| Installed applications | bundle identifier, version, name; the total the tool reported | `ideviceinstaller -l` |
| Storage | `TotalDataCapacity`, `TotalDataAvailable`, `TotalDiskCapacity`, `AmountDataAvailable`, in exact bytes | `ideviceinfo -q com.apple.disk_usage` |
| Battery | charge level, charging and external-power flags, and the battery's own cycle count, capacities, temperature and serial | `ideviceinfo -q com.apple.mobile.battery` and `idevicediagnostics ioregentry AppleSmartBattery` |

Every read is written to `evidence/` before it is parsed, exactly as the tool printed it, so the
raw answer survives even when a parser is wrong. The parsed form goes beside it as JSON.

## The files

    evidence/*.txt, *.json   the reads, raw and parsed
    timeline.json            the timeline of those files, as its own file
    manifest.json            every artefact with its SHA-256, the tool version, and whether the
                             collection finished
    manifest.json.sha256     the manifest's own hash
    report.html              one self-contained document, manifest embedded
    report.html.sha256       the document's own hash

`report.html` fetches nothing: no stylesheet, no script, no image, no URL. It can be printed,
attached, or opened on a machine with no network.

## The rules, and where they are enforced

| Rule | Where |
| --- | --- |
| Read-only: nothing is written to the device | `forensics/policy.py` — an allowlist of argument shapes; `idevicepair` only `validate`; restore, erase, pair, install, restart and recovery entry are refused by name |
| The operator owns the device and is holding it | `policy.require_ownership` — no collection without the recorded statement and its time, both printed in the report |
| No network, no telemetry, no server call | the package imports no socket/HTTP module; `test_forensics.py` asserts it against the AST |
| No GPL code | nothing imports pymobiledevice3, mtkclient or edl (all GPL-3.0). The tools it spawns are the ones the app already ships as separate programs and already discloses in `THIRD_PARTY_NOTICES.txt`; nothing is linked or copied |
| The report never claims more than was collected | a field that was not read carries a reason; a section that was not read says whether it was "not collected" or "not available"; the headline is built from the sections, not typed by hand |
| A failed collection is not a clean one | `model.mark_partial` is called at the moment a read fails; the manifest and the report both carry `partial` and the reason |

The "never collected" list is printed in every report, whether or not anything failed: messages,
photos, contacts, keychain items, account state, activation and SIM-lock state, network traffic
and location history. It is there so that an absence in the document cannot be read as a
negative finding.

## Failure states

The snapshot is written in all of these cases; the difference is what it says.

| What happened | Result |
| --- | --- |
| No device on USB | partial, `device-absent`, every section says so |
| More than one device | partial, `multiple-devices` — it does not guess which phone was meant |
| Phone locked | partial, `device-locked`, every section says so |
| Computer not trusted | partial, `untrusted` |
| Phone in recovery or DFU | identity from the bootloader; pairing, apps, storage and battery marked `not-available` (`wrong-mode`); the snapshot itself is complete for what that mode can answer |
| The payload has no `ideviceinstaller` | the application list is `not-collected` (`tool-missing`) instead of an empty list |
| The cable is pulled mid-collection | partial, `disconnected`; the sections not reached say so; the artefacts already written stay, with their hashes |

## Stage two — an existing backup

`forensics/backup.py`: `BackupRequest` in, `BackupEvidence` out, behind the same ownership gate
as stage one. It reads a backup that already exists, through this project's own
`backupdata`/`backupcrypto` (keybag, PBKDF2, RFC 3394, AES-CBC), lists what it holds, and pulls
the files an examiner names into the same evidence folder and the same manifest, each with its
own SHA-256.

    py -m forensics backup --folder "<backup>" --out "<evidence folder>" \
        --operator "<name>" --case "<reference>" --confirm-ownership \
        --password-stdin --file HomeDomain:Library/SMS/sms.db --reason "message list for the case"

What it will not do: create a backup, write anything into the backup folder, or store the
password. The password is read from stdin, used for the length of the call, and never written to
the evidence, the manifest or the report - a test greps the whole output folder for it, and
another asserts the backup folder's files and times are unchanged afterwards.

Five states, each read as itself:

| State | What it means | What the report says |
| --- | --- | --- |
| `incomplete` | no `Status.plist`, or its state is not `finished` | copy the backup again |
| `unsupported-version` | from an iOS newer than this build knows (27) | the list is shown, extraction refused, the version printed |
| `encrypted-no-password` | encrypted, no password given | the backup is encrypted and no password was given |
| `wrong-password` | the password did not unlock it | the password did not unlock the backup |
| `manifest-mismatch` | `Manifest.db` lists files that are not in the folder | the index and the files disagree, nothing extracted |

A file the examiner names that is not in the backup is one row saying so, not a failed run.
A file above 256 MB is reported with its size and not pulled in one piece.

## Stage three — a timeline of files

`forensics/timeline.py`: `EvidenceSet` in, a `Timeline` out, written as `timeline.json` and
printed as a table in the report. One row per artefact (path, size, hash, when it was written),
the start and end of the run, the backup's own written time, and one row per file pulled out of
the backup carrying the time the backup folder records for it.

Three clocks, and every row says which one its time is: `collection` (this tool's clock, the
only time it knows exactly), `file-time` (what the backup folder records for a file, which is not
the time of anything on the phone) and `backup-record` (the time the backup says it was written).
Rows are ordered by the time they carry, with a fixed order inside one second - a run starts,
writes, ends - and the report says plainly that ordering across two clocks is the best this
evidence can do.

**It is a timeline of files, not of messages or events**, and the report says that in the same
words in both languages. Content parsing - messages, call history, contacts, photos - is not part
of this build: `timeline.CONTENT_PARSING_ENABLED` is `False`, `build_content` refuses while it is
off, and the contract for turning it on (what it may read, the ownership gate, a reason per
source, an artefact behind every row) is written in that function. Turning it on is a decision
about what the tool promises, not a setting: the report currently says the tool never collects
those files, and a build that reads them has to say so in the same place.

## What is owed

- Verification on a real device, and on a real backup. Every answer the parsers were built
  against is a recorded sample, not a live read; the tests use a synthetic backup with a real
  keybag, which proves the crypto path, not that a Finder backup from a 2026 iPhone looks the
  same.
- `idevicepair` is now in `engine/payload.txt`, so the pairing row is a real `validate` when the
  payload carries the tool. The engine build has to run once to produce a payload that contains
  it; until then a machine with the older payload gets the derived row, and the row's source says
  which of the two it is.
- The decrypted `Manifest.db` of an encrypted backup is kept in memory when the runtime can
  (`sqlite3.Connection.deserialize`, Python 3.11+). On 3.10 it still goes to a temporary folder
  that is removed when the backup is closed, and the report prints a row saying the index was not
  decrypted in memory.
