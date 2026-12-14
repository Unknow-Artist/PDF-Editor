; ============================================================================
;  PDF Editor – Inno Setup Skript
;  Wird von build.py automatisch kompiliert (Version kommt aus pdf_editor.py).
;
;  WICHTIG: MyAppGuid NIE ÄNDERN. Daran erkennt Windows, dass eine neue
;  Version ein Update der bestehenden Installation ist (gleicher Ordner,
;  ein Eintrag in "Apps & Features", alte Version wird ersetzt).
; ============================================================================

#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif
#define MyAppName      "PDF Editor"
#define MyAppPublisher "Timo"
#define MyAppExeName   "PDF-Editor.exe"
#define MyAppGuid      "BE1E55CD-40AB-433A-A70E-B37E59649488"
; "{{" = geschweifte Klammer für Inno; Registry-Schlüssel der Deinstallation:
#define MyAppIdSetup   "{{" + MyAppGuid + "}"
#define MyUninstKey    "Software\Microsoft\Windows\CurrentVersion\Uninstall\{" + MyAppGuid + "}_is1"
#define MyAppMutex     "PDFEditor_BE1E55CD-40AB-433A-A70E-B37E59649488"
#define MyProgId       "PDFEditor.Document"

[Setup]
AppId={#MyAppIdSetup}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
VersionInfoVersion={#MyAppVersion}
VersionInfoProductName={#MyAppName}
VersionInfoDescription={#MyAppName} Setup

; Installationsort: "C:\Program Files\PDF Editor" (bei Update automatisch derselbe)
DefaultDirName={autopf}\{#MyAppName}
UsePreviousAppDir=yes
DisableProgramGroupPage=yes
DisableDirPage=auto
DisableWelcomePage=no

; Standard: für alle Benutzer (Admin). Im Dialog wählbar: nur für mich (ohne Admin).
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog

; Laufendes Programm erkennen und vor dem Update schliessen lassen
AppMutex={#MyAppMutex}
CloseApplications=yes
RestartApplications=no

ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0

OutputDir=..\output
OutputBaseFilename=PDF-Editor-Setup-{#MyAppVersion}
SetupIconFile=..\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
ChangesAssociations=yes
; Sicherheit: keine Dienste, keine Autostart-Einträge, keine geplanten Aufgaben.
; Adminrechte nur für die Installation nach "Programme" (Alternative im Dialog: "Nur für mich").
; Ab 2.0 läuft der PDF-Dienst (gleiche EXE mit --pdf-service) in einem AppContainer ohne Fähigkeiten. Damit er
; die Programmdateien lesen und ausführen kann, bekommt «ALLE ANWENDUNGSPAKETE» (S-1-15-2-1) Lese-/Ausführrechte
; auf den Installationsordner – unter "Programme" ist das bereits Windows-Standard, bei "Nur für mich"
; (%LOCALAPPDATA%\Programs) nicht. Keine Schreibrechte. Fehlt das Recht, startet der Dienst nicht (kein Rückfall).
#ifdef SIGN
SignTool=signtool
SignedUninstaller=yes
#endif

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "pdfassoc"; Description: "PDF Editor bei «Öffnen mit» für PDF-Dateien anbieten"; GroupDescription: "Dateizuordnung:"

[InstallDelete]
; Alte Programmbibliotheken vor dem Update vollständig entfernen,
; damit keine Reste einer älteren Version liegen bleiben.
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\PDF-Editor-Dienst\_internal"

[UninstallDelete]
; Die installierten Programmdateien entfernt das Deinstallationsprogramm selbst (und den
; Ordner, sobald er leer ist). Bewusst KEIN Löschen des ganzen {app}-Ordners: hätte jemand
; einen gemeinsamen Ordner gewählt, würden sonst fremde Dateien gelöscht.
; Reste älterer Versionen (1.2.0) im Temp-Ordner
Type: files; Name: "{%TEMP}\pdfeditor_check_*.svg"

[Files]
Source: "..\dist\PDF-Editor\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; Prüfliste der ausgelieferten Dateien (SHA-256), von build.py erzeugt
Source: "..\output\PDF-Editor-{#MyAppVersion}-dateien.txt"; DestDir: "{app}"; DestName: "DATEIEN-SHA256.txt"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
; Programm unter "PDF Editor" auffindbar (Win+R: PDF-Editor)
Root: HKA; Subkey: "Software\Microsoft\Windows\CurrentVersion\App Paths\{#MyAppExeName}"; ValueType: string; ValueName: ""; ValueData: "{app}\{#MyAppExeName}"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\Applications\{#MyAppExeName}"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "{#MyAppName}"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\Applications\{#MyAppExeName}\SupportedTypes"; ValueType: string; ValueName: ".pdf"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\Applications\{#MyAppExeName}\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""
; Dateityp für "Öffnen mit"
Root: HKA; Subkey: "Software\Classes\{#MyProgId}"; ValueType: string; ValueName: ""; ValueData: "PDF-Dokument"; Flags: uninsdeletekey; Tasks: pdfassoc
Root: HKA; Subkey: "Software\Classes\{#MyProgId}\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#MyAppExeName},0"; Tasks: pdfassoc
Root: HKA; Subkey: "Software\Classes\{#MyProgId}\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Tasks: pdfassoc
Root: HKA; Subkey: "Software\Classes\.pdf\OpenWithProgids"; ValueType: string; ValueName: "{#MyProgId}"; ValueData: ""; Flags: uninsdeletevalue; Tasks: pdfassoc

[Run]
; PDF-Dienst (AppContainer): Lese-/Ausführrecht für «ALLE ANWENDUNGSPAKETE» auf den Programmordner (vor dem ersten Start)
Filename: "{sys}\icacls.exe"; Parameters: """{app}"" /grant *S-1-15-2-1:(OI)(CI)(RX) /T /Q"; Flags: runhidden waituntilterminated; StatusMsg: "Berechtigungen für den isolierten PDF-Dienst werden gesetzt..."
#ifdef LPAC
; ab 2.0.2, nur wenn der Dienst als LPAC läuft (sandbox.LPAC_ENABLED, von build.py mit /DLPAC übergeben):
; «ALLE EINGESCHRÄNKTEN ANWENDUNGSPAKETE» (S-1-15-2-2) ebenfalls nur Lesen/Ausführen
Filename: "{sys}\icacls.exe"; Parameters: """{app}"" /grant *S-1-15-2-2:(OI)(CI)(RX) /T /Q"; Flags: runhidden waituntilterminated; StatusMsg: "Berechtigungen für den isolierten PDF-Dienst werden gesetzt..."
#endif
; runasoriginaluser: das Programm startet NICHT mit den Adminrechten des Setups
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallRun]
; Sandbox-Profil (AppContainer «Timo.PDFEditor.PdfService») des aktuellen Benutzers entfernen
Filename: "{app}\{#MyAppExeName}"; Parameters: "--remove-sandbox-profile"; Flags: runhidden waituntilterminated skipifdoesntexist; RunOnceId: "RemoveSandboxProfile"

[Code]
{ Teilt "1.2.3" schrittweise auf }
function NextPart(var S: String): String;
var
  P: Integer;
begin
  P := Pos('.', S);
  if P = 0 then
  begin
    Result := S;
    S := '';
  end
  else
  begin
    Result := Copy(S, 1, P - 1);
    S := Copy(S, P + 1, Length(S));
  end;
end;

{ <0: A älter als B, 0: gleich, >0: A neuer als B }
function CompareVersionStr(A, B: String): Integer;
var
  NA, NB: Integer;
begin
  Result := 0;
  while (Result = 0) and ((A <> '') or (B <> '')) do
  begin
    NA := StrToIntDef(NextPart(A), 0);
    NB := StrToIntDef(NextPart(B), 0);
    Result := NA - NB;
  end;
end;

function GetInstalledVersion(): String;
var
  Key: String;
begin
  Result := '';
  Key := '{#MyUninstKey}';
  if not RegQueryStringValue(HKLM64, Key, 'DisplayVersion', Result) then
    if not RegQueryStringValue(HKLM32, Key, 'DisplayVersion', Result) then
      RegQueryStringValue(HKCU, Key, 'DisplayVersion', Result);
end;

function InitializeSetup(): Boolean;
var
  Installed: String;
begin
  Result := True;
  Installed := GetInstalledVersion();
  if (Installed <> '') and (CompareVersionStr('{#MyAppVersion}', Installed) < 0) then
  begin
    Result := SuppressibleMsgBox(
      'Es ist bereits eine NEUERE Version installiert (' + Installed + ').' + #13#10 +
      'Dieses Setup enthält Version {#MyAppVersion}.' + #13#10#13#10 +
      'Trotzdem die ältere Version installieren?',
      mbConfirmation, MB_YESNO, IDNO) = IDYES;
  end;
end;

{ ---------------------------------------------------------------------------
  Deinstallation: auf Wunsch alle persönlichen Daten entfernen, damit nichts
  vom Programm zurückbleibt.
  --------------------------------------------------------------------------- }
procedure RemoveUserData();
begin
  { Einstellungen (Design, Farben, zuletzt geöffnete Dateien) }
  RegDeleteKeyIncludingSubkeys(HKCU, 'Software\Timo\PDF Editor');
  RegDeleteKeyIfEmpty(HKCU, 'Software\Timo');
  { Gespeicherte Unterschrift + interne Dateien (inkl. Arbeitsordner des PDF-Dienstes) }
  DelTree(ExpandConstant('{userappdata}\Timo\PDF Editor'), True, True, True);
  RemoveDir(ExpandConstant('{userappdata}\Timo'));
  DelTree(ExpandConstant('{localappdata}\Timo\PDF Editor'), True, True, True);
  RemoveDir(ExpandConstant('{localappdata}\Timo'));
  { Privater Speicher des AppContainers (falls das Profil nicht schon entfernt wurde) }
  DelTree(ExpandConstant('{localappdata}\Packages\timo.pdfeditor.pdfservice'), True, True, True);
  { Eintrag in der «Öffnen mit»-Liste des Explorers }
  RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.pdf\OpenWithProgids',
    '{#MyProgId}');
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
  begin
    { ab 2.0.2: Persönliche Daten NUR nach ausdrücklicher Zustimmung löschen. Bis 2.0.1 war «Ja» die Vorgabe –
      bei einer stillen Deinstallation (/SILENT, /VERYSILENT, Softwareverteilung) wurden Einstellungen und die
      gespeicherte Unterschrift dadurch OHNE Rückfrage gelöscht. Jetzt: Vorgabe «Nein» (auch als
      voreingestellte Schaltfläche), still = nichts löschen. }
    if SuppressibleMsgBox(
         'Sollen auch deine persönlichen Daten des {#MyAppName} gelöscht werden?' + #13#10#13#10 +
         '  • Einstellungen (Design, Farben, zuletzt geöffnete Dateien)' + #13#10 +
         '  • gespeicherte Unterschrift' + #13#10#13#10 +
         'Wähle «Ja», damit nichts vom Programm auf dem Computer zurückbleibt.' + #13#10 +
         'Wähle «Nein», wenn du den {#MyAppName} später wieder installieren und ' +
         'deine Einstellungen behalten möchtest.' + #13#10#13#10 +
         'Deine PDF-Dateien werden in keinem Fall gelöscht.',
         mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
      RemoveUserData();
  end;
end;

{ Begrüssungsseite: bei Update "Aktualisierung von x auf y" anzeigen }
procedure InitializeWizard();
var
  Installed: String;
begin
  Installed := GetInstalledVersion();
  if Installed <> '' then
    WizardForm.WelcomeLabel2.Caption :=
      'Auf diesem Computer ist {#MyAppName} ' + Installed + ' installiert.' + #13#10#13#10 +
      'Das Setup aktualisiert auf Version {#MyAppVersion}. Die alte Version wird ' +
      'dabei ersetzt, Einstellungen und Verknüpfungen bleiben erhalten.' + #13#10#13#10 +
      'Klicke auf «Weiter», um fortzufahren.';
end;
