; Inno Setup script for the Amazing Box 2 PES writer. Build with build_installer.ps1.
#define AppName "Amazing Box 2 PES Writer"
#define AppVersion "1.0.0"

[Setup]
AppId={{6C1F7E5A-4B0D-4C54-9C1E-0A5E2B6D7A11}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\AmazingBox
DefaultGroupName=Amazing Box 2
OutputDir=..\dist
OutputBaseFilename=AmazingBox-Setup
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
DisableProgramGroupPage=yes
UninstallDisplayName={#AppName}

[Files]
Source: "..\dist\AmazingBox.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "zadig.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "zadig.ini"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README_WINDOWS.txt"; DestDir: "{app}"; Flags: ignoreversion isreadme

[Icons]
Name: "{group}\Amazing Box 2"; Filename: "{app}\AmazingBox.exe"
Name: "{autodesktop}\Amazing Box 2"; Filename: "{app}\AmazingBox.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
Name: "driver"; Description: "Set up the USB driver for the box now (opens Zadig; one button to press)"

[Run]
Filename: "{app}\zadig.exe"; Description: "USB driver setup"; Flags: postinstall nowait skipifsilent; Tasks: driver
Filename: "{app}\AmazingBox.exe"; Description: "Start Amazing Box 2"; Flags: postinstall nowait skipifsilent unchecked

[Code]
procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpFinished then
    WizardForm.FinishedLabel.Caption :=
      'Installed.' + #13#10 + #13#10 +
      'If you ticked the driver option, Zadig opens next:' + #13#10 +
      '  1. plug in the box and choose the device 0DC0 0012' + #13#10 +
      '  2. make sure the driver says WinUSB' + #13#10 +
      '  3. click Install Driver, then unplug and replug the box.' + #13#10 + #13#10 +
      'You only need to do this once.';
end;
