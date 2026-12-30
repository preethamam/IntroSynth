; Used by scripts/build_installer.py, which passes Version, Source and Output and Icon

[Setup]
AppId={{6E1F0B0C-6C0B-4E53-9C53-7A2C5C9E2D41}
AppName=IntroSynth
AppComments=Cited introductions from your research papers
AppVersion={#Version}
AppPublisherURL=https://github.com/preethamam/IntroSynth
DefaultDirName={autopf}\IntroSynth
DefaultGroupName=IntroSynth
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
AppMutex=IntroSynthApp
OutputDir={#Output}
OutputBaseFilename=IntroSynth-{#Version}-setup
SetupIconFile={#Icon}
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
Filename: "{app}\IntroSynth.exe"; Flags: nowait; Check: Reopen

#ifndef KeepReader
; KeepReader is for testing the uninstaller on a computer where the app is in use
[UninstallDelete]
; The downloaded reading tools. The user's projects are in another folder and stay.
Type: filesandordirs; Name: "{localappdata}\IntroSynth\reader"
#endif

[Code]
{ The window of the app needs Microsoft's WebView2 Runtime. Windows 11 has it; some Windows 10 computers do not. }
const
  WebView2 = 'Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  WebView2Setup = 'https://go.microsoft.com/fwlink/p/?LinkId=2124703';

{ The app starts this file with /UPDATE=1 when it closes, to replace itself. Then its last files may still be in use for a moment. }
function InitializeSetup: Boolean;
var
  Tries: Integer;
begin
  Result := True;
  if ExpandConstant('{param:UPDATE|0}') = '1' then
    for Tries := 1 to 300 do
      if CheckForMutexes('IntroSynthApp') then
        Sleep(200)
      else begin
        Sleep(500);
        Break;
      end;
end;

function Reopen: Boolean;
begin
  Result := ExpandConstant('{param:REOPEN|0}') = '1';
end;

function HasVersion(Root: Integer; Path: String): Boolean;
var
  Version: String;
begin
  Result := RegQueryStringValue(Root, Path, 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0');
end;

function NeedsWebView2: Boolean;
begin
  Result := {#ifdef TestWebView2}True or {#endif}not (HasVersion(HKLM32, 'SOFTWARE\' + WebView2) or HasVersion(HKLM64, 'SOFTWARE\' + WebView2) or HasVersion(HKCU, 'Software\' + WebView2));
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Code: Integer;
begin
  if (CurStep = ssPostInstall) and NeedsWebView2 then
  try
    WizardForm.StatusLabel.Caption := 'Installing the Microsoft Edge WebView2 Runtime...';
    DownloadTemporaryFile(WebView2Setup, 'webview2.exe', '', nil);
    Exec(ExpandConstant('{tmp}\webview2.exe'), '/silent /install', '', SW_HIDE, ewWaitUntilTerminated, Code);
    Log('WebView2 setup ended with code ' + IntToStr(Code));
  except
    Log('WebView2 could not be installed: ' + GetExceptionMessage);  { the app then opens in the browser }
  end;
end;
