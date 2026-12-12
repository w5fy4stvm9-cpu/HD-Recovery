# Changelog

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
