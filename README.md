<div align="center">
  <img src="assets/logo.png" width="120" alt="HD Recovery" />
  <h1>HD Recovery</h1>
  <p><strong>iPhone recovery and diagnostics on Windows</strong></p>
  <p>Free · Windows 10/11, 64-bit</p>
</div>

## What is HD Recovery?

A local Windows tool for an iPhone that stays in Recovery mode after an update failed because the storage filled up (error `-100` or `install_splat`). It recalculates the `Cryptex1,SystemOS` size and restarts the update without erasing the device, so iOS can free the space itself and finish the update.

Alongside that, it reads Apple and 3uTools restore logs and writes a note for each error it finds, and it includes a panic analyzer, IPSW management, encrypted backups for devices it can read, and a local session history.

> **Your data is not guaranteed.** An update writes to the device, and iOS may clear caches, photos, emails and apps while it frees space. The tool does not bypass the passcode, Activation Lock or Apple signing. Take a backup before any step, and if the data has no other copy, talk to a specialist first.

## Requirements

- Windows 10 or 11, 64-bit.
- Microsoft Edge WebView2 Runtime.
- Apple Mobile Device drivers (they come with iTunes or the Apple Devices app).
- Internet the first time, to prepare the restore engine and download the IPSW.
- An IPSW signed by Apple, for the same device model and the same iOS version that failed, or newer.

## Run from source

Double-click `START.cmd`, or:

```powershell
py -m pip install -r requirements.txt
py app.py
```

`requirements.txt` only lists `pywebview`. The restore engine is prepared from inside the app on Windows; details are in [BUILDING.md](BUILDING.md).

## Build the exe

```powershell
BUILD_EXE.cmd
```

It creates a `.build-venv` environment, installs `pyinstaller` and `pywebview`, runs the tests, and produces `dist\HDRecovery.exe` (single file, no console).

## Build the installer

```powershell
BUILD_SETUP.cmd
```

It calls `BUILD_EXE.cmd` first, then builds with Inno Setup 6 from `HDRecovery.iss` and produces `release\HDRecovery_Setup.exe` with `release\SHA256SUMS.txt`. If Inno Setup is not installed, the script downloads it from winget.

## License and origin

This tool is built on the SRecovery project by SalmanTSP, and the original code is licensed MIT.

The original project files stay under the [MIT](LICENSE) licence, copyright 2026 SalmanTSP, and the bundled libraries, patches and firmware keep their own terms, listed in [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt). The original Cryptex method and patch come from [Senne / 3SENN](https://github.com/3SENN/iphone-stuck-in-recovery-full-storage), and the restore engine from [libimobiledevice](https://github.com/libimobiledevice/idevicerestore).
