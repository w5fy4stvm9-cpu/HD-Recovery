# Changelog

## 1.7.0 — December 12, 2026
The panic analyzer reads the sensor table, and says nothing where the workbook contradicts itself.

### Panic Analyzer
- Sensor codes from a panic log are mapped to a component for the model series: 0x600000 on a 17 Series is the tail flex cable, on an 18 / Duo it is the charging flex and barometer with the U4400 traces named.
- The iPhone 18 and Duo rows are in, including the upper bits 25 to 32 that the workbook marks as not mapped: those show as not mapped and name no component.
- Every row keeps the workbook's own label: High, Medium, Reference, or Unclassified where the workbook has no label. Nothing is inferred.
- The layer is decided before anything is mapped. A sensor-array bitmask (hex or the large decimal), an iBoot panic number and a named sensor such as mic1 are three different tables. An iBoot number is never read as a sensor code, and a log carrying both answers each layer separately.
- Where the workbook gives a code two readings, the panel says so and shows neither as the answer, naming the series it belongs to. The same holds where a code is model-dependent: the row is shown as a caution, not as a component.
- thermalmonitord is contested between the panic workbook (a flex or sensor path) and the RFFE workbook (the PA and envelope tracker path). Both readings are shown; neither is chosen.
- The 18 / Duo mapping sheet has no confidence column, so those rows carry the explicit Unclassified label rather than a blank slot.

### Packaging
- test_panicsensors joins the build's test list, and panic_sensors.json is bundled with the other data files.

## 1.6.0 — December 12, 2026
The backup reader covers the data a technician actually asks for, and shows what it would give before it writes anything.

### Backup reader (Backups tab)
- Nine data types now: photos and videos, WhatsApp, SMS and iMessage, call history, Safari history, notes, calendar, and the accounts and contacts from 1.5.0. One checkbox per type, in that order on screen.
- The schemas follow iLEAPP's current modules rather than the older script: ChatStorage.sqlite (ZWAMESSAGE, ZWACHATSESSION, ZWAMEDIAITEM with ZMEDIALOCALPATH), sms.db (message, handle, chat), CallHistory.storedata (ZCALLRECORD), History.db (history_items, history_visits), NoteStore.sqlite (ZICCLOUDSYNCINGOBJECT plus the zlib-compressed body in ZICNOTEDATA), Calendar.sqlitedb (CalendarItem), and the image and video files under CameraRollDomain.
- The estimate comes before anything is written: items and size for each type and in total, with the missing files named. Nothing is created until the export button is pressed.
- The export writes one folder per type inside one job folder in the reports folder, a JSON file per type, and reports every type as exported, skipped with the reason, or failed with the reason.
- Progress runs while it works, and a long media export reports the file it is on.
- From iOS 16 a message body often sits in attributedBody as a typedstream blob instead of the text column. Those rows say their body is there rather than showing as an empty message.
- Read only: each reader asks the database what it holds, a database without the table it needs is refused rather than half-read, and nothing here touches a plan, a signing check or a restore.

### Packaging
- test_backup_types joins the build's test list. The packaged self-test checks that the type table is complete and that the window offers every type.

## 1.5.0 — December 12, 2026
The accounts and contacts stored on the device, and a command line for the app's own verbs.

### Accounts & Contacts (Backups tab)
- New section in the Backups tab: point it at a local iPhone backup and it reads the account usernames (the Gmail, iCloud or Hotmail address) with their account type, and the contacts with their names, phone numbers and emails. Nothing is read until the button is pressed.
- A backup made by this app is encrypted, so the section asks for the backup password. The password unlocks the backup keybag in memory, is never stored and never leaves the machine. A wrong password is reported as a wrong password, not as an empty phone.
- The decryption is the app's own: the backup keybag, the two-stage PBKDF2 the backup password goes through, RFC 3394 key unwrapping and AES-CBC in backupcrypto.py, pinned to the published FIPS-197 and NIST vectors. No third-party cryptography package is added.
- A file missing from the backup is named with its reason, so a protected file never reads as "this phone has no contacts".
- Read only: no plan, no signing check, no preflight and no restore path is touched. The answer is written to the reports folder on this computer and nowhere else.

### Commands tab
- New sidebar page: the app's own operations as typed commands, with help listing every command and its parameters and a scrollback of what ran and what came back.
- The commands are the app's verbs, not a shell: help, status, device, log, errors, plan, signing, backup, accounts, restore. Nothing here starts a process or hands text to the operating system.
- Each command calls the same method the matching button calls, so a typed command and a click cannot drift apart; restore from the console goes through the same owner confirmation dialog as the button.

