# HD Recovery 1.21.0 - validation

## 1.21.0 - the Apple drivers, and the installer that puts them in place

- New: Setup offers to install the Apple drivers itself, from Apple's own iTunes package and
  the Microsoft Update Catalog package, with the INF checked before use, a rollback on
  failure, and a log for the customer to send.
- Both driver packages were downloaded and opened while writing the step. AMD64 538.0.0.0
  and ARM64 552.0.0.0 each carry USB\VID_05AC&PID_1227 (DFU), PID_1280 and PID_1281
  (recovery), bind them through winusb.inf, and publish the WinUSB interface GUID
  {664be590-54bd-4964-8a8c-6cd1314f6dc2}. The catalogue carries 552 for ARM64 only, so AMD64
  machines get 538; there is no AMD64 552.
- Apple's iTunes package was downloaded and read: AppleMobileDeviceSupport64.msi sits in one
  cabinet appended to the launcher, the MSI is signed by Apple Inc., and it contains no
  driver files at all. That is why the catalogue package is a second step rather than a
  duplicate, and why the step exists at all.
- Apple's newer 2.0.1.5 "Apple KIS" driver package was read and rejected for this engine: it
  binds only USB\VID_05AC&PID_1881 and internal KIS/RSM devices, with no DFU or recovery IDs
  and no WinUSB binding.
- 17 new source tests pin the download hosts, the pinned hashes and versions, the required
  INF markers, the refusal without administrator rights, the rollback, the absence of any
  evaluated code, and that the validation page does not claim the driver item is closed.
- Engine payload: the lock follows libplist 2.8.1-1. Upstream 2.8.0 and 2.8.1 are hardening
  releases; the public C API the pinned sources use is unchanged (no function removed, both
  iterator typedefs still void*, the eight setters that now return plist_err_t are called as
  statements in idevicerestore only), and the package still ships libplist-2.0.dll.
- Release run 50341404429 on main built the engine with libplist 2.8.1-1 (every pinned source
  compiled), ran the Python suite including test_apple_drivers, compiled the installer with
  Inno Setup 6.7.1 ("Successful compile (3.297 sec)", drivers\Install-AppleDrivers.ps1
  compressed into the setup), and passed acceptance: packaged self-test ok/frozen/nt, every
  file in SHA256SUMS.txt present and hashing correctly, 21 pages and no support page, every
  declared language carrying every string, and the remaining checks listed for a person.
- NOT done here, and not claimed: no Windows machine has run this setup. The PowerShell step
  has never executed, the driver has never been installed by it, no phone has been seen in
  recovery or DFU after it, and the rollback has never been triggered for real. The Apple
  drivers section of WINDOWS_VALIDATION.md lists the session that settles it.

# HD Recovery 1.16.0 — validation

## 1.16.0 — the parts page, and a read that parses what the tool prints

- New Parts page: the serial numbers the phone reports for its own parts, one row per part
  it names, and one sentence naming the parts it did not. No verdict of original or
  replaced appears in the page, the catalogue or the release notes: that verdict needs the
  manufacturer's factory archive and this program does not have one.
- Two defects in that read were found and fixed before the release. The tool prints an XML
  property list, and the parser read one "Key: value" per line, so on a phone that had
  answered perfectly the page would have said the phone reported nothing; the parser now
  reads the plist and a test pins the deprecated plist, a numeric value under one of our
  keys, and output that is not a plist. The telephoto and ultra-wide keys were spelled the
  wrong way round, which the phone does not answer, so those two serials could never have
  appeared; both now use the published spelling and a test pins it.
- 566 source unittest tests passed on Linux, including 20 for the parts read.
- PARTS_VERSIONS.md carries the per-version table with a source on every row: 17.4 and
  later return MobileGestaltDeprecated and nothing else; 17.0 to 17.3 and earlier answer
  with the keys the phone has; the older IORegistry routes closed at iOS 9.1 and later. It
  also records what no source tells us: which parts answer on which model is unpublished,
  so the page reports what came back instead of predicting it.
