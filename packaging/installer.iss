; Installateur Windows de Konvergo (Inno Setup 6, https://jrsoftware.org/isinfo.php)
; Compilé par packaging/build.ps1 après PyInstaller. Produit packaging/output/Konvergo-Setup-<version>.exe

#define AppName "Konvergo"
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif

[Setup]
; AppId ne doit JAMAIS changer : c'est lui qui permet de mettre à jour une installation existante.
AppId={{BAE69AE0-4A67-496E-A629-E63D6213599C}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Konvergo contributors
AppPublisherURL=https://github.com/ashbornarise/Konvergo
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
; Installation possible sans droits administrateur (dans le profil de l'utilisateur)
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=output
OutputBaseFilename=Konvergo-Setup-{#AppVersion}
SetupIconFile=konvergo.ico
UninstallDisplayIcon={app}\Konvergo.exe
LicenseFile=..\LICENSE
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\Konvergo\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\Konvergo.exe"
Name: "{group}\Désinstaller {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\Konvergo.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Konvergo.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
