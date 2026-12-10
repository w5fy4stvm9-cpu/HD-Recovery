@echo off
setlocal EnableExtensions
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0"
set "SETUPLOG=%CD%\build-setup.log"
set "SETUP=%CD%\release\HDRecovery_Setup.exe"
echo HD Recovery 1.2.2 - Windows x64 setup build
call "%~dp0BUILD_EXE.cmd" /batch
if errorlevel 1 goto failed
call :findcompiler
if defined ISCC goto compile
echo Inno Setup 6 compiler not found. Installing from winget.
winget install --id JRSoftware.InnoSetup --exact --source winget --accept-package-agreements --accept-source-agreements
if errorlevel 1 goto failed
call :findcompiler
if not defined ISCC goto failed
:compile
echo Compiling installer with "%ISCC%"
if exist "%SETUP%" del /q "%SETUP%"
if exist "%SETUP%" goto failed
"%ISCC%" "%~dp0HDRecovery.iss" >"%SETUPLOG%" 2>&1
if errorlevel 1 goto failed
if not exist "%SETUP%" goto failed
"%CD%\.build-venv\Scripts\python.exe" hash_release.py
if errorlevel 1 goto failed
echo.
copy /y "%CD%\dist\self-test.json" "%CD%\release\self-test.json" >nul
if errorlevel 1 goto failed
echo SETUP BUILD SUCCESS
 echo %SETUP%
explorer.exe /select,"%SETUP%"
pause
exit /b 0
:findcompiler
set "ISCC="
for /f "delims=" %%I in ('where ISCC.exe 2^>nul') do if not defined ISCC set "ISCC=%%I"
if not defined ISCC if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles%\Inno Setup 7\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 7\ISCC.exe"
if not defined ISCC if exist "%LocalAppData%\Programs\Inno Setup 7\ISCC.exe" set "ISCC=%LocalAppData%\Programs\Inno Setup 7\ISCC.exe"
exit /b 0
:failed
echo SETUP BUILD FAILED. Send build-exe.log and build-setup.log if present.
if exist "%SETUPLOG%" powershell.exe -NoProfile -Command "Get-Content -LiteralPath $env:SETUPLOG -Tail 35"
pause
exit /b 1
