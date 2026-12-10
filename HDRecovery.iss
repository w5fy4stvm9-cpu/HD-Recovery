#define MyAppName "HD Recovery"
#define MyAppVersion "1.2.2"
[Setup]
AppId={{CD41029C-21A7-49D8-BA32-D26CA72E88B2}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=HD Recovery
AppCopyright=Copyright (C) 2026 SalmanTSP (interface and automation)
DefaultDirName={localappdata}\Programs\HDRecovery
DefaultGroupName=HD Recovery
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=release
OutputBaseFilename=HDRecovery_Setup
SetupIconFile=app.ico
UninstallDisplayIcon={app}\HDRecovery.exe
VersionInfoVersion=1.2.2.0
VersionInfoCompany=HD Recovery
VersionInfoDescription=HD Recovery Setup
VersionInfoProductName=HD Recovery
VersionInfoProductVersion=1.2.2
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
LicenseFile=agreement.txt
AppMutex=SRecovery.SalmanTSP.2026
CloseApplications=no
RestartApplications=no
SetupLogging=yes
[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"; LicenseFile: "agreement.txt"
Name: "english"; MessagesFile: "compiler:Default.isl"; LicenseFile: "agreement.en.txt"
[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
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
[Icons]
Name: "{autoprograms}\HD Recovery"; Filename: "{app}\HDRecovery.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\HD Recovery"; Filename: "{app}\HDRecovery.exe"; WorkingDir: "{app}"; Tasks: desktopicon
[Run]
Filename: "{app}\HDRecovery.exe"; Description: "{cm:LaunchProgram,HD Recovery}"; Flags: nowait postinstall skipifsilent
[Code]
const
  RuntimeKey = 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
function HasRuntime: Boolean;
var V: String;
begin
  Result := (RegQueryStringValue(HKLM32, RuntimeKey, 'pv', V) and (V <> '') and (V <> '0.0.0.0')) or
            (RegQueryStringValue(HKCU, RuntimeKey, 'pv', V) and (V <> '') and (V <> '0.0.0.0'));
end;
function PrepareToInstall(var NeedsRestart: Boolean): String;
var ErrorCode: Integer;
begin
  Result := '';
  if not HasRuntime then begin
    if not WizardSilent then begin
      if MsgBox('Microsoft Edge WebView2 Runtime is required. Open the official Microsoft download page? Install Evergreen Runtime, then retry Setup.', mbConfirmation, MB_YESNO) = IDYES then
        ShellExec('open', 'https://developer.microsoft.com/microsoft-edge/webview2/#download-section', '', '', SW_SHOWNORMAL, ewNoWait, ErrorCode);
    end;
    Result := 'Install Microsoft Edge WebView2 Evergreen Runtime and retry.';
  end;
end;
