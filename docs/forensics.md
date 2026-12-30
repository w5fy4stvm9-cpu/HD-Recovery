# Forensic evidence module

A read-only evidence snapshot of a connected iPhone, taken from inside HD Recovery and written
as one document plus the files it was built from. Stage one is built. Stage two (an existing
backup) and stage three (a timeline) are interfaces with their contracts written down.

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

## Stage two — an existing backup (interface only)

`forensics/backup.py`: `BackupRequest` in, `BackupEvidence` out. It will read a backup that
already exists, through the app's own `backupdata`/`backupcrypto` (keybag, PBKDF2, RFC 3394,
AES-CBC — all this project's own code), pull the files an examiner names into the same evidence
set with their own hashes, and leave the keychain, accounts and address book opt-in per file. A
file time inside a backup is returned as a file time, never as the time of an event.

## Stage three — a timeline (interface only)

`forensics/timeline.py`: `EvidenceSet` in, `Timeline` of `TimelineEvent` out. Each row says which
clock its time comes from — this tool's own, a backup's recorded file time, or a time the device
printed itself — and points back at the artefact that says so.

## What is owed

- Both stages above.
- A page in the app that calls `forensics.snapshot` and hands the report to the WebView2 to
  print, plus the payload/`resources.py` line if the module is to ship inside the frozen exe.
  Today the module runs from source (`py -m forensics`), which is what the branch delivers.
- Verification on a real device. Every answer the parsers were built against is a recorded
  sample, not a live read; see the branch report for the exact split.
