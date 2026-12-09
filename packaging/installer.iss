#define MyAppName "AutoInsurer CRM"
#define MyAppVersion "0.1.8"
#define MyAppPublisher "AutoInsurer"
#define MyAppPython "python\pythonw.exe"

[Setup]
AppId={{8E2F9D0A-3A7B-4A1E-9C5D-2B7F0C1A6E11}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\AutoInsurer
DisableDirPage=no
DefaultGroupName=AutoInsurer
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=AutoInsurer-{#MyAppVersion}-Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
UninstallDisplayIcon={app}\app.ico
VersionInfoVersion={#MyAppVersion}.0
SetupLogging=yes
SetupIconFile=app.ico
DisableWelcomePage=no

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; GroupDescription: "Ярлыки:"; Flags: checkedonce

[Files]
Source: "..\build\portable\AutoInsurer\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "THIRD_PARTY_NOTICES.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppPython}"; Parameters: """{app}\launcher.py"""; WorkingDir: "{app}"; IconFilename: "{app}\app.ico"
Name: "{group}\n8n — инструкция"; Filename: "https://github.com/evg1394/auto-insurer-zcode/wiki/n8n"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppPython}"; Parameters: """{app}\launcher.py"""; WorkingDir: "{app}"; IconFilename: "{app}\app.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\python\python.exe"; Parameters: """{app}\launcher.py"" --install --data ""{code:GetDataDir}"""; StatusMsg: "Настраиваю базу данных…"; Flags: runhidden waituntilterminated
Filename: "{app}\{#MyAppPython}"; Parameters: """{app}\launcher.py"""; Description: "Запустить {#MyAppName}"; Flags: nowait postinstall skipifsilent unchecked
Filename: "https://github.com/evg1394/auto-insurer-zcode/wiki/n8n"; Description: "Открыть инструкцию по n8n"; Flags: postinstall nowait skipifsilent unchecked shellexec

[UninstallRun]
Filename: "cmd.exe"; Parameters: "/c rmdir ""{app}\data"""; Flags: runhidden; RunOnceId: "RemoveDataLink"

[UninstallDelete]
Type: files; Name: "{app}\.env"
Type: files; Name: "{app}\data-dir.txt"

[Code]
var
  DataPage: TInputDirWizardPage;

procedure InitializeWizard;
begin
  DataPage := CreateInputDirPage(wpSelectDir,
    'Папка данных',
    'Где хранить базу данных, сканы и резервные копии?',
    'По умолчанию данные хранятся отдельно от программы — в профиле пользователя. ' +
    'Можно выбрать другую папку, например на диске D:.',
    False, '');
  DataPage.Add('Папка данных:');
  DataPage.Values[0] := ExpandConstant('{localappdata}\AutoInsurer\data');
  if ExpandConstant('{param:DATA|}') <> '' then
    DataPage.Values[0] := ExpandConstant('{param:DATA|}');
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfo, MemoDirInfo, MemoTypeInfo,
  MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  Result := MemoDirInfo + NewLine + NewLine +
    'Папка данных:' + NewLine + Space + DataPage.Values[0] + NewLine + NewLine +
    MemoGroupInfo + MemoTasksInfo;
end;

function GetDataDir(Param: String): String;
begin
  Result := DataPage.Values[0];
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  FreeBytes, TotalBytes: Int64;
  Folder, Drive: String;
begin
  Result := True;
  if CurPageID = DataPage.ID then
  begin
    Folder := Trim(DataPage.Values[0]);
    if Folder = '' then
    begin
      MsgBox('Укажите папку данных.', mbError, MB_OK);
      Result := False;
      Exit;
    end;
    Drive := ExtractFileDrive(Folder) + '\';
    if GetSpaceOnDisk64(Drive, FreeBytes, TotalBytes) then
    begin
      if FreeBytes < 2147483648 then
      begin
        MsgBox('Для установки нужно не меньше 2 ГБ свободного места. Освободите место или выберите другой диск.',
          mbError, MB_OK);
        Result := False;
      end;
    end;
  end;
end;