- Reproducibility proved before publishing, on the branch, run 49375550621: "IDENTICAL:
  the two builds produced the same bytes" (8,472,409 bytes each, digests 0abbd97f… and
  8f553eed…). The exe is still not claimed reproducible; its integrity is the signed
  checksums.
- Release run 49377493759 on main built the engine, the exe and the setup, ran the
  Windows smoke path (ports: COM2, adapters: none on this runner, windows smoke: ok), and
  passed acceptance: packaged self-test ok/frozen/nt/1.16.0, every file in SHA256SUMS.txt
  present and hashing correctly, 20 pages and no support page, every declared language
  carrying every string, 16 checks left for a person in the order of WINDOWS_VALIDATION.md.
  minisign verified the checksums twice in the run: once before publishing, once after by
  downloading the published files.
- Verified again from outside after publishing: HDRecovery.exe 15,601,801 bytes sha256
  bc769e8bb86e629149b7773da85a6118acea6251be1ae421ece8995b9e637533; HDRecovery_Setup.exe
  17,503,800 bytes sha256 47fb2f9a845477ca1ce3e0d71f61e4f033e6926d19611649463301b3edeab6be;
  HDRecovery-engine.zip 8,503,795 bytes sha256
  1348c9000414496548113886901f0bf0299cae5c9fb4e1da5cabdb8a5a88626d. minisign 2.0.1
  printed "Signature and comment signature verified", trusted comment "hd-recovery v1.16.0
  2026-12-14T20:00:30Z", against the published key RWQZy+InLR6ew8bFltFpxeTip7TAShHDAcy5IeoHlnJtR3S+BC+N3gcS.
- Published as a prerelease by the workflow and promoted to latest by hand after those
  files were downloaded and checked, which is the order build.yml requires.
- Still not validated here: the parts read against a real iPhone (no phone on the bench and
  a phone cannot be simulated for this), a real iPhone restore, Apple USB, a native WebView2
  window on Windows, and clean install/uninstall on a technician's PC.


## 1.15.0 — an update badge that a forged release cannot earn

- The engine archive is reproducible byte for byte and two builds are compared on every
  nightly. The application exe is not claimed to be reproducible: PyInstaller output
  embeds a build stamp, so two builds of the same source differ in bytes. Its integrity
  is covered by the signed checksums, not by a reproduction claim.
- 352 source unittest tests passed on Linux: the 1.11.13 set plus the checks that keep
  every returned sentence in the catalogue, the errors page answering a query that matches
  nothing, an iBoot code read as decimal with a 0x value refused, the Apple table carrying
  46 models with a board class on each row, a board answering the model Apple names for it,
  and the one-time folder migration.
- The migration was run the way a technician meets it: a data folder left in the
  pre-rename location, the program started, the history still listed afterwards with the
  session it held, the new folder in place, and a second start doing nothing.
- The interface was checked for a missing placeholder in all seven languages the catalogue
  carries (ru, en, zh, ar, es, pt, vi), and the panic page was checked on screen for the
  chip, the board and the iBoot field in Arabic.
- Known limit: iPhone16,3 and iPhone16,4 are absent from the chip and board table because
  the catalog gave no usable answer for them. They are absent, not guessed.
- Correction, added after this build: this line said no source names the chip generation for
  the A9 and A10 models. That was wrong. The public CHIP tag table
  (theapplewiki.com/wiki/CHIP) names 0x8000 and 0x8003 as A9 and 0x8010 as A10, and the next
  build fills every chip name from it with the source on the line. What was true is narrower:
  the device list consulted at the time did not name them, and the name was left empty rather
  than guessed.
- Still not validated here: the migration on a real Windows profile (its paths are Windows
  paths and this suite runs on Linux), a real iPhone restore, Apple USB, a native WebView2
  window on Windows, and clean install/uninstall on a technician's PC.


## 1.7.0 — panic sensor codes, routed by layer and answered only where the workbook is sure

