#define MyAppName "HD Recovery"
#define MyAppVersion "1.23.26"
; The offline setup carries the WebView2 Evergreen standalone installer, so a machine with no
; internet can still get a working app. The small setup stays the one every update downloads.
#ifdef OFFLINE
  #define SetupName "HDRecovery_Setup_Offline"
#else
  #define SetupName "HDRecovery_Setup"
#endif
[Setup]
AppId={{CD41029C-21A7-49D8-BA32-D26CA72E88B2}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Hamedo dev
AppCopyright=Copyright (C) 2026 Hamedo dev
DefaultDirName={localappdata}\Programs\HDRecovery
DefaultGroupName=HD Recovery
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=release
OutputBaseFilename={#SetupName}
SetupIconFile=app.ico
UninstallDisplayIcon={app}\HDRecovery.exe
VersionInfoVersion=1.23.26.0
VersionInfoCompany=Hamedo dev
VersionInfoDescription=HD Recovery Setup
VersionInfoProductName=HD Recovery
VersionInfoProductVersion=1.23.26
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
LicenseFile=agreement.en.txt
AppMutex=HDRecovery.2026
CloseApplications=no
RestartApplications=no
SetupLogging=yes
[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"
[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "appledrivers"; Description: "{cm:DriversTask}"
[Files]
Source: "dist\HDRecovery.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "agreement.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "agreement.*.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "THIRD_PARTY_NOTICES.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "RELEASE_CHECKS.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "WINDOWS_VALIDATION.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "dist\third-party-licenses\*"; DestDir: "{app}\third-party-licenses"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "drivers\Install-AppleDrivers.ps1"; DestDir: "{app}\drivers"; Flags: ignoreversion
#ifdef OFFLINE
Source: "vendor\MicrosoftEdgeWebView2RuntimeInstallerX64.exe"; DestDir: "{tmp}"; Flags: dontcopy
#endif
[Icons]
Name: "{autoprograms}\HD Recovery"; Filename: "{app}\HDRecovery.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\HD Recovery"; Filename: "{app}\HDRecovery.exe"; WorkingDir: "{app}"; Tasks: desktopicon
[Run]
Filename: "{app}\HDRecovery.exe"; Description: "{cm:LaunchProgram,HD Recovery}"; Flags: nowait postinstall skipifsilent
[CustomMessages]
english.DriversTask=Install Apple iPhone drivers (Apple Mobile Device and USB for recovery/DFU). Needs internet and administrator approval.
russian.DriversTask=Установить драйверы iPhone (Apple Mobile Device и USB для recovery/DFU). Нужен интернет и подтверждение администратора.
english.DriversWorking=Installing Apple iPhone drivers. This downloads about 200 MB the first time...
russian.DriversWorking=Установка драйверов iPhone. В первый раз скачивается около 200 МБ...
english.DriversDone=Apple iPhone drivers: ready. Log: %1
russian.DriversDone=Драйверы iPhone: готовы. Журнал: %1
english.RuntimeInstalling=Installing Microsoft Edge WebView2 Runtime, which draws the HD Recovery window...
russian.RuntimeInstalling=Установка Microsoft Edge WebView2 Runtime, который рисует окно HD Recovery...
english.RuntimeMissing=HD Recovery draws its window with Microsoft Edge WebView2 Runtime, and this computer does not have it. The setup could not install it because %1 was not found next to the setup. Copy %1 beside this setup (it installs without internet) and run the setup again.
russian.RuntimeMissing=Окно HD Recovery рисует Microsoft Edge WebView2 Runtime, а на этом компьютере его нет. Установщик не смог его поставить: файла %1 нет рядом с установщиком. Положите %1 рядом с установщиком (он ставится без интернета) и запустите установку снова.
english.DriversSkipped=Apple iPhone drivers: not installed (%1). Run %2 as administrator to try again.
russian.DriversSkipped=Драйверы iPhone: не установлены (%1). Запустите %2 от имени администратора, чтобы повторить.
english.DriversFailed=Apple iPhone drivers: failed (%1). Log: %2
russian.DriversFailed=Драйверы iPhone: ошибка (%1). Журнал: %2
[Code]
const
  RuntimeKey = 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  RuntimeInstaller = 'MicrosoftEdgeWebView2RuntimeInstallerX64.exe';
var
  DriversStatus: String;
function HasRuntime: Boolean;
var V: String;
begin
  Result := (RegQueryStringValue(HKLM32, RuntimeKey, 'pv', V) and (V <> '') and (V <> '0.0.0.0')) or
            (RegQueryStringValue(HKCU, RuntimeKey, 'pv', V) and (V <> '') and (V <> '0.0.0.0'));
end;
function ReadResultValue(const FileName, Key: String): String;
var
  Lines: TArrayOfString;
  I, P: Integer;
  Line: String;
begin
  Result := '';
  if not LoadStringsFromFile(FileName, Lines) then
    Exit;
  for I := 0 to GetArrayLength(Lines) - 1 do
  begin
    Line := Trim(Lines[I]);
    P := Pos('=', Line);
    if (P > 1) and (CompareText(Copy(Line, 1, P - 1), Key) = 0) then
      Result := Trim(Copy(Line, P + 1, Length(Line) - P));
  end;
end;

{ The runtime installer that ships with the offline setup, or the copy the technician put
  beside this setup. A machine with no internet cannot fetch it, and the download page this
  used to open is exactly the thing that cannot load there. }
function RuntimeInstallerPath: String;
var Candidate: String;
begin
  Result := '';
  Candidate := ExpandConstant('{tmp}\' + RuntimeInstaller);
  if FileExists(Candidate) then begin Result := Candidate; Exit; end;
  Candidate := ExpandConstant('{src}\' + RuntimeInstaller);
  if FileExists(Candidate) then Result := Candidate;
end;

function InstallRuntime: Boolean;
var Installer, Present: String; Code: Integer;
begin
  Result := False;
#ifdef OFFLINE
  { The copy that ships inside this setup. ExtractTemporaryFile is what makes a dontcopy
    entry land in {tmp}, and it is the reason the offline setup works with no network. }
  ExtractTemporaryFile(RuntimeInstaller);
#endif
  Installer := RuntimeInstallerPath;
  if Installer = '' then Exit;
  WizardForm.StatusLabel.Caption := CustomMessage('RuntimeInstalling');
  WizardForm.Update;
  if ShellExec('', Installer, '/silent /install', '', SW_SHOW, ewWaitUntilTerminated, Code) then
    Result := HasRuntime;
  if Result then Present := 'yes' else Present := 'no';
  Log('WebView2 runtime: ran ' + Installer + ', exit code ' + IntToStr(Code) + ', present now: ' + Present);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if not HasRuntime then begin
    InstallRuntime;
    if not HasRuntime then begin
      if not WizardSilent then
        MsgBox(FmtMessage(CustomMessage('RuntimeMissing'), [RuntimeInstaller]), mbError, MB_OK);
      Result := 'Install Microsoft Edge WebView2 Evergreen Runtime and retry.';
    end;
  end;
end;

{ The Apple drivers are a separate elevated step on purpose: this installer is per-user,
  and writing a driver into the machine's driver store needs administrator rights. The
  work itself is done by drivers\Install-AppleDrivers.ps1, which logs every step and
  undoes what it changed when it fails. }
procedure InstallAppleDrivers;
var
  Script, PowerShell, ResultFile, Code, Reason: String;
  ResultCode: Integer;
begin
  Script := ExpandConstant('{app}\drivers\Install-AppleDrivers.ps1');
  ResultFile := ExpandConstant('{commonappdata}\HDRecovery\apple-drivers-result.txt');
  if not FileExists(Script) then
  begin
    DriversStatus := FmtMessage(CustomMessage('DriversFailed'), ['Install-AppleDrivers.ps1 is missing', Script]);
    Log('Apple drivers: the script is missing from ' + Script);
    Exit;
  end;
  if FileExists(ResultFile) then
    DeleteFile(ResultFile);
  PowerShell := ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe');
  if not FileExists(PowerShell) then
  begin
    DriversStatus := FmtMessage(CustomMessage('DriversFailed'), ['Windows PowerShell was not found', Script]);
    Log('Apple drivers: no powershell.exe at ' + PowerShell);
    Exit;
  end;
  WizardForm.StatusLabel.Caption := CustomMessage('DriversWorking');
  WizardForm.Update;
  Log('Apple drivers: running ' + Script);
  if not ShellExec('runas', PowerShell, '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + Script + '"', '', SW_HIDE, ewWaitUntilTerminated, ResultCode) then
  begin
    Log('Apple drivers: administrator approval was not given (code ' + IntToStr(ResultCode) + ')');
    DriversStatus := FmtMessage(CustomMessage('DriversSkipped'), ['administrator approval was not given', Script]);
    Exit;
  end;
  Log('Apple drivers: the script exited with code ' + IntToStr(ResultCode));
  Code := ReadResultValue(ResultFile, 'code');
  Reason := ReadResultValue(ResultFile, 'message');
  if Reason = '' then
    Reason := 'exit code ' + IntToStr(ResultCode);
  if Code = '0' then
    DriversStatus := FmtMessage(CustomMessage('DriversDone'), [ReadResultValue(ResultFile, 'log')])
  else if Code = '2' then
    DriversStatus := FmtMessage(CustomMessage('DriversSkipped'), [Reason, Script])
  else
    DriversStatus := FmtMessage(CustomMessage('DriversFailed'), [Reason, ReadResultValue(ResultFile, 'log')]);
  Log('Apple drivers: ' + DriversStatus);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    if WizardIsTaskSelected('appledrivers') then
      InstallAppleDrivers
    else
    begin
      DriversStatus := '';
      Log('Apple drivers: not requested by the person installing');
    end;
  end;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpFinished) and (DriversStatus <> '') then
    WizardForm.FinishedLabel.Caption := WizardForm.FinishedLabel.Caption + #13#10#13#10 + DriversStatus;
end;
