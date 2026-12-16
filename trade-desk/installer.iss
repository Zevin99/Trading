#ifndef AppVer
  #define AppVer "0"
#endif
[Setup]
AppId=Trade Desk
AppName=Prop Pimpin'
AppVersion={#AppVer}
AppPublisher=Prop Pimpin'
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
Name: "{userdesktop}\Prop Pimpin'"; Filename: "{app}\TradeDesk.exe"
Name: "{userprograms}\Prop Pimpin'"; Filename: "{app}\TradeDesk.exe"

[InstallDelete]
Type: files; Name: "{userdesktop}\Trade Desk.lnk"
Type: files; Name: "{userprograms}\Trade Desk.lnk"

[Run]
Filename: "{app}\TradeDesk.exe"; Description: "Start Prop Pimpin' now"; Flags: nowait postinstall
