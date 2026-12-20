# HD Recovery 1.21.0 — Windows x64


HD Recovery is a local diagnostic and recovery application for Windows. Original Cryptex method and patch: Senne / 3SENN. Restore engine: libimobiledevice / idevicerestore. Not affiliated with Apple.

## Сборка установщика / Build installer

1. Распакуйте архив полностью в новую локальную папку Windows 10/11 x64. Закройте другие экземпляры HD Recovery. Отключите iPhone — сборка не требует телефона.
2. Запустите `BUILD_SETUP.cmd`. При необходимости разрешите установку Python 3.13 x64 и Inno Setup из winget. Для загрузки зависимостей нужен интернет.
3. Сборщик запустит модульные тесты, соберёт EXE с PyInstaller, запустит встроенную автономную самопроверку уже собранного EXE и только после успеха перейдёт к ISCC.
4. При `SETUP BUILD SUCCESS` результат в `release/HDRecovery_Setup.exe`; контрольные суммы — `release/SHA256SUMS.txt`; отчёт самопроверки EXE — `release/self-test.json`. Приложение отдельно — `dist/HDRecovery.exe`.
5. При сбое отправьте `build-exe.log`, `build-setup.log` (если есть) и `dist/self-test.json` (если создан). Не используйте файл Setup от более ранней сборки как результат этой.

This archive contains source and a one-click Windows installer build script, not a precompiled installer. Run `BUILD_SETUP.cmd` on Windows. The build performs unit tests, freezes the app, runs its packaged self-test and invokes Inno Setup. Review `RELEASE_CHECKS.md` and `WINDOWS_VALIDATION.md` before distribution.

### Автономная сборка / Offline build

`BUILD_SETUP.cmd /offline` собирает установщик для машины без интернета. Он один раз скачивает официальный автономный установщик WebView2 в `vendor\`, вкладывает его в Setup и выдаёт `release/HDRecovery_Setup_Offline.exe` (около 150 МБ). Setup запускает эту копию молча, если среды WebView2 нет, и установка проходит без сети. Обычный Setup остаётся тем, что скачивает обновление.

`BUILD_SETUP.cmd /offline` builds the setup for a machine with no internet. It downloads Microsoft's WebView2 Evergreen standalone installer once into `vendor\`, carries it inside the setup, and writes `release/HDRecovery_Setup_Offline.exe` (about 150 MB). Setup runs that copy silently when the runtime is missing, so the install completes with no network. The small setup stays the one every update downloads, and it uses a runtime installer placed beside it when there is one.

`BUILD_EXE.cmd` builds the app without an installer. `START.cmd` runs the sources. The installer is per-user; it creates a Start menu shortcut, optional desktop shortcut, and Windows uninstall entry. Microsoft Edge WebView2 Evergreen Runtime is required, and the app draws nothing without it, so Setup now installs it instead of pointing at a page that cannot load without internet: it runs a copy of `MicrosoftEdgeWebView2RuntimeInstallerX64.exe` placed beside the setup, and the offline setup carries its own copy inside. If neither is there, Setup names the file to copy in and stops, and the app itself checks for the runtime before it opens a window and says what is missing instead of showing an empty frame. The separate MSYS2-based restore engine is not bundled. Apple drivers are installed by Setup rather than shipped inside it: the optional "Install Apple iPhone drivers" step downloads Apple Mobile Device Support from apple.com and the Apple USB driver from the Microsoft Update Catalog, checks both, and undoes what it changed when it fails. A silent install can leave it out with `/TASKS="!appledrivers"`. The app can detect the previously built engine or prepare a new one. Do not remove Apple drivers blindly.

## Драйверы Apple / Apple drivers

`drivers\Install-AppleDrivers.ps1` is the one place that installs drivers. Setup runs it
elevated when the "Install Apple iPhone drivers" task is ticked, and the same file can be run
by hand as administrator later; it is installed at
`%LocalAppData%\Programs\HDRecovery\drivers\Install-AppleDrivers.ps1`.

- Apple Mobile Device Support: `https://www.apple.com/itunes/download/win64` redirects to
  Apple's current iTunes package. The script reads the cabinet appended to that launcher,
  takes `AppleMobileDeviceSupport64.msi` out of it, checks that the MSI is signed by Apple
  Inc., and installs only that MSI. iTunes itself is never installed and Apple's launcher
  is never executed.
