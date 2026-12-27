# Mac restore and revive from Windows: what is built, and the licence answer

Branch `feature/mac-restore`. Off main `fd78719`. Not merged, no release, no version bump.

This page lets a technician take a T2 or Apple Silicon Mac that is already in DFU, choose a
local macOS IPSW, and run either an erase-and-restore or a revive, keeping every line the
engine printed. It is the work the research settled on 21 December and nothing had been built
on until now.

## The licence answer, from the package and not from reasoning

The question was whether restorekit statically bundles LGPL usbmuxd into one binary, which
would have been a blocker. It does not work out that way, and the difference matters:

- `Cargo.toml` (workspace): `license = "Apache-2.0"`.
- `.gitmodules` vendors eight libraries as submodules built from source, including
  `crates/restorekit-sys/vendor/usbmuxd` from `libimobiledevice/usbmuxd`, and
  `crates/restorekit-sys/vendor/libusb`.
- `NOTICE`, "Per-platform licensing of distributed binaries":

  > Linux and Windows binaries additionally statically link usbmuxd, which is
  > GPL-3.0-or-later. A binary that links GPL-3.0 code is, as a combined work, conveyed under
  > the GNU General Public License, version 3. GPL-3.0 is compatible with Apache-2.0 in this
  > direction, so the restorekit source remains Apache-2.0, but the Linux and Windows release
  > binaries as distributed are GPL-3.0. Their complete corresponding source is this
  > repository.

So usbmuxd is **GPL-3.0-or-later, not LGPL**, and it is linked statically on Windows. Making
it a separate DLL would not settle anything: the obligation comes from the combined work, and
splitting the file does not remove it. The accurate statement is that **restorekit-cli.exe for
Windows is a GPL-3.0 binary**, lawfully so, because its complete source is published.

The other libraries (libirecovery, libimobiledevice, libplist, libusbmuxd, libimobiledevice-glue,
libtatsu, idevicerestore) are LGPL-2.1-or-later and statically linked too; their relink
provision is met the same way, by the complete source of the project.

### What this branch does about it

Nothing is bundled. `macrestore.py` looks for an installed `restorekit-cli` (the command-line
build) in a configured path, the app data folder, the app folder, or `PATH`, and starts it as a
separate process. The page says so in one sentence, with the download address. That keeps HD
Recovery's own payload exactly as it is today: no new binary, no new notice, no new obligation.

It deliberately does not look for `restorekit.exe`: on Windows that name is the desktop app
(`.github/workflows/release-app.yml`), which would open a window and never answer a subcommand.

### If he ever wants to bundle it

The shape that would be lawful, in the order it has to happen:

1. Ship `restorekit-cli.exe` as its own file, started as a child process (it already is), never
   linked, and keep it out of HD Recovery's own licence claims the way
   `THIRD_PARTY_NOTICES.txt` already handles the GPL-2.0 `ideviceinstaller.exe`.
2. Ship the GPL-3.0 text beside it, plus restorekit's `NOTICE` and its `LICENSE` unchanged.
3. Ship the complete corresponding source for **the exact binary built**: the restorekit tree at
   a pinned commit *and* the revision of every submodule it was built against. The release
   assets alone are not enough if the binary was built from a different revision.
4. A written offer valid for three years, at no charge beyond the cost of delivery, and a
   published build recipe, so anyone can rebuild the binary.

Until all four exist, the binary stays out.

## What entering DFU needs, and why software cannot do it

Putting one of these Macs into DFU means a USB-PD VDM exchange with its port controller, over
the cable, before the Mac is a USB device at all. Windows has no supported path to send those
VDMs, so the Mac has to be put into DFU by a USB-PD dongle on the cable (restorekit's open
hardware, or any VDM-capable one). This is stated in one sentence above the buttons, and it is
repeated in every answer that says no device was found, because a Mac that never appears is the
normal result of not having the dongle, not evidence of a fault.

## What the module can prove without a Mac on the bench

