#if !Defined(ChildDir) || !Defined(OutputFolder) || !Defined(Version) || !Defined(BusinessId) || !Defined(BusinessName)
  #error Compile con Compilar-General.ps1
#endif
#define Icono ChildDir + "\Desktop.ico"

[Setup]
AppId=SterakFoodDesktop.General.{#BusinessId}
AppName={#BusinessName} · Instalador general
AppVersion={#Version}
#if FileExists(Icono)
SetupIconFile={#Icono}
#endif
CreateAppDir=no
Uninstallable=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
MinVersion=10.0
DisableWelcomePage=no
WizardStyle=modern
OutputDir={#OutputFolder}
OutputBaseFilename={#BusinessId}-Instalador-General-x64-v{#Version}
Compression=none

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Files]
#include AddBackslash(ChildDir) + "Archivos.iss"

[Run]
Filename: "{code:RutaDesktop}\runtime\pythonw.exe"; Parameters: """{code:RutaDesktop}\app\desktop_instalado.pyw"" --primer-inicio"; WorkingDir: "{code:RutaDesktop}\app"; Description: "Abrir Desktop"; Flags: nowait postinstall skipifsilent

[Code]
var
  PerfilPage: TInputOptionWizardPage;

function InitializeSetup(): Boolean;
begin
  Result := not WizardSilent;
end;

procedure AgregarPerfiles(Page: TInputOptionWizardPage);
begin
#include AddBackslash(ChildDir) + "Opciones.iss"
end;

function ArchivoPerfil(Indice: Integer): String;
begin
  Result := '';
  case Indice of
#include AddBackslash(ChildDir) + "Casos.iss"
  end;
end;

procedure InitializeWizard();
begin
  PerfilPage := CreateInputOptionPage(wpWelcome, 'Elegí el perfil de caja',
    'Instalá el sistema para este equipo',
    'Seleccioná el perfil que va a usar esta computadora.', True, False);
  AgregarPerfiles(PerfilPage);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := (CurPageID <> PerfilPage.ID) or (PerfilPage.SelectedValueIndex >= 0);
  if not Result then
    MsgBox('Elegí un perfil para continuar.', mbInformation, MB_OK);
end;

function RutaDesktop(Param: String): String;
begin
  case PerfilPage.SelectedValueIndex of
#include AddBackslash(ChildDir) + "Directorios.iss"
  else
    RaiseException('Falta el perfil instalado.');
  end;
  Result := ExpandConstant('{localappdata}\Programs\') + Result;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Instalador: String;
  Codigo: Integer;
begin
  if CurStep <> ssPostInstall then
    exit;
  Instalador := ArchivoPerfil(PerfilPage.SelectedValueIndex);
  if Instalador = '' then
    RaiseException('No se eligió un perfil de caja.');
  WizardForm.StatusLabel.Caption := 'Preparando el instalador de la caja seleccionada…';
  ExtractTemporaryFile(Instalador);
  if not Exec(ExpandConstant('{tmp}\') + Instalador,
    '/SP- /SILENT /NORESTART /TASKS=desktopicon', ExpandConstant('{tmp}'),
    SW_SHOWNORMAL, ewWaitUntilTerminated, Codigo) then
    RaiseException('No se pudo iniciar el instalador: ' + SysErrorMessage(Codigo));
  if Codigo <> 0 then
    RaiseException('La instalación de la caja terminó con código ' + IntToStr(Codigo));
end;
