# Windows acceptance checklist — HD Recovery 1.11.14

This checklist is for the author. Do not use the recovered customer's working iPhone.

## Build and installation (without phone)

- [ ] Extract the archive, run BUILD_SETUP.cmd, confirm SETUP BUILD SUCCESS.
- [ ] Check release/self-test.json: ok=true, frozen=true, platform=nt, version=1.11.14, cryptex_mib=6733.
- [ ] Verify SHA256SUMS.txt against actual Setup and app. Keep build-exe.log and build-setup.log.
- [ ] Install on clean Windows 10/11 x64, verify WebView2 detection, launch and optional desktop shortcut.
- [ ] Navigate 14 sections, test all 4 languages; close and reopen to verify persistence. Verify Arabic RTL and agreement.
- [ ] Open Support; check Sberbank clipboard and Boosty default-browser link. Test foreign donation independently if available.
- [ ] Launch second app instance; it must not open another operative window. Try updating/uninstalling while app is open; installer should ask to close it.
- [ ] Test upgrade from earlier version, uninstall; ensure personal logs, firmware and backups are not deleted.

## Device operations (owned test devices only)

- [ ] Prepare engine from a clean environment with phone disconnected. Verify original patch revision and tool versions. Confirm Apple drivers working. Test Normal/Recovery/DFU detection and one-device targeting.
- [ ] Use known sample logs: confirmed Cryptex, suspected 3uTools, unrelated errors, prior success, wrong ECID, wrong firmware; confirm fail-closed behavior.
- [ ] Test local firmware search, catalog, signed firmware, download/resume with interruption, hash failure and correct file verification. Never install an unsigned or mismatched IPSW.
- [ ] Test panic analyzer against real model-specific logs; copy reports using -k; check source reports remain on device.
- [ ] Verify Normal info, battery/memory (if exposed), explicit confirmation for recovery/restart, and encrypted backup on a trusted test iPhone. Verify backup recoverability independently.
- [ ] On a separate affected test iPhone with consent and backups, run the Cryptex workflow: log selection, preflight, exact proposed value, agreement, native console, full operation, boot and verification of user data. Do not accept ERASE. Check history/export afterwards. Run Standard Update separately on an appropriate test device.
- [ ] Confirm failures remain failures and that success message does not claim data retention.

## Before public release

- [ ] Record original patch commit and SHA256 from the successful manual checkout, pin it and rebuild. Verify third-party license and source availability. The distribution licence is in LICENSE.
- [ ] Configure the real official GitHub repo in release_config.json; verify release lookup with actual signed distribution. Build checksum alone is not a signature.
- [ ] Sign app and installer with publisher certificate if available; independently verify published checksums and signer. If unsigned, accurately disclose it.
- [ ] Redact any serial, ECID or other customer data in shared logs and videos. Do not distribute original case logs.
