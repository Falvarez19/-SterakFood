#ifndef PayloadDir
  #error PayloadDir is required
#endif
#ifndef OutputFolder
  #error OutputFolder is required
#endif
#ifndef Version
  #error Version is required
#endif
#ifndef BusinessName
  #error BusinessName is required
#endif
#ifndef InstallerName
  #error InstallerName is required
#endif
#ifndef BusinessId
  #error BusinessId is required
#endif
#define DesktopName BusinessName + " Desktop"
#define DesktopAppId "SterakFoodDesktop." + BusinessId
#define IconoInstalador PayloadDir + "\app\DESKTOP_ICON.ico"
#if FileExists(IconoInstalador)
  #define IconoAcceso "{app}\app\DESKTOP_ICON.ico"
#else
  #define IconoAcceso "{app}\runtime\pythonw.exe"
#endif

[Setup]
#ifdef SmokeTest
AppId=SterakFoodDesktop.{#BusinessId}.Smoke
Uninstallable=no
OutputBaseFilename=SterakFood-Desktop-smoke
#else
AppId=SterakFoodDesktop.{#BusinessId}
Uninstallable=yes
OutputBaseFilename={#InstallerName}
#endif
AppName={#DesktopName}
UninstallDisplayName={#DesktopName}
AppVersion={#Version}
#if FileExists(IconoInstalador)
SetupIconFile={#IconoInstalador}
UninstallDisplayIcon={#IconoAcceso}
#endif
DefaultDirName={localappdata}\Programs\Desktop-{#BusinessId}
DefaultGroupName={#DesktopName}
UsePreviousGroup=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
DisableDirPage=yes
DisableProgramGroupPage=yes
AppMutex=Local\SterakFoodDesktop8765,Local\SterakFoodDesktopSetup8765
CloseApplications=yes
RestartApplications=no
OutputDir={#OutputFolder}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Files]
Source: "{#PayloadDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

#ifndef SmokeTest
[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"

[Icons]
Name: "{group}\{#DesktopName}"; Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\app\desktop_instalado.pyw"""; WorkingDir: "{app}\app"; IconFilename: "{#IconoAcceso}"; AppUserModelID: "{#DesktopAppId}"
Name: "{autodesktop}\{#DesktopName}"; Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\app\desktop_instalado.pyw"""; WorkingDir: "{app}\app"; IconFilename: "{#IconoAcceso}"; AppUserModelID: "{#DesktopAppId}"; Tasks: desktopicon
#if FileExists(PayloadDir + "\app\DESKTOP_UPDATE_CONFIG.json")
Name: "{group}\Vincular actualizaciones de SterakManage"; Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\app\desktop_instalado.pyw"" --activar-sterakmanage"; WorkingDir: "{app}\app"; IconFilename: "{#IconoAcceso}"
#endif
#if FileExists(PayloadDir + "\app\Caja Foodtruck.url")
#if FileExists(IconoInstalador)
Name: "{group}\Caja Foodtruck"; Filename: "{app}\app\Caja Foodtruck.url"; IconFilename: "{#IconoAcceso}"
Name: "{autodesktop}\Caja Foodtruck"; Filename: "{app}\app\Caja Foodtruck.url"; IconFilename: "{#IconoAcceso}"; Tasks: desktopicon

[INI]
Filename: "{app}\app\Caja Foodtruck.url"; Section: "InternetShortcut"; Key: "IconFile"; String: "{#IconoAcceso}"
Filename: "{app}\app\Caja Foodtruck.url"; Section: "InternetShortcut"; Key: "IconIndex"; String: "0"
#else
Name: "{group}\Caja Foodtruck"; Filename: "{app}\app\Caja Foodtruck.url"
Name: "{autodesktop}\Caja Foodtruck"; Filename: "{app}\app\Caja Foodtruck.url"; Tasks: desktopicon
#endif
#endif

[Run]
Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\app\desktop_instalado.pyw"" --primer-inicio"; WorkingDir: "{app}\app"; Description: "Abrir {#DesktopName}"; Flags: nowait postinstall skipifsilent
#endif