- 231 source unittest tests passed on Linux: the 1.6.0 set plus 22 for the panic sensor table (an iBoot number is never looked up as a sensor code, a log carrying both layers answers each separately, the placeholder zero is dropped, a decimal sensor-array value still routes to the sensor layer, the series decides what a code means, a code the workbook gives two readings for is not answered, an unmapped upper bit names no component, the model-dependent row is a caution and not an answer, thermalmonitord reports both workbooks, and every row carries a series and a known label).
- Chromium/Playwright integration passed: 17 sections, live Python bridge, the sensor panel renders a resolved code and renders no sensor card at all for an iBoot number, the Arabic digit-leak scan is clean on the panel, and no JavaScript error.
- Read-only: the panic view reads a log the technician chooses, writes nothing, and cannot touch a plan, a signing check or a restore.
- Windows workflow on feat/panic-sensors built the EXE and the Setup and the packaged self-test reported version 1.7.0 with the panic sensor table answering and a contradicted code refused (run 49013048636). The publish step runs on main only.
- Known limit: the component, action and trace text is the workbook's own English, shown as written. Only the interface labels are translated into ru, en, zh and ar.
- Still not validated: a real panic log from an affected device, a real iPhone restore, Apple USB, a native WebView2 window on Windows, and clean install/uninstall on a technician's PC.

## 1.6.0 — the backup reader covers photos, messages, calls, Safari, notes and calendar

- 209 source unittest tests passed on Linux: the 1.5.0 set plus 14 for the expanded reader and its wiring (the survey counts each type and names the missing file, one folder per type inside one job folder, an estimate that creates no job folder, a locked backup answered as a lock rather than an error, a type absent from the backup named by its file, progress arithmetic, and the status bar re-read after a language change), and a catalogue check that every type label exists in ru, en, zh and ar.
- Chromium/Playwright integration passed: 17 sections, live Python bridge, nine checkboxes, the estimate shows items and size per type, the export writes one folder per type and those folders exist on disk, the Arabic digit-leak scan is clean on both new panels, and neither an estimate nor an export unlocks a restore; no JavaScript errors.
- Read-only: with the Backups section on screen and untouched nothing is opened; an estimate creates no folder; the export writes only into its own job folder in the reports folder, one folder per type, and a database without the table it needs is refused instead of half-read.
- Windows workflow on feat/backup-expand built the EXE and the Setup and the packaged self-test reported ok=true, frozen=true, platform=nt, version=1.6.0, backup_types=9 (run 49012004020). The publish step runs on main only.
- Still not validated: reading a real backup from a real phone at real size (the tests build their own backups), a real encrypted backup at scale, a real iPhone restore, Apple USB, a native WebView2 window on Windows, and clean install/uninstall on a technician's PC.

## 1.5.0 — accounts and contacts from a backup, and the Commands tab

- 193 source unittest tests passed on Linux: the 1.4.3 set plus 14 for the backup reader and 20 for the console. The reader tests build their own encrypted and unencrypted backups in the test (keybag, password-derived key, wrapped class and file keys, encrypted Manifest.db) and read them back; the crypto is pinned to the FIPS-197 AES vectors and the NIST CBC vector, and cross-checked against a reference implementation during review.
- Chromium/Playwright integration passed: 17 sections, live Python bridge, the console runs help, errors and a refused word, the Backups section reads a backup and shows the accounts and contacts, and neither a console command nor a backup read unlocks a restore; no JavaScript errors.
- Read-only and privacy checks: with the Backups section on screen and untouched, no backup file is opened and nothing is listed; the first read happens on the button. The password is used in memory and not stored. The answer is written as JSON into the app's own data folder and nowhere else.
- Windows workflow built the EXE and the Setup on the branch and the packaged self-test passed with the new module checks.
- Still not validated: reading a real encrypted backup from a real phone (the tests build their own), a real iPhone restore, Apple USB, a native WebView2 window on Windows, and clean install/uninstall on a technician's PC.

## 1.4.3 — log check, and the data files that were missing from the package

