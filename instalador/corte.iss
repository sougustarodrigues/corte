; Instalador do Corte. (Inno Setup 6). O GitHub monta sozinho ao lançar uma versão.
; Instala na pasta do usuário: não pede administrador, e a atualização automática consegue gravar.
#define Versao GetEnv('CORTE_VERSAO')
#if Versao == ""
  #define Versao "1.0.0"
#endif

[Setup]
AppId={{7C2E4B1A-6F0D-4C55-9C1E-C0A7E5D1B2F3}
AppName=Corte.
AppVersion={#Versao}
AppVerName=Corte. {#Versao}
AppPublisher=Gusta
DefaultDirName={localappdata}\Programs\Corte
DefaultGroupName=Corte.
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir=..\saida
OutputBaseFilename=Corte-Instalador-{#Versao}
SetupIconFile=..\app\assets\icone\corte.ico
UninstallDisplayIcon={app}\app\assets\icone\corte.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Languages]
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "atalho"; Description: "Criar atalho na área de trabalho"; GroupDescription: "Atalhos:"

[Files]
Source: "..\runtime\*"; DestDir: "{app}\runtime"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\app\*"; DestDir: "{app}\app"; Excludes: "__pycache__,*.pyc"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\VERSAO"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\REPO"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "..\requirements.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LEIA-ME.md"; DestDir: "{app}"; Flags: ignoreversion

[Dirs]
; seus projetos ficam aqui e nunca são apagados por atualização
Name: "{app}\dados"; Flags: uninsneveruninstall

[Icons]
Name: "{group}\Corte."; Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\app\corte.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\app\assets\icone\corte.ico"; AppUserModelID: "Corte.Editor"
Name: "{userdesktop}\Corte."; Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\app\corte.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\app\assets\icone\corte.ico"; AppUserModelID: "Corte.Editor"; Tasks: atalho

[Run]
Filename: "{app}\runtime\pythonw.exe"; Parameters: """{app}\app\corte.pyw"""; WorkingDir: "{app}"; Description: "Abrir o Corte. agora"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\runtime"
Type: filesandordirs; Name: "{app}\app"