- Apple USB driver: the Microsoft Update Catalog package, pinned by URL and SHA256 in the
  script. AMD64 gets 538.0.0.0 (published 2023-10-01); ARM64 gets 552.0.0.0. The 552 package
  exists in the catalogue for ARM64 only. Before anything is added to the driver store the
  script reads the INF and refuses it unless it still carries `USB\VID_05AC&PID_1227` (DFU),
  `PID_1280` and `PID_1281` (recovery) and `Include=winusb.inf`.
- Logs: `%ProgramData%\HDRecovery\logs\apple-drivers-<date>.log`, one line per step, plus a
  result file the installer reads to put the outcome on its last page. A customer's failure
  is diagnosed from that log; ask for it before anything else.
- When a pinned URL stops serving the same file the step fails closed (hash mismatch) rather
  than installing something else. Re-resolve the package from the Microsoft Update Catalog,
  open its INF again, and update the URL, the hash and the version together in
  `Install-AppleDrivers.ps1` and in `test_apple_drivers.py`.

## Рабочие модули / Modules

- Overview, device, logs, firmware, settings and original Smart Recovery: find Apple/3uTools logs, validate ECID, build, Update variant, Cryptex evidence, IPSW size and checksum, signing status via IPSW.me, and `--no-action`. Native interactive restore console preserves upstream prompts. No automatic retry or erase flags.
- Smart Diagnostics: error codes plus actual log evidence; hints are not a hardware diagnosis.
- Panic Analyzer: local analysis of .ips/.panic/text reports, copy crash reports without removing them from device.
- Boot terminal: follows a capture of the phone's own console (iBoot and the restore ramdisk) and classifies each line; the noise is counted, not shown. Reads a file only, sends nothing to the phone.
- Device Toolbox: Normal/Recovery/DFU information when available; Apple USB inspection; targeted enter/exit Recovery and restart. Normal operations require one accessible, trusted iPhone.
- Firmware Center: local IPSW inventory, catalog, verification, download and resume; supports only compatible formats and workflows. Download requires a matching confirmed Update log for the original Cryptex workflow.
- Backups: requires previously enabled local encryption in Apple Devices/iTunes, trusted accessible iPhone; validates encrypted Manifest.plist. Does not bypass passcodes, Trust, or encryption. Cannot back up user data from Recovery mode.
- Standard Update: separate conservative scenario for a matching failed Update log without recognized Cryptex or other error hints, no Cryptex override. Not a general-purpose unrestricted flash mode.
- Service History: local restore sessions; 'Restore Finished' is not proof of data retention. Export summaries and diagnostics. Not a full service center CRM.
- Updates: GitHub release version checker is present, but disabled until the author configures `release_config.json` with the actual official `owner/repo`. Manual installer SHA256 and Authenticode inspection available; no automatic installation or certificate trust decision.

## Основной сценарий Cryptex / Original workflow

1. Obtain owner authorization; check backups. For irreplaceable data with no backup, consider a data recovery laboratory.
2. Prepare engine with iPhone disconnected, close other flashing applications, then connect a single affected iPhone in Recovery mode. Detect device.
3. Search logs or select the latest detailed Apple log for the same ECID. A 3uTools `-100` or `install_splat` alone is not sufficient. No blind retries. Auto-search can miss custom locations; use manual file/folder selection.
4. Select the matching original IPSW. Preflight checks firmware manifest and catalog signing/integrity. If signing is no longer available or evidence is incomplete, operation is blocked.
5. Read the calculated plan and accept the agreement for that specific operation. Confirm owner consent. Do not accept ERASE in the native console. Do not disconnect during writing.
6. After `Restore Finished`, allow iOS to boot and recover data. Check user data separately; make a backup with owner permission. If the operation fails, do not immediately retry.

