; Inno Setup script for TekVideo. Per-user install: no admin rights, everything under HKCU, clean uninstall,
; newer versions install over older ones in place (same AppId), so Start-menu and desktop shortcuts keep working.
;   iscc /DAppVersion=0.1.0 packaging\tekvideo.iss
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif
#define AppName "TekVideo"
#define AppExe "TekVideo.exe"
#define ProgId "TekVideo.Media"

[Setup]
AppId={{6B1E4C2A-7D3F-4E8B-9A51-2C0F7E5D9B31}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=TekTribe
AppPublisherURL=https://overseer.ae
AppSupportURL=https://github.com/Napistu69/TekVideo
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\release
OutputBaseFilename={#AppName}-{#AppVersion}-win64-setup
SetupIconFile=..\assets\tekvideo.ico
UninstallDisplayIcon={app}\{#AppExe}
LicenseFile=..\LICENSE
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
ChangesAssociations=yes

[Tasks]
Name: "desktopicon"; Description: "Desktop shortcut"; Flags: unchecked
Name: "openwith"; Description: "Add TekVideo to the ""Open with"" menu for video and audio files"; Flags: unchecked

[InstallDelete]
; Remove the previous version's bundled libraries first so an upgrade never mixes old and new DLLs.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\TekVideo\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "TekTribe.TekVideo"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon; AppUserModelID: "TekTribe.TekVideo"

[Registry]
; "Open with" entries, per user only. Removed again on uninstall. TekVideo never takes over default apps.
Root: HKCU; Subkey: "Software\Classes\{#ProgId}"; ValueType: string; ValueData: "TekVideo media file"; Flags: uninsdeletekey; Tasks: openwith
Root: HKCU; Subkey: "Software\Classes\{#ProgId}\DefaultIcon"; ValueType: string; ValueData: """{app}\{#AppExe}"",0"; Tasks: openwith
Root: HKCU; Subkey: "Software\Classes\{#ProgId}\shell\open\command"; ValueType: string; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: openwith
Root: HKCU; Subkey: "Software\Classes\Applications\{#AppExe}"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "TekVideo"; Flags: uninsdeletekey; Tasks: openwith
Root: HKCU; Subkey: "Software\Classes\Applications\{#AppExe}\shell\open\command"; ValueType: string; ValueData: """{app}\{#AppExe}"" ""%1"""; Tasks: openwith
Root: HKCU; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".mkv"; ValueData: ""; Tasks: openwith
#define OW(Ext) 'Root: HKCU; Subkey: "Software\Classes\' + Ext + '\OpenWithProgids"; ValueType: string; ValueName: "{#ProgId}"; ValueData: ""; Flags: uninsdeletevalue; Tasks: openwith'
#emit OW(".mkv")
#emit OW(".mp4")
#emit OW(".m4v")
#emit OW(".mov")
#emit OW(".avi")
#emit OW(".webm")
#emit OW(".wmv")
#emit OW(".flv")
#emit OW(".ts")
#emit OW(".m2ts")
#emit OW(".mpg")
#emit OW(".mpeg")
#emit OW(".ogv")
#emit OW(".3gp")
#emit OW(".mp3")
#emit OW(".flac")
#emit OW(".m4a")
#emit OW(".ogg")
#emit OW(".opus")
#emit OW(".wav")

[Run]
Filename: "{app}\{#AppExe}"; Description: "Start TekVideo"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
; Settings and watch history in %APPDATA%\TekVideo are kept, so a reinstall remembers them.
