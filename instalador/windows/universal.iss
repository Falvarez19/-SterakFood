#ifndef PayloadDir
  #error PayloadDir is required
#endif
#ifndef OutputFolder
  #error OutputFolder is required
#endif
[Setup]
AppId=SterakFoodDesktop.Universal
AppName=SterakFood Desktop Universal
AppVersion=1.0.4
DefaultDirName={localappdata}\Programs\SterakFoodUniversal
DefaultGroupName=SterakFood Desktop Universal
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
DisableDirPage=yes
DisableProgramGroupPage=yes
AppMutex=Local\SterakFoodDesktop8765,Local\SterakFoodDesktopSetup8765,Local\SterakFoodUniversalSetup
CloseApplications=yes
RestartApplications=no
OutputDir={#OutputFolder}
OutputBaseFilename=SterakFood-Instalador-Universal-Final-v1.0.4
SetupIconFile={#PayloadDir}\app\DESKTOP_ICON.ico
UninstallDisplayIcon={app}\app\DESKTOP_ICON.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Files]
Source: "{#PayloadDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\SterakFood Desktop Universal"; Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\app\universal_start.pyw"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\DESKTOP_ICON.ico"
Name: "{autodesktop}\SterakFood Desktop Universal"; Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\app\universal_start.pyw"""; WorkingDir: "{app}\app"; IconFilename: "{app}\app\DESKTOP_ICON.ico"

[Run]
Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\app\universal_start.pyw"""; WorkingDir: "{app}\app"; Description: "Activar y abrir la caja"; Flags: nowait postinstall skipifsilent