### Packaging
- test_backupdata and test_console join the build's test list, and the packaged self-test now loads the backup reader and the console command table.

## 1.4.3 — December 12, 2026
Log check: paste a restore log and see where it stopped.

### Log check view
- New sidebar page next to Errors, plus a "paste a log instead" link on the Overview log panel. Paste a full idevicerestore, iTunes or 3uTools log and the view walks its checkpoint lines in order.
- The stop point is the last real failure, not the last line: a FAILURE line that carries result=0 did not fail, and the cleanup checkpoints (0x0647, 0x0648, 0x06C2, 0x06C6, 0x067C, 0x1613) print the previous failure's message again, so they are marked as a replay and never become the stop point.
- The 3uTools "Congratulations! Flashing completed successfully" line after a real failure is reported as a trap, not as success.
- The stop point names the checkpoint code, its log identifier, the workbook's reading of it, the result it ended on and the restore error the workbook links to it, with a button that hands that error to the Errors view.
- 0x1001 and 0x2001 mean two different things each and are shown with both readings instead of one guess.
- The device and firmware the log names (ProductType, build, iOS version, ECID) are shown above the steps.
- Identifiers stay byte for byte in every language; only the prose is translated, into ru, en, zh and ar. Every entry says whether it is an identifier, an identifier with a gloss, or prose, and a workbook reading that describes a failure is not shown next to a step that did not fail.
- Read only: nothing here touches a plan, a signing check or a restore.

### Packaging
- error_codes.json and checkpoints.json are now bundled into the Windows build. They were missing from the PyInstaller data list, so the Errors view and the log check had no data in the packaged EXE. The packaged self-test now loads both files and fails the build when either one does not answer.

## 1.4.2 — December 12, 2026
The Errors cards say where each entry came from.

- Every card carries a source line: the file and sheet the row was read from, the workbook's own label (SOURCE, FIELD, HIGH, MEDIUM, MODERN, COMMUNITY, FIELD CASE) and what that label means in words, for example "written in the reference, not confirmed by a measurement".
- The workbook says on its methodology sheet that it is an independent diagnostic aid and not official Apple documentation, so every card says that too. No row is given provenance it does not have.
- Entries whose reading comes from the panic review instead of the workbook name error_codes_review.json and say it is not the workbook. Rows taken from the quick-lookup sheet, which has no confidence column, show the file and the sheet and no label rather than an invented one.
- A closing line on each card marks the blocking / informational flag as the app's own reading of the row, not a workbook label.
- Display only: no change to parsing, to the data, to the restore path or to the version.
- The release workflow now refuses to publish a version that already has a tag. It stops the publish step with a message naming the version, publishes nothing, and fails the run, so one version number can never point at two different builds.

## 1.4.1 — December 12, 2026
Corrects the panic entries in the Errors view and closes the hex hole in the parser.

### iBoot panic numbers
- 109, 190 and 224 now carry the readings the panic review left standing instead of a bare boundary note. 190 shows AOP / sensor hub with its A16-and-newer scope, and NAND only as "also seen labelled NAND", never as the headline. 224 shows PMIC / i2c0 against the one real case (iPhone 7, d10ap, literal "iBoot Panic :224", i2c0 failure plus PMU setup write failed). 109 shows NAND as recognised but not verified, with no model or log text behind it. 79, 258 and 2321 stay bare boundary entries.
- A DDR-training reading for those three numbers is rejected and recorded in error_codes.json under meta.panic_review.rejected. It comes from a decimal and hex mix-up in the newer source file, which pairs 109 with 0x204, 190 with 0x208 and 224 with 0x20A, while 109 is 0x6D, 190 is 0xBE and 224 is 0xE0. The DDR readings belong to a hex-coded registry, not to these decimal codes.
- Panic readings live in error_codes_review.json, apart from the workbook, and each one carries its own confidence line.
- The parser now reads the way the log prints a panic ("iBoot Panic :224") without turning timestamps into codes.
- The English card for a panic number showed an internal label instead of the sentence; it now reads as written, and a test fails if an internal token ever reaches a card again.

### A hex number is not a decimal code
- Hex literals are dropped before any lookup, so 0x226 is never read as 226 (it is 550) and 0xE0 is never read as 224. A test pins the rule together with the decimal and hex pairs the source got wrong.

## 1.4.0 — December 12, 2026
Read-only restore error code reference.

