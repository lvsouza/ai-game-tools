#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceExe
  #define SourceExe "..\src\cli\target\x86_64-pc-windows-msvc\release\aigametools.exe"
#endif
#ifndef OutputDir
  #define OutputDir "..\dist"
#endif
#ifndef LicenseFile
  #define LicenseFile "..\LICENSE"
#endif

#define AppName "AIGameTools"
#define AppPublisher "Lucas Souza"
#define AppURL "https://github.com/lvsouza/ai-game-tools"
#define AppExeName "aigametools.exe"

[Setup]
AppId={{36B3C7E1-8F4A-4D62-9B7C-2A5E1D9F6C30}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}
AppUpdatesURL={#AppURL}
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#OutputDir}
OutputBaseFilename=aigametools-{#AppVersion}-windows-x86_64
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
ChangesEnvironment=yes
LicenseFile={#LicenseFile}
UninstallDisplayIcon={app}\{#AppExeName}
UninstallDisplayName={#AppName} {#AppVersion}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "{#SourceExe}"; DestDir: "{app}"; DestName: "{#AppExeName}"; Flags: ignoreversion
Source: "{#LicenseFile}"; DestDir: "{app}"; Flags: ignoreversion

[Code]
function SendMessageTimeoutA(hWnd: Longint; Msg: Cardinal; wParam: Longint; lParam: String; fuFlags: Cardinal; uTimeout: Cardinal; out lpdwResult: Cardinal): Longint;
  external 'SendMessageTimeoutA@user32.dll stdcall';

function TrimPathSlash(Path: string): string;
begin
  Result := Path;
  while (Length(Result) > 3) and (Copy(Result, Length(Result), 1) = '\') do
    Delete(Result, Length(Result), 1);
end;

procedure AddToPath(Dir: string);
var
  OrigPath, NewPath, Entry, Remainder: string;
  P: Integer;
  Found: Boolean;
begin
  if not RegQueryStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', OrigPath) then
    OrigPath := '';
  NewPath := '';
  Remainder := OrigPath;
  Found := False;
  while Remainder <> '' do
  begin
    P := Pos(';', Remainder);
    if P > 0 then
    begin
      Entry := Copy(Remainder, 1, P - 1);
      Delete(Remainder, 1, P);
    end
    else
    begin
      Entry := Remainder;
      Remainder := '';
    end;
    if Entry <> '' then
    begin
      if Uppercase(TrimPathSlash(Entry)) = Uppercase(TrimPathSlash(Dir)) then
        Found := True;
      if NewPath = '' then
        NewPath := Entry
      else
        NewPath := NewPath + ';' + Entry;
    end;
  end;
  if not Found then
  begin
    if NewPath = '' then
      NewPath := Dir
    else
      NewPath := NewPath + ';' + Dir;
    RegWriteExpandStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', NewPath);
  end;
end;

procedure RemoveFromPath(Dir: string);
var
  OrigPath, NewPath, Entry, Remainder: string;
  P: Integer;
  Found: Boolean;
begin
  if not RegQueryStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', OrigPath) then
    Exit;
  NewPath := '';
  Remainder := OrigPath;
  Found := False;
  while Remainder <> '' do
  begin
    P := Pos(';', Remainder);
    if P > 0 then
    begin
      Entry := Copy(Remainder, 1, P - 1);
      Delete(Remainder, 1, P);
    end
    else
    begin
      Entry := Remainder;
      Remainder := '';
    end;
    if Entry <> '' then
    begin
      if Uppercase(TrimPathSlash(Entry)) = Uppercase(TrimPathSlash(Dir)) then
        Found := True
      else if NewPath = '' then
        NewPath := Entry
      else
        NewPath := NewPath + ';' + Entry;
    end;
  end;
  if Found then
  begin
    if NewPath = '' then
      RegDeleteValue(HKEY_CURRENT_USER, 'Environment', 'Path')
    else
      RegWriteExpandStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', NewPath);
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Res: Cardinal;
begin
  if CurStep = ssPostInstall then
  begin
    AddToPath(ExpandConstant('{app}'));
    SendMessageTimeoutA($FFFF, $001A, 0, 'Environment', 2, 5000, Res);
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Res: Cardinal;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    RemoveFromPath(ExpandConstant('{app}'));
    SendMessageTimeoutA($FFFF, $001A, 0, 'Environment', 2, 5000, Res);
  end;
end;
