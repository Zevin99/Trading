#ifndef AppVer
  #define AppVer "0"
#endif
[Setup]
AppName=Trade Desk
AppVersion={#AppVer}
AppPublisher=Trade Desk
DefaultDirName={localappdata}\Programs\TradeDesk
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
OutputDir=installer_out
OutputBaseFilename=TradeDesk-Setup
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\TradeDesk.exe
Compression=lzma2/fast
SolidCompression=no
WizardStyle=modern

[Files]
Source: "dist\TradeDesk\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "data\*"; DestDir: "{app}\data"; Flags: ignoreversion
Source: "version.json"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userdesktop}\Trade Desk"; Filename: "{app}\TradeDesk.exe"
Name: "{userprograms}\Trade Desk"; Filename: "{app}\TradeDesk.exe"

[Run]
Filename: "{app}\TradeDesk.exe"; Description: "Start Trade Desk now"; Flags: nowait postinstall
