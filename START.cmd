@echo off
setlocal
cd /d "%~dp0"
set "PY="
where py >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if not defined PY if exist "%LocalAppData%\Programs\Python\Python313\python.exe" set PY="%LocalAppData%\Programs\Python\Python313\python.exe"
if not defined PY goto install
:run
%PY% -c "import sys; assert sys.platform=='win32'" >nul 2>nul
if errorlevel 1 goto failed
%PY% -c "import webview" >nul 2>nul
if errorlevel 1 (
  %PY% -m pip install -r requirements.txt
  if errorlevel 1 goto failed
)
%PY% app.py
if errorlevel 1 goto failed
exit /b 0
:install
choice /C YN /M "Install native Windows Python 3.13"
if errorlevel 2 exit /b 1
winget install --id Python.Python.3.13 --exact --accept-package-agreements --accept-source-agreements
if errorlevel 1 goto failed
if not exist "%LocalAppData%\Programs\Python\Python313\python.exe" goto failed
set PY="%LocalAppData%\Programs\Python\Python313\python.exe"
goto run
:failed
echo Launch failed. Check output above and %%LOCALAPPDATA%%\HDRecovery\startup-error.txt. Python 3.13 and Microsoft Edge WebView2 Runtime are required.
pause
exit /b 1
