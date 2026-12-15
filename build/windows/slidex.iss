; Inno Setup 6 script for SlideX (Windows).
;
; Build:  iscc build\windows\slidex.iss /DVersion=1.0.1
; Expects: dist\SlideX.exe  (produced by build\build_exe.ps1)

#ifndef Version
  #define Version "1.0.1"
#endif

#define AppName "SlideX"
#define AppExe "SlideX.exe"
#define AppPublisher "SlideX contributors"
#define AppUrl "https://github.com/byte-sajid/SlideX"

[Setup]
AppId={{8C0F9E3A-6B1D-4A54-9C0E-2F4B7D51A123}
AppName={#AppName}
AppVersion={#Version}
AppVerName={#AppName} {#Version}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppUrl}
AppSupportURL={#AppUrl}/issues
AppUpdatesURL={#AppUrl}/releases
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\..\dist
OutputBaseFilename=SlideX-{#Version}-setup
SetupIconFile=..\..\desktop\slidex\assets\slidex.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
; Checked by default: a presentation tool is launched from the desktop.
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\..\dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\desktop\slidex\assets\slidex.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\README.md"; DestDir: "{app}"; Flags: ignoreversion isreadme

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; IconFilename: "{app}\slidex.ico"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; IconFilename: "{app}\slidex.ico"; Tasks: desktopicon

[Run]
; Firewall rules need elevation; they are skipped silently on a per-user install.
Filename: "netsh"; Parameters: "advfirewall firewall add rule name=""SlideX TCP"" dir=in action=allow protocol=TCP localport=8765"; Flags: runhidden; StatusMsg: "Allowing SlideX through the firewall (TCP 8765)..."
Filename: "netsh"; Parameters: "advfirewall firewall add rule name=""SlideX UDP"" dir=in action=allow protocol=UDP localport=8766"; Flags: runhidden; StatusMsg: "Allowing SlideX through the firewall (UDP 8766)..."
Filename: "{app}\{#AppExe}"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "netsh"; Parameters: "advfirewall firewall delete rule name=""SlideX TCP"""; Flags: runhidden; RunOnceId: "DelFirewallTcp"
Filename: "netsh"; Parameters: "advfirewall firewall delete rule name=""SlideX UDP"""; Flags: runhidden; RunOnceId: "DelFirewallUdp"

; User data (%APPDATA%\SlideX token/config) is deliberately left in place.