- 158 source unittest tests passed on Linux: the 1.4.2 set plus tests for the checkpoint data (every entry marked as identifier, identifier+gloss or prose; identifiers verbatim and never a catalogue key; prose present in translations.json in all four languages).
- Chromium/Playwright integration passed: 16 sections, live Python bridge, the log check walks a pasted log in order, marks the stop point, hands its error to the Errors view, and a log check cannot unlock a restore; no JavaScript errors.
- 247 log-grounded checkpoints kept from Apple_Checkpoints_PRO_Edition_v69_UPDATED, with the workbook's Standard, Deep-Inferred, New 2026 and Predicted rows excluded and counted: 65 identifiers verbatim, 106 identifier with a gloss, 76 prose. 220 strings translated into ru, en, zh and ar.
- error_codes.json and checkpoints.json were missing from the PyInstaller data list in BUILD_EXE.cmd and nothing copied them next to the exe, so the Errors view had no data in the packaged build. Both are bundled now, and the packaged self-test loads them (errorcodes.lookup and logcheck.walk) and fails the build when either one does not answer.
- Windows workflow on feat/log-check built the EXE, the Setup and SHA256SUMS.txt and passed the packaged self-test with the two new resource checks (run 48944401976). The publish step ran on main only.
- Still not validated: a real iPhone restore, Apple USB, a native WebView2 window on Windows, and clean install/uninstall on a technician's PC.

## 1.4.2 — Apple signing gate and one string catalogue

- 96 source unittest tests passed on Linux: the 1.2.2 set plus 15 for the TSS signing check (identity selection, request shape, response parsing, the blocking gate, no device identifiers beyond the ECID) and 11 for the language catalogue (completeness of every declared language, every string the code shows and every Russian text node in the interface present in translations.json, the add-a-language path, agreement fallback, messages following the language). Device, network and GitHub calls are mocked.
- Live Apple TSS exchange verified from the review environment, using the real BuildManifest of two iPhone12,1 builds: iOS 27.2.1 (24B156) returned STATUS=0 with a 9539-byte ApImg4Ticket and the gate allowed the restore; iOS 26.6.2 (23G90) returned STATUS=94 "This device isn't eligible for the requested build" and the gate blocked it. No device was connected and nothing was written to one.
- Chromium/Playwright integration passed: 14 sections, live Python bridge, both language selectors built from translations.json, RU/EN/ZH/AR with Arabic RTL, agreement view, startup restore gate, no JavaScript errors.
- A fifth language was added to translations.json only (no code change) and the window showed it, rendered in it, and passed the completeness check.
- Windows workflow built dist/HDRecovery.exe, release/HDRecovery_Setup.exe and SHA256SUMS.txt on the branch; the packaged EXE self-test reported ok=true, frozen=true, platform=nt, version=1.4.2, tss_request=true, languages ru/en/zh/ar.
- Still not validated: a real iPhone restore, Apple USB, WebView2 window on Windows, clean install/uninstall, and the native interactive restore console. The TSS gate proves what Apple will sign; it does not prove that a restore preserves data.


- 81 source unittest tests passed on Linux, including version ordering, published preview selection, required assets, drafts, pagination, network failure, official URL allowlist, and independent background check. Device and GitHub API calls are mocked.
- Chromium/Playwright integration passed: 14 sections, 17 tool dispatches, all four languages, new update status and release-page button, agreement and startup restore gate.
- Source self-test passed, including configured official update repository.
- Real original Apple update log reanalysis: 5892 + (6942 - 6251) + 150 = 6733 MiB. No customer log or identifiers distributed.
- core.py byte comparison: only VERSION changed; build_engine.sh unchanged byte-for-byte; extensions.py outside release_check unchanged.
- Previous Windows build fixes retained: explicit UTF-8 and Python SHA256.
- Live GitHub API could not be accessed in the review environment (DNS); test on Windows with real network. No Windows EXE or Setup compiled here. Native clean install, USB and GUI recovery require separate test hardware. Original patch checkout is still unpinned; no claim of reproducible or fully validated restore engine.
- The updated site files change release links only; upload them after publishing v1.2.2. Keep verification and screenshot files intact.

## Historical v1.2.1 review

# SRecovery 1.2.1 — release review

## Executed in the Linux review environment