### Errors view
- New sidebar page next to Panic Analyzer. Paste a code (4013, -100, -9800, 1600) or a whole log line: every code in it is extracted, and versions, sizes, ECIDs, hex addresses and percentages are ignored.
- Per code the view shows the ranked candidate domains with the context that separates them, the technician action, the "do not assume" line, the progress stage and the source confidence.
- Where the workbook documents competing readings (4013, 4014, 4015, 14, 9, 56, 3, -10, 1110, 1113, 53, 75) every candidate is shown with its own context; nothing is collapsed to a single hint.
- Each code is flagged blocking (a hardware candidate is listed, so a blind retry burns time and can cost a board) or informational (environment, software, server, signing).
- Data comes from `error_codes.json`, built by `tools/gen_error_codes.py` from the technician workbook: 94 codes, 49 of them with competing candidates. No row is typed by hand.
- The view is read only. It never gates a restore and does not change how the standard update or the restore preflight decide; test_errors.py checks that the module cannot reach the restore path and that a lookup leaves the plan and the window state untouched.
- Destructive 3uTools steps (DFU, erase, Fix Flash) are not carried over as instructions: the safe part of the same instruction is kept and every replacement is recorded in `error_codes.json` under meta.sanitized. iBoot panic numbers (79, 109, 190, 224, 258, 2321) are recognised and named as a different layer instead of being given restore advice.
- Every sentence in the data file is a key in translations.json, so the view answers in Russian, English, Chinese or Arabic; test_localization.py now fails if the data file carries a string the catalogue does not.

## 1.3.0 — December 12, 2026
First release with the Apple signing gate and one catalogue for every visible string.

### Apple signing check before a restore
- The preflight now asks Apple's own signing server (TSS) whether it still signs the selected build for the connected iPhone, using that IPSW's BuildManifest and the device ECID, and blocks the restore when Apple says no. Until now the only signing evidence was the IPSW.me catalog row, which is cached and can lag a revocation.
- The check runs twice: in the preflight the technician reads and approves, and again in the last revalidation immediately before the engine starts, so a revocation between the two still blocks the run.
- A failed or unreachable TSS check blocks the restore with a readable reason instead of letting the engine discover it after the device has been worked on.
- Firmware Center "Check IPSW" now reports the live TSS result for the connected device, and the dashboard shows the signing state next to the IPSW.
- No device write, no ticket stored, and nothing sent beyond the ECID, board and chip IDs from the manifest, and random nonces for the single request.
- New test_tss.py unit tests (15, no network); the packaged self-test also covers the request shape. Version string unchanged.

### Every visible string comes from the catalogue
- No user-visible text is left in code. All 137 message strings in core.py, extensions.py, tss.py and app.py now go through the translator at the point they are raised or logged, and every interface string lives in translations.json. Russian is the source text (the key); English, Chinese and Arabic carry a value for every key.
- translations.json now also declares the languages themselves (code, name, short label, `lang` tag, text direction). The language buttons in the window, the language list in the app and the RTL switch are read from that file, so adding a language is a data change: append it to `languages`, fill its values in `strings`, and the interface shows it.
- A language that is missing a single value fails the build: test_localization.py checks completeness, checks that every string the code shows and every Russian text node in the interface exists in the catalogue, and checks that adding a language needs no code change.
- Agreement text falls back to English when a new language has no agreement file yet, instead of failing.
- Diagnostic hint tables (error codes, panic markers) were moved to the same catalogue.

## 1.2.2 — maintenance preview
- Official GitHub repository configured. Startup and manual release checks include published previews and stable releases with installer and SHA256 assets. Numeric version comparison, localized status and official release page action. No automatic download or execution.
- The update check does not alter recovery plans or device state.
- Windows UTF-8 and Python SHA256 build fixes retained.
- Cryptex algorithm and engine build script unchanged.
- Native Windows build/acceptance and real-device GUI recovery remain pending for this version.

## 1.2.1 — public preview candidate
- Boosty and Sberbank donation options, four interface languages.
- Single-instance guard and packaged self-test before installer compilation.
- Retained original Cryptex recovery algorithm and engine build script.
- Source publication fixes: explicit UTF-8 in the version test, Python SHA256 helper instead of PowerShell Get-FileHash, documentation and proposed MIT license. These are source-package/build changes after the author's first 1.2.1 binary build; a fresh build is needed for the updated documents to be embedded. No change to device recovery code.
- Native Windows compilation and packaged self-test were reported successful by the author; real GUI recovery and clean-install acceptance are still pending.

## 1.2.0
- Smart Diagnostics, Panic Analyzer, Device Toolbox, Firmware Center, encrypted backups, Standard Update, local service history and manual update checking.

## 1.1.x
- Russian, English, Simplified Chinese, Arabic and optional donations.

## 1.0.0
- Installer build, removed demo mode, retained local diagnostics and recovery workflow.
