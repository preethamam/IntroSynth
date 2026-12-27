; Used by scripts/build_installer.py, which passes Version, Source and Output

[Setup]
AppId={{6E1F0B0C-6C0B-4E53-9C53-7A2C5C9E2D41}
AppName=IntroSynth
AppComments=Cited introductions from your research papers
AppVersion={#Version}
AppPublisherURL=https://github.com/preethamam/IntroSynth-Papers-Articles-Introduction-Assimilator-Synthesizer
DefaultDirName={autopf}\IntroSynth
DefaultGroupName=IntroSynth
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
AppMutex=AssimilatorApp
OutputDir={#Output}
OutputBaseFilename=IntroSynth-{#Version}-setup
SetupIconFile={#Source}\..\..\icon.ico
UninstallDisplayIcon={app}\IntroSynth.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: desktopicon; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[InstallDelete]
; Files of an older version
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Source}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\IntroSynth"; Filename: "{app}\IntroSynth.exe"
Name: "{autodesktop}\IntroSynth"; Filename: "{app}\IntroSynth.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\IntroSynth.exe"; Description: "{cm:LaunchProgram,IntroSynth}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; The downloaded reading tool. The user's projects are in another folder and stay.
Type: filesandordirs; Name: "{localappdata}\assimilator\reader"