- 71 Python unittest cases: PASS. Includes original 55 checks, new donation cases, packaged resource self-test, discovery, restore preflight, exact recovery command/environment (mocked subprocess), no override in Standard Update (mocked), success/failure logging, Normal information, targeted mode changes, backup manifest checks, catalog/update and firmware inventory. Device and network operations in these tests use controlled mock responses, not physical hardware.
- Chromium + Playwright: PASS. Real local Python bridge for state, language, agreements, donation config, history. 14 sections; all 17 tool buttons dispatched to a mocked bridge; RU/EN/ZH/AR, RTL, agreement, explicit confirmation gate, startup restore blocked, no demo controls, Boosty visible and mock browser opening triggered by click, copy button with mock clipboard, no JavaScript errors.
- `python app.py --self-test`: PASS on sources; native/frozen Windows imports explicitly untested. Build requires the same check to pass on the frozen Windows EXE before Setup compilation.
- Python syntax compilation and `bash -n build_engine.sh`: PASS.
- Original Apple iTunes case log: confirmed, Update, one matching ECID, 24B156; 5892 + 6942 - 6251 + 150 = 6733 MiB. Original 3uTools log: suspected only, no valid numbers; does not authorize Cryptex recovery alone. No real identifiers/logs included.
- Compared with v1.2.0: core.py identical after ignoring VERSION; build_engine.sh and extensions.py byte-for-byte identical. The GUI has a stricter support link, Windows single-instance guard, and missing-window rejection before recovery. No change to original Cryptex formula, launch arguments, preflight or engine compilation.
- Public Boosty URL opened and resolved to SalmanTSP creator page with Donate visible. No payment attempted or verified.

## Module-by-module verification status

| Module | Verified here | Still needs native acceptance |
|---|---|---|
| Engine setup | shell syntax, unchanged script, revision references | fresh MSYS2 install, compile, USB driver compatibility |
| Device / USB | parser, single target, mocked commands, UI | actual Normal, Recovery, DFU, PnP |
| Logs / diagnostics | real case, synthetic error codes, discovery | variations of actual Apple Devices and 3uTools logs |
| Panic Analyzer | synthetic JSON/text cases, no false-positive case | real varied panic-full logs and copying from device |
| Firmware | synthetic IPSW manifest/hash, unsigned block, inventory and mock range download | actual signed IPSW catalog, download/resume, integrity on large files |
| Cryptex recovery | real-log calculation, mock preflight/revalidation, exact args/environment, consent gate, result parser | full real GUI recovery on separate affected test device |
| Standard Update | mocked preflight, known-error block, no override | actual supported separate test device |
| Backups | encryption gate and mocked Manifest.plist, UI | encrypted backup and independent restore test |
| History/export | local session analysis, UI, source review | real exports and Windows dialogs |
| Updates | unconfigured guard, mock GitHub response, UI | configure official repository, live requests, actual Authenticode |
| Donations | public page, exact URL validation, mock open/copy, UI languages | real Windows clipboard/browser, foreign payment and payout |
| Installer | static script review, WebView2 registry check verified against docs | compile, install, launch, upgrade, uninstall and publisher signing |

## Remaining blockers

Linux environment has no native Windows toolchain/Wine/PyInstaller Windows runtime; direct network access to source servers failed DNS. No SRecovery.exe or Setup.exe was compiled or executed here. The original patch checkout is not yet pinned to the original device-tested revision; official GitHub repo, author distribution license, real Windows acceptance, and signing are outstanding. Inno Setup/PyInstaller and actual USB operations cannot be marked PASS here. See Windows checklist. Do not publish as fully verified.

## Publication package review

- The author reported successful Windows EXE compilation, packaged self-test and Inno Setup compilation. The original build scripts then failed at checksum generation; the author was given a .NET workaround.
- Publication source fixes: explicit UTF-8 test read and Python SHA256 helper; installer script includes the proposed MIT license. All 71 source unit tests pass in Linux after these changes. The updated build scripts and installer have not been recompiled on Windows here. Runtime source, UI and engine build script are byte-for-byte unchanged from the original 1.2.1 archive.
- The existing author-built installer predates the new documentation and MIT notice. Rebuild before public distribution under the MIT license. No new native USB or GUI recovery test has been performed.
- The original patch revision and GitHub repository configuration remain outstanding. Use a draft release until review and acceptance are complete.
