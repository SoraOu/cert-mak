; Inno Setup script for Event Toolkit.
;
; Build the app first (build_windows.bat), then:
;   "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" /DAppVersion=3.0.0 installer\EventToolkit.iss
; Output: dist\EventToolkit-Setup-<version>.exe
;
; Installs per user (no admin rights needed) into
; %LOCALAPPDATA%\Programs\Event Toolkit. Uninstalling removes the program but
; keeps the user's data (%LOCALAPPDATA%\EventToolkit: settings, templates,
; fonts, watermark profiles).

#ifndef AppVersion
  #define AppVersion "3.0.0"
#endif
#define AppName "Event Toolkit"
#define AppExe "EventToolkit.exe"
#define Root ".."

[Setup]
; Never change AppId: Windows uses it to recognize upgrades and the uninstaller.
AppId={{6E1C5B2A-8F4D-4C1E-9A7B-3D2F8E6C4A91}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=SoraOu
AppPublisherURL=https://github.com/SoraOu/cert-mak
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#Root}\dist
OutputBaseFilename=EventToolkit-Setup-{#AppVersion}
SetupIconFile={#Root}\assets\app.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; clear the previous version's program files so no stale libraries are left behind
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Root}\dist\EventToolkit\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