- **Finding the program.** Configured path, then the app data folder, then the app folder, then
  `PATH`. A missing program is its own sentence, not an empty device list.
- **Reading the device list.** `restorekit --json list`, parsed from the last line that is a
  JSON object with a `devices` key, so a loader warning on the same stream cannot break it.
  Only Macs (`Mac…,n` and `iBridge…,n`) are taken; iPhones and iPads stay on their own pages.
- **The Windows view, independent of any driver.** `HKLM\SYSTEM\CurrentControlSet\Enum\USB`,
  filtered to VID 05AC, with the `Service` value of each instance. This is what lets the page
  tell "nothing is cabled" from "cabled and no driver is bound" — the second one is answered
  with `restorekit setup-driver`. PIDs are restorekit's own table: 0x1227 DFU, 0x1280–0x1283
  recovery, 0x1881 the dongle's KIS interface (the host side, never a target).
- **The firmware file, by its contents.** The IPSW is opened as a zip and its own
  `BuildManifest.plist` is read: a Mac IPSW is one whose build identity carries
  `Info.MacOSVariant`, the exact field idevicerestore reads to choose the macOS restore path
  (`src/restore.c`, `extract_macos_variant`). An iPhone IPSW is refused by name before any
  command is built. When the manifest lists `SupportedProductTypes` and the connected Mac is not
  among them, the page says which model the file is for.
- **The command line.** Two commands only: `restorekit-cli --json restore --ipsw <file> --ecid
  <hex> --yes` and `restorekit-cli --json revive --ipsw <file> --ecid <hex>`. An ECID is
  normalised to one hex form (a bare all-digit string is decimal to restorekit, so it is
  converted rather than prefixed). Anything that is not one of those two actions is refused, and
  a token list (`--custom`, `--pwn`, `--ignore-errors`, `--no-input`, `-c`, `-p`) is refused even
  if a caller manages to get it that far.
- **A restore needs the second press.** `run()` refuses a `restore` without `confirmed=True`;
  the page's first press only prints the sentence that says the disk is erased.
- **The report.** Every line is written to a timestamped `.ndjson` beside a `.txt` summary
  (action, command, exit code, steps, time, last step, log path). NDJSON events are read in both
  serde shapes (`{"RestoreStep":{…}}` and `{"event":"RestoreStep",…}`), because the report must
  not depend on which one a future release prints.

`test_macrestore.py` runs all of that with no Apple hardware and no restorekit: 36 tests.

## What is not verified, and will not be claimed

- **No Mac has ever been put in DFU from this page, and none has been restored or revived by
  it.** Nothing here has touched a T2 or Apple Silicon machine. The device list, the modes, the
  ECID and the `driver_ready` flag are read from restorekit's documented JSON, not from a
  capture on a real machine.
- **The exact JSON field names are from the source at the time of writing**
  (`crates/restorekit/src/device.rs`, `Device`; `crates/restorekit-cli/src/commands/list.rs`).
  If a release renames `identity.identifier` or `driver_ready`, the page shows no Macs rather
  than a wrong one — that is the failure mode, and it is worth one run against a real release
  binary to confirm before it reaches a student.
- **The UAC prompt during a restore is read from the source, not observed**
  (`crates/restorekit/src/driver.rs`: a restore relaunches the binary elevated to run the
  driver watcher). Whether it appears once, and how it looks, needs one real run.
- **`restorekit setup-driver` is not run by this page.** The page tells the technician the
  command; running an elevated driver install from inside the app is a decision for him, not a
  side effect of pressing Check.
- **No progress streaming.** `mac_run` runs to completion and returns the report; the stage line
  updates from the parsed steps, but the page does not repaint a progress bar.

## The first run on a real machine should answer

1. Does `restorekit-cli --json list` show the Mac with `identity.identifier` set and
   `driver_ready: true` after `setup-driver`?
2. Does the page's ECID match what restorekit prints?
3. Does a revive finish, and does the `.ndjson` parse into steps the summary can name?
4. Does the erase path ask for UAC once, and does the restore survive it?
