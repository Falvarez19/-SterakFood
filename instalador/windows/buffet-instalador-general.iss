#ifndef ChildDir
  #error ChildDir is required
#endif
#ifndef OutputFolder
  #error OutputFolder is required
#endif
#ifndef Version
  #error Version is required
#endif

[Setup]
AppId=BuffetClubSanMartin.InstaladorGeneral
AppName=Buffet Club San Martín · Instalador general
AppVersion={#Version}
SetupIconFile={#ChildDir}\buffet-club-san-martin.ico
CreateAppDir=no
Uninstallable=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
MinVersion=10.0
DisableWelcomePage=no
WizardStyle=modern
OutputDir={#OutputFolder}
OutputBaseFilename=Buffet-Club-San-Martin-Instalador-General-x64-v{#Version}
Compression=none

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Files]
Source: "{#ChildDir}\Buffet-Principal.exe"; Flags: dontcopy
Source: "{#ChildDir}\Buffet-Foodtruck.exe"; Flags: dontcopy

[Code]
var
  PerfilPage: TInputOptionWizardPage;

function InitializeSetup(): Boolean;
begin
  Result := not WizardSilent;
end;

procedure InitializeWizard();
begin
  PerfilPage := CreateInputOptionPage(wpWelcome, 'Elegí el tipo de caja',
    'Instalá el sistema para este equipo',
    'Elegí según el lugar donde vas a usar esta computadora.', True, False);
  PerfilPage.Add('PC principal del Buffet — Salón y mesas compartidas');
  PerfilPage.Add('Notebook del Foodtruck — Venta directa offline y tickets USB');
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if (CurPageID = PerfilPage.ID) and (PerfilPage.SelectedValueIndex < 0) then begin
    MsgBox('Elegí el tipo de caja para continuar.', mbInformation, MB_OK);
    Result := False;
  end;
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo,
  MemoTypeInfo, MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  if PerfilPage.SelectedValueIndex = 0 then
    Result := 'PC principal del Buffet'
  else
    Result := 'Notebook del Foodtruck';
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Instalador: String;
  Codigo: Integer;
begin
  if CurStep <> ssPostInstall then
    exit;
  case PerfilPage.SelectedValueIndex of
    0: Instalador := 'Buffet-Principal.exe';
    1: Instalador := 'Buffet-Foodtruck.exe';
  else
    RaiseException('No se eligió un tipo de caja.');
  end;
  WizardForm.StatusLabel.Caption := 'Preparando el instalador de la caja seleccionada…';
  ExtractTemporaryFile(Instalador);
  if not Exec(ExpandConstant('{tmp}\') + Instalador,
    '/SP- /SILENT /NORESTART /TASKS=desktopicon', ExpandConstant('{tmp}'),
    SW_SHOWNORMAL, ewWaitUntilTerminated, Codigo) then
    RaiseException('No se pudo iniciar el instalador: ' + SysErrorMessage(Codigo));
  if Codigo <> 0 then
    RaiseException('La instalación de la caja no terminó. Código: ' + IntToStr(Codigo));
end;
