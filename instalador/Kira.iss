; Instalador da Kira (passo 14). Compilar: "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" Kira.iss
; Programa vai para %LOCALAPPDATA%\Programs\Kira (sem pedir administrador); dados ficam em %APPDATA%\Kira\dados.
#define VerFile FileOpen("..\app\VERSION")
#define AppVer Trim(FileRead(VerFile))
#expr FileClose(VerFile)

[Setup]
AppId={{6B1F3C2A-9D4E-4A7B-8C21-KIRA00000001}
AppName=Kira
AppVersion={#AppVer}
AppPublisher=Kira
DefaultDirName={localappdata}\Programs\Kira
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\saida
OutputBaseFilename=Instalar Kira
SetupIconFile=..\app\wpf\KiraWpf\kira.ico
UninstallDisplayIcon={app}\Kira.exe
UninstallDisplayName=Kira
LicenseFile=TERMOS.txt
Compression=lzma2/fast
SolidCompression=no
DiskSpanning=yes
DiskSliceSize=max
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
WizardStyle=modern
CloseApplications=force

[Languages]
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na área de trabalho"
Name: "autostart"; Description: "Abrir a Kira quando o Windows iniciar"; Flags: unchecked

[Files]
Source: "..\app\*"; DestDir: "{app}"; Excludes: "\launcher\*,*.pyc,__pycache__,\agent\tests\*,\tests\*,\scripts\test_*,\wpf\KiraWpf\bin\*,\wpf\KiraWpf\obj\*,\configs\*,\agent\learning\data\*"; Flags: ignoreversion recursesubdirs createallsubdirs
; configurações padrão: só na primeira instalação (instalar por cima NÃO apaga as escolhas e o aprendizado do usuário)
Source: "..\app\configs\*"; DestDir: "{app}\configs"; Flags: onlyifdoesntexist uninsneveruninstall recursesubdirs createallsubdirs
Source: "..\app\agent\learning\data\*"; DestDir: "{app}\agent\learning\data"; Flags: onlyifdoesntexist uninsneveruninstall recursesubdirs createallsubdirs
Source: "..\redist\MicrosoftEdgeWebview2Setup.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall; Check: PrecisaWebView2

[Icons]
Name: "{userprograms}\Kira"; Filename: "{app}\Kira.exe"; WorkingDir: "{app}"
Name: "{userdesktop}\Kira"; Filename: "{app}\Kira.exe"; WorkingDir: "{app}"; Tasks: desktopicon
Name: "{userstartup}\Kira"; Filename: "{app}\Kira.exe"; Parameters: "--autostart"; WorkingDir: "{app}"; Tasks: autostart

[Run]
Filename: "{tmp}\MicrosoftEdgeWebview2Setup.exe"; Parameters: "/silent /install"; StatusMsg: "Instalando o WebView2 da Microsoft..."; Check: PrecisaWebView2
Filename: "{app}\python\python.exe"; Parameters: """{app}\scripts\kira_dados.py"""; WorkingDir: "{app}"; StatusMsg: "Preparando a pasta dos seus dados..."; Flags: runhidden
Filename: "{app}\Kira.exe"; Description: "Abrir a Kira agora"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{cmd}"; Parameters: "/c taskkill /im KiraWpf.exe /f & taskkill /im livekit-server.exe /f & taskkill /im node.exe /fi ""WINDOWTITLE eq Kira*"" /f"; Flags: runhidden; RunOnceId: "fechar"
Filename: "{app}\python\python.exe"; Parameters: """{app}\scripts\kira_dados.py"" --desligar"; WorkingDir: "{app}"; Flags: runhidden; RunOnceId: "desligar"
; cache do Python criado com a Kira rodando (so pastas __pycache__; as juncoes de dados ja foram desfeitas acima)
Filename: "{cmd}"; Parameters: "/c for /d /r ""{app}"" %d in (__pycache__) do @if exist ""%d"" rd /s /q ""%d"""; Flags: runhidden; RunOnceId: "cache"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\__pycache__"

[Code]
function PrecisaWebView2: Boolean;
var v: String;
begin
  Result := not (RegQueryStringValue(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', v) and (v <> '') and (v <> '0.0.0.0'))
    and not (RegQueryStringValue(HKCU, 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', v) and (v <> '') and (v <> '0.0.0.0'));
end;

// instalar por cima (atualizar): fecha a Kira desta pasta antes de trocar os arquivos
function PrepareToInstall(var NeedsRestart: Boolean): String;
var rc: Integer;
begin
  Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
    '-NoProfile -ExecutionPolicy Bypass -Command "$a=''' + ExpandConstant('{app}') + '''; Get-CimInstance Win32_Process | Where-Object { ($_.ExecutablePath -and $_.ExecutablePath.StartsWith($a,[StringComparison]::OrdinalIgnoreCase)) -or ($_.CommandLine -and $_.CommandLine.IndexOf($a,[StringComparison]::OrdinalIgnoreCase) -ge 0 -and $_.Name -ne ''powershell.exe'') } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; Start-Sleep 2"',
    '', SW_HIDE, ewWaitUntilTerminated, rc);
  Result := '';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    SuppressibleMsgBox('A Kira foi removida. Suas conversas, memórias e configurações continuam em %APPDATA%\Kira\dados (apague essa pasta se quiser tirar tudo).', mbInformation, MB_OK, IDOK);
end;
