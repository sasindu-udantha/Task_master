; Task Master installer (Inno Setup 6)
; Per-user install: no admin rights, no UAC prompt, silent updates work.
#define MyAppName "Task Master"
#define MyAppExe "TaskMaster.exe"
#ifndef MyAppVersion
  #define MyAppVersion "2.0.0"
#endif

[Setup]
AppId={{8C6E3E2A-5B7D-4F0E-9C61-3A2D7B9E4F10}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher=Sasindu Udantha
AppPublisherURL=https://github.com/sasindu-udantha/Task_master
AppSupportURL=https://github.com/sasindu-udantha/Task_master/issues
AppUpdatesURL=https://github.com/sasindu-udantha/Task_master/releases
DefaultDirName={localappdata}\Programs\Task Master
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist-installer
OutputBaseFilename=TaskMaster-Setup-{#MyAppVersion}
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExe}
UninstallDisplayName={#MyAppName}
WizardStyle=modern
WizardImageFile=..\assets\wizard_large.bmp
WizardSmallImageFile=..\assets\wizard_small.bmp
InfoBeforeFile=..\PRIVACY.txt
Compression=lzma2/max
SolidCompression=yes
AppMutex=TaskMaster_SingleInstance
CloseApplications=yes
RestartApplications=no
VersionInfoVersion={#MyAppVersion}
VersionInfoCompany=Sasindu Udantha
VersionInfoDescription={#MyAppName} Setup
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "graphics"; Description: "Graphics mode: liquid-glass look (frosted glass over your desktop, uses a little GPU). Leave off for full performance."; GroupDescription: "Look:"; Flags: unchecked

[Files]
Source: "..\dist\TaskMaster\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; old program files from a previous version (your data lives elsewhere and is kept)
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Run]
; also runs after a silent in-app update, so Task Master comes back by itself
Filename: "{app}\{#MyAppExe}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM {#MyAppExe}"; Flags: runhidden; RunOnceId: "StopApp"

[Registry]
; Graphics mode chosen in the installer (Task Master reads it on first start; change it later in Settings)
Root: HKCU; Subkey: "Software\Task Master"; ValueType: dword; ValueName: "GraphicsMode"; ValueData: "1"; Tasks: graphics; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Task Master"; ValueType: dword; ValueName: "GraphicsMode"; ValueData: "0"; Tasks: not graphics; Flags: uninsdeletekey
; remove "Start with Windows" if the user turned it on in the app
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "{#MyAppName}"; Flags: uninsdeletevalue dontcreatekey
; remove the Focus-lock guardian's auto-start if it was turned on
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "{#MyAppName} Guardian"; Flags: uninsdeletevalue dontcreatekey

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
function InitializeUninstall(): Boolean;
var
  DataDir: string;
begin
  // Stop the Focus-lock guardian before anything else, so it can't re-open Task Master.
  DataDir := ExpandConstant('{userappdata}\Task Master');
  if DirExists(DataDir) then
    SaveStringToFile(DataDir + '\DISABLE_GUARDIAN.txt', 'uninstalling', False);
  RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', '{#MyAppName} Guardian');
  Sleep(3500);
  Result := True;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: string;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    DataDir := ExpandConstant('{userappdata}\Task Master');
    if DirExists(DataDir) and (not UninstallSilent) then
      if MsgBox('Also delete your tasks, screen-time history, settings and Google sign-in?' + #13#10 + #13#10 +
                'Choose No to keep them for the next time you install Task Master.',
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(DataDir, True, True, True)
    else
      DeleteFile(DataDir + '\DISABLE_GUARDIAN.txt');
  end;
end;
