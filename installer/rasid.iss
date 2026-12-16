; Rasid installer — built by installer/build.py (ISCC /DAppVersion /DStageDir /DOutputDir /DIconFile).
; Needs administrator rights: it installs Windows services, sets folder permissions and a firewall rule.
; The real work is done by "rasid.exe install / pre-upgrade / stop-services / uninstall" (win_install.py).

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{F031C5F5-9FDF-45CC-851A-F2FEE1A58FE2}
AppName=Rasid
AppVerName=Rasid {#AppVersion}
AppVersion={#AppVersion}
AppPublisher=Rasid
AppPublisherURL=https://github.com/ahmedsalah-analyst/rasid
AppSupportURL=https://github.com/ahmedsalah-analyst/rasid/issues
AppUpdatesURL=https://github.com/ahmedsalah-analyst/rasid/releases
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\Rasid
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#OutputDir}
OutputBaseFilename=Rasid-Setup-{#AppVersion}
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\rasid.exe
UninstallDisplayName=Rasid
LicenseFile={#StageDir}\LICENSE.txt
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=no
ShowLanguageDialog=auto

[Languages]
Name: "ar"; MessagesFile: "compiler:Languages\Arabic.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
ar.EmbeddedDb=تثبيت قاعدة البيانات المدمجة مع راصد (لو الشركة معندهاش سيرفر MySQL أو MariaDB)
en.EmbeddedDb=Install the database that comes with Rasid (if the company has no MySQL or MariaDB server)
ar.DbGroup=قاعدة البيانات:
en.DbGroup=Database:
ar.OpenRasid=افتح راصد وكمّل الإعداد
en.OpenRasid=Open Rasid and finish the setup
ar.OpenShortcut=راصد
en.OpenShortcut=Rasid
ar.Configuring=بنجهّز خدمة راصد (ممكن تاخد دقيقة)…
en.Configuring=Setting up the Rasid service (this can take a minute)…
ar.ConfigFailed=الملفات اتنسخت، لكن تجهيز خدمة راصد مكملش.%n%nالتفاصيل في الملف:%n%1%n%nصلّح المشكلة وشغّل المثبّت تاني.
en.ConfigFailed=The files were copied but setting up the Rasid service did not finish.%n%nDetails are in:%n%1%n%nFix the problem and run the installer again.
ar.BackupFailed=مقدرناش ناخد نسخة احتياطية قبل التحديث (التفاصيل في سجل التثبيت).%n%nتكمّل التحديث من غير نسخة جديدة؟
en.BackupFailed=Rasid could not take a backup before the update (see the install log).%n%nContinue the update without a new backup?
ar.UpgradeCancelled=التحديث اتلغى ومحصلش أي تغيير.
en.UpgradeCancelled=The update was cancelled. Nothing was changed.
ar.StopFailed=مقدرناش نوقف خدمة راصد عشان نحدّثها. اقفل أي برنامج بيستخدم راصد وجرّب تاني.
en.StopFailed=Rasid's service could not be stopped for the update. Close anything using Rasid and try again.
ar.DataKept=راصد اتشال من الجهاز. بيانات الشركة والنسخ الاحتياطية فضلت محفوظة في:%n%1
en.DataKept=Rasid was removed. The company data and backups are kept in:%n%1

[Tasks]
Name: "embeddeddb"; Description: "{cm:EmbeddedDb}"; GroupDescription: "{cm:DbGroup}"; Check: not IsUpgrade

[InstallDelete]
; the old program's Python files: never mix two versions
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#StageDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{cm:OpenShortcut}"; Filename: "{app}\rasid-open.exe"

[Run]
Filename: "{code:GetStartUrl}"; Description: "{cm:OpenRasid}"; Flags: postinstall shellexec runasoriginaluser nowait skipifsilent; Check: HaveStartUrl

[UninstallRun]
Filename: "{app}\rasid.exe"; Parameters: "uninstall"; Flags: runhidden waituntilterminated; RunOnceId: "RasidUninstall"

[UninstallDelete]
Type: files; Name: "{app}\service\RasidService.xml"
Type: filesandordirs; Name: "{app}\_internal"

[Code]
var
  StartUrl: String;

function IsUpgrade(): Boolean;
begin
  Result := FileExists(AddBackslash(WizardDirValue) + 'rasid.exe');
end;

function InstallLog(): String;
begin
  Result := ExpandConstant('{commonappdata}\Rasid\logs\install.log');
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  OldExe: String;
  Rc: Integer;
begin
  Result := '';
  OldExe := AddBackslash(WizardDirValue) + 'rasid.exe';
  if not FileExists(OldExe) then
    exit;
  // an update: back up with the old version first, then stop the services so files can be replaced
  if Exec(OldExe, 'pre-upgrade', '', SW_HIDE, ewWaitUntilTerminated, Rc) and (Rc = 2) then
    if SuppressibleMsgBox(CustomMessage('BackupFailed'), mbConfirmation, MB_YESNO, IDNO) = IDNO then
    begin
      Result := CustomMessage('UpgradeCancelled');
      exit;
    end;
  if not Exec(OldExe, 'stop-services', '', SW_HIDE, ewWaitUntilTerminated, Rc) or (Rc <> 0) then
    Result := CustomMessage('StopFailed');
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Rc: Integer;
  Params, UrlFile: String;
  Url: AnsiString;
begin
  if CurStep <> ssPostInstall then
    exit;
  WizardForm.StatusLabel.Caption := CustomMessage('Configuring');
  UrlFile := ExpandConstant('{tmp}\rasid-url.txt');
  Params := 'install --url-file "' + UrlFile + '"';
  if WizardIsTaskSelected('embeddeddb') then
    Params := Params + ' --embedded';
  if (not Exec(ExpandConstant('{app}\rasid.exe'), Params, '', SW_HIDE, ewWaitUntilTerminated, Rc)) or (Rc <> 0) then
    SuppressibleMsgBox(FmtMessage(CustomMessage('ConfigFailed'), [InstallLog()]), mbError, MB_OK, IDOK)
  else if LoadStringFromFile(UrlFile, Url) then
    StartUrl := Trim(String(Url));
end;

function GetStartUrl(Param: String): String;
begin
  Result := StartUrl;
end;

function HaveStartUrl(): Boolean;
begin
  Result := StartUrl <> '';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and not UninstallSilent then
    MsgBox(FmtMessage(CustomMessage('DataKept'), [ExpandConstant('{commonappdata}\Rasid')]), mbInformation, MB_OK);
end;