The original formula and launch flags are unchanged: declared + free − needed + 150 MiB, applied through IDEVICERESTORE_CRYPTEX_SIZE_MIB only in the Cryptex scenario. The conservative range and checks are not removed. 6733 MiB was specific to the successful iPhone 11 case, never a universal parameter. Original engine script is byte-for-byte identical to v1.2.0. The core differs only by the version string.

## Языки / Languages

RU / EN / 简体中文 / العربية. Interface and agreement in four languages, language preference stored locally, Arabic RTL layout. The language list, labels, direction and every string come from translations.json: adding a language is a data change there, and test_localization.py refuses a language that is missing any value. Raw technical logs, certain diagnostic outputs, system dialogs and errors may remain in their source language or English. Setup itself is Russian/English. Donations are never required for any function.

## Проверки и публикация / Validation and publication

See `RELEASE_CHECKS.md` for the checks actually performed and `WINDOWS_VALIDATION.md` for the remaining validation. Native Windows compilation, WebView2 bridge, Apple USB, network downloads, actual device writes and installer installation/uninstallation have not been tested in the Linux review environment. The previous manual CLI recovery succeeded on one iPhone 11; this does not verify this GUI workflow or guarantee data preservation.

The app and installer are not Authenticode-signed unless the author separately signs them. SHA256 is integrity, not publisher authentication. Do not present this as a stable universally safe release until Windows acceptance tests and device tests are complete. No customer log, real device identifier, IPSW or binary engine is included. Diagnostic files can contain private identifiers: keep them local and redact before sharing.

## Авторство и зависимости / Attribution

- Interface and automation: HD Recovery. Original method and patch: Senne / 3SENN, https://github.com/3SENN/iphone-stuck-in-recovery-full-storage (repository CC0; patch license LGPL-2.1-or-later per upstream). Engine and libraries: https://github.com/libimobiledevice/idevicerestore and contributors.
- Original manual engine commits: idevicerestore `60192e97f87d1bbab5c493684e0a245b0966363f`, libtatsu `5be0a015d293fe942833ea4bf5d14d98e539fd4f`, libirecovery `d767ca577ad4bc365570a7ef079c8d9a8ab03baa`, libimobiledevice `a7c6a134fec64be56bf689032d0487f728e22d84`. Optional Apps-page tool: ideviceinstaller 1.2.0 `1762d5f12fc590b48877aac644ba3bccb72f33f9` (GPL-2.0, built on the user's computer by build_engine.sh, not bundled).
- Original 3SENN patch revision is not yet fixed: the build script records the commit and checks applicability, but upstream may change. Record the original local repository commit and patch SHA256 before public distribution, then pin and validate it. MSYS2 and pip package versions may change; `build-dependencies.txt` records the installed Python dependencies. No guarantee of reproducible native builds yet.
- Build collects third-party license notices. Review licenses and distribution rights (including all bundled dependencies and Inno Setup). The proprietary licence for the original HD Recovery application files is in LICENSE; it is not an open-source licence and the source stays private. Do not imply ownership of third-party code or use an unverified publisher certificate.

## Паника iBoot: справочник / The iBoot panic reference

`iboot_panic_reference.json` is data beside the tool, loaded at start and never code. `ibootref.py` reads it: the key is the decimal panic code plus the layer the block came from, every meaning of a code is shown, model-bound records are shown as cases and never as a meaning, and a repair step is shown only on the candidate line whose own record carries one. With the file absent the lookup is inert and the page says that no reference is installed.

The dataset is generated, not hand-edited. To regenerate it after the workbooks change:

```
pip install openpyxl python-docx
cd <directory holding iBoot_Panic_Master_Database_UPDATED.xlsx, iboot panic 15:16:17.xlsx, iBoot_Panic_Scientific_Reference.docx>
python3 build_reference.py          # writes iboot-panic-reference.json
```

The generator reads the three workbooks by file name and writes one JSON. Copy the result to `iboot_panic_reference.json` beside the tool, then run `python3 -m unittest test_ibootref` to re-check the counts (243 records: 140 numeric, 98 signature, 5 case; 92 records carry repair steps, 151 carry none).
