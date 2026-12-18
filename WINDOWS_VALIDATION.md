# Windows acceptance checklist — HD Recovery 1.21.0

This checklist is for the author. Do not use the recovered customer's working iPhone.

Items marked [x] are checked by `python acceptance.py` on every build, against the built
release folder. Everything left as [ ] needs a person, and the script prints those in
order so the rest can be done in one sitting.

## Build and installation (without phone)

- [ ] Extract the archive, run BUILD_SETUP.cmd, confirm SETUP BUILD SUCCESS.
- [x] Check release/self-test.json: ok=true, frozen=true, platform=nt, version=1.21.0, cryptex_mib>0. Acceptance script, every build.
- [x] Verify SHA256SUMS.txt against actual Setup and app. Acceptance script, every build. Keep build-exe.log and build-setup.log.
- [ ] Install on clean Windows 10/11 x64, verify WebView2 detection, launch and optional desktop shortcut. Use a machine that has never had iTunes or the Apple Devices app, so the Apple driver step runs for real.
- [ ] Navigate all 19 pages, switch through every language in the menu; close and reopen to verify persistence. Verify Arabic RTL and agreement.
- [x] The Support page was removed; check that no navigation entry, link or dialog still points at it. Acceptance script, every build.
- [ ] Launch second app instance; it must not open another operative window. Try updating/uninstalling while app is open; installer should ask to close it.
- [ ] Test upgrade from earlier version, uninstall; ensure personal logs, firmware and backups are not deleted.

## Device operations (owned test devices only)

- [ ] Prepare engine from a clean environment with phone disconnected. Verify original patch revision and tool versions. Confirm Apple drivers working: Setup now installs them itself, but no one has watched that happen on a clean machine yet, so this item stays open until the Apple drivers section below is done. Test Normal/Recovery/DFU detection and one-device targeting.
- [ ] Use known sample logs: confirmed Cryptex, suspected 3uTools, unrelated errors, prior success, wrong ECID, wrong firmware; confirm fail-closed behavior.
- [ ] Test local firmware search, catalog, signed firmware, download/resume with interruption, hash failure and correct file verification. Never install an unsigned or mismatched IPSW.
- [ ] Test panic analyzer against real model-specific logs; copy reports using -k; check source reports remain on device.
- [ ] Verify Normal info, battery/memory (if exposed), explicit confirmation for recovery/restart, and encrypted backup on a trusted test iPhone. Verify backup recoverability independently.
- [ ] On a separate affected test iPhone with consent and backups, run the Cryptex workflow: log selection, preflight, exact proposed value, agreement, native console, full operation, boot and verification of user data. Do not accept ERASE. Check history/export afterwards. Run Standard Update separately on an appropriate test device.
- [ ] Confirm failures remain failures and that success message does not claim data retention.

## Apple drivers (now installed by Setup, still untested on a clean machine)

Setup offers a step that installs the two things a clean Windows machine lacks: Apple Mobile
Device Support (taken from Apple's own iTunes package, without installing iTunes) and the
Apple USB driver that binds WinUSB to the DFU and recovery device IDs (taken from the
Microsoft Update Catalog). It runs `drivers\Install-AppleDrivers.ps1` elevated, writes every
step to `%ProgramData%\HDRecovery\logs\apple-drivers-*.log`, and undoes what it changed if
it fails. What has been checked here, and what has not:

- [x] Both packages were downloaded and opened on 2026-12-18. AMD64 package 538.0.0.0 and
      ARM64 package 552.0.0.0 each list `USB\VID_05AC&PID_1227` (DFU), `PID_1280` and
      `PID_1281` (recovery), bind them through `winusb.inf`, and publish the WinUSB
      interface GUID `{664be590-54bd-4964-8a8c-6cd1314f6dc2}`. The catalogue carries 552
      for ARM64 only, so AMD64 machines get 538; the script checks the INF it receives and
      refuses anything that does not carry those device IDs. Acceptance script, every build
      (the pins are read from the script by `test_apple_drivers.py`).
- [x] Apple's iTunes package was downloaded and read: `AppleMobileDeviceSupport64.msi` sits
      in one cabinet appended to the launcher, the MSI is signed by Apple Inc., and it
      contains no driver files at all, which is why the catalogue package is a second step.
      The script reads the cabinet out instead of running Apple's launcher.
- [ ] Run Setup on a clean Windows 10/11 x64 with no iTunes and leave the driver step
      ticked. The finished page must say "Apple iPhone drivers: ready", the log must hold
      the msiexec exit code, the pnputil output and the driver version, and
      `pnputil /enum-drivers` must then list `AppleUsb.inf`.
- [ ] Repeat on a machine with no internet: the step must be skipped with its reason on the
      finished page, Setup must still complete, and running
      `%LocalAppData%\Programs\HDRecovery\drivers\Install-AppleDrivers.ps1` as administrator
      once online must install them.
- [ ] Decline the UAC prompt on purpose: Setup must complete, and the finished page must say
      the drivers were not installed and where the script is.
- [ ] Connect a phone in recovery mode and again in DFU mode after the step: Device Manager
      must show Apple Recovery (iBoot) and Apple Recovery (DFU), and irecovery must see the
      device without Zadig.
- [ ] Force a failure (block `catalog.s.download.windowsupdate.com`, or interrupt the
      download): the run must remove the driver package it added and the MSI it installed,
      and the log must say that it did.
- [ ] Uninstall HD Recovery and confirm the drivers stay: they are machine-wide and shared
      with iTunes, so removing them would break other tools.
- [ ] Test on Windows on ARM if one is available: the script picks the ARM64 package there,
      and nobody has run that path.

## Before public release

- [ ] Record original patch commit and SHA256 from the successful manual checkout, pin it and rebuild. Verify third-party license and source availability. The distribution licence is in LICENSE.
- [ ] Configure the real official GitHub repo in release_config.json; verify release lookup with actual signed distribution. Build checksum alone is not a signature.
- [ ] Sign app and installer with publisher certificate if available; independently verify published checksums and signer. If unsigned, accurately disclose it.
- [ ] Redact any serial, ECID or other customer data in shared logs and videos. Do not distribute original case logs.
