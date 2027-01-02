@echo off
setlocal EnableExtensions
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0"
set "PY="
set "LOG=%CD%\build-exe.log"
set "VENV=%CD%\.build-venv"
set "EXE=%CD%\dist\HDRecovery.exe"
echo HD Recovery 1.28.0 - Windows x64 build
where py >nul 2>nul
if not errorlevel 1 (
  py -3.13 -c "import sys,struct; assert sys.platform=='win32' and struct.calcsize('P')==8" >nul 2>nul
  if not errorlevel 1 set "PY=py -3.13"
)
if not defined PY if exist "%LocalAppData%\Programs\Python\Python313\python.exe" set PY="%LocalAppData%\Programs\Python\Python313\python.exe"
if not defined PY (
  where python >nul 2>nul
  if not errorlevel 1 (
    python -c "import sys,struct; assert sys.platform=='win32' and (3,10) <= sys.version_info[:2] <= (3,13) and struct.calcsize('P')==8" >nul 2>nul
    if not errorlevel 1 set "PY=python"
  )
)
if not defined PY goto install
:prepare
%PY% -c "import sys,struct; assert sys.platform=='win32' and struct.calcsize('P')==8"
if errorlevel 1 goto failed
%PY% -m venv "%VENV%"
if errorlevel 1 goto failed
set "VPY=%VENV%\Scripts\python.exe"
echo Installing build dependencies. Internet required.
"%VPY%" -m pip install -r requirements.txt "pyinstaller>=6.12,<7" >"%LOG%" 2>&1
if errorlevel 1 goto failed
"%VPY%" -m unittest test_core test_tss test_studio test_localization test_extensions test_apps test_release test_errors test_logcheck test_apple_drivers test_backupdata test_backup_types test_panicsensors test_console test_bootlog test_resources test_syslogrelay test_servicewatch test_webview2 test_applediag test_engine_refresh test_panicrank test_nandidentity test_mids test_forensics test_forensics_collect test_forensics_report test_forensics_backup test_forensics_timeline test_firmware_panel test_recovery_steps test_devicefiles test_crashlogs test_backupfiles test_devicerecord test_dfutimer test_power test_quick_panel test_prerestore test_logintel test_panicpath test_direction test_workshop test_match test_modem test_no_cyrillic>>"%LOG%" 2>&1
if errorlevel 1 goto failed
"%VPY%" -m pip freeze > build-dependencies.txt
if errorlevel 1 goto failed
if exist "%EXE%" del /q "%EXE%"
if exist "%EXE%" goto failed
echo Compiling one-file Windows EXE. See build-exe.log for details.
"%VPY%" -m PyInstaller --noconfirm --clean --windowed --onefile --noupx --name HDRecovery --icon app.ico --version-file version_info.txt --collect-all webview --collect-all pythonnet --collect-all clr_loader --exclude-module PyQt5 --exclude-module PyQt6 --exclude-module PySide2 --exclude-module PySide6 --add-data "ui.html;." --add-data "translations.json;." --add-data "release_config.json;." --add-data "build_engine.sh;." --add-data "README.md;." --add-data "agreement.txt;." --add-data "agreement.en.txt;." --add-data "agreement.zh.txt;." --add-data "agreement.ar.txt;." --add-data "device_names.json;." --add-data "device_ids.json;." --add-data "chip_names.json;." --add-data "model_facts.json;." --add-data "diagnostics_matrix.json;." --add-data "iboot_codes.json;." --add-data "error_codes.json;." --add-data "checkpoints.json;." --add-data "panic_sensors.json;." --add-data "panic_sensors_i18n.json;." --add-data "iboot_panic_reference.json;." --add-data "data/nand_lookup.json;data" --add-data "data/nand_matrix.json;data" --add-data "data/nand_packages.json;data" --add-data "data/syscfg_map.json;data" --add-data "data/mids.json;data" --add-data "data/panic_reference.json;data" --add-data "data/panic_reference_corrections.json;data" --add-data "data/logintel_links.json;data" --add-data "data/logintel_links.quarantine.json;data" --add-data "engine/payload.txt;engine" app.py >>"%LOG%" 2>&1
if errorlevel 1 goto failed
if not exist "%EXE%" goto failed
echo Running packaged EXE self-test (no USB or internet).
if exist "%CD%\dist\self-test.json" del /q "%CD%\dist\self-test.json"
start "" /wait "%EXE%" --self-test "%CD%\dist\self-test.json"
if errorlevel 1 goto failed
if not exist "%CD%\dist\self-test.json" goto failed
REM The version the build must report is the one core.py declares, never a literal here:
REM a stale literal in this line failed the 1.20.0 build while the app itself was correct.
"%VPY%" -c "import json,core; d=json.load(open(r'dist/self-test.json',encoding='utf-8')); assert d['ok'] is True and d['frozen'] is True and d['version']==core.VERSION and d['platform']=='nt'; print(d)" >>"%LOG%" 2>&1
if errorlevel 1 goto failed
"%VPY%" collect_licenses.py >>"%LOG%" 2>&1
if errorlevel 1 goto failed
"%VPY%" hash_release.py --app-only >>"%LOG%" 2>&1
if errorlevel 1 goto failed
echo.
echo BUILD SUCCESS
 echo %EXE%
if /i "%~1"=="/batch" exit /b 0
explorer.exe /select,"%EXE%"
pause
exit /b 0
:install
echo Native Windows Python x64 3.13 was not found.
choice /C YN /M "Install Python 3.13 using winget"
if errorlevel 2 exit /b 1
winget install --id Python.Python.3.13 --exact --architecture x64 --accept-package-agreements --accept-source-agreements
if errorlevel 1 goto failed
if not exist "%LocalAppData%\Programs\Python\Python313\python.exe" goto failed
set PY="%LocalAppData%\Programs\Python\Python313\python.exe"
goto prepare
:failed
echo BUILD FAILED. Send build-exe.log if present.
if exist "%LOG%" powershell.exe -NoProfile -Command "Get-Content -LiteralPath $env:LOG -Tail 35"
if /i not "%~1"=="/batch" pause
exit /b 1
