@echo off
rem Kira completa (servidor, voz, memoria, ferramentas) com a interface WPF.
rem 2026-11-22/12-18: nenhuma janela de console; a telinha de abertura mostra o progresso e, pronta, a WPF abre,
rem o icone fica na bandeja (perto do relogio) e esta janela fecha. O X da WPF esconde (Sair = pela bandeja).
rem O Kira.bat continua abrindo a Kira com a interface web de sempre.
title Kira - iniciando
cd /d "%~dp0"
rem 2026-12-18: sem janela de console. Aberto direto (clique, atalho, Windows), se reabre escondido pelo kira_hidden.vbs;
rem a telinha de abertura (scripts\kira_splash.ps1) mostra o progresso lido de runtime\kira_launch_progress.txt.
rem Log desta abertura: logs\launcher\kira_wpf_launch.log (a telinha: logs\launcher\kira_splash.log).
if not "%KIRA_HIDDEN%"=="1" (
  start "" wscript.exe //nologo "%~dp0scripts\kira_hidden.vbs" "%~f0" %*
  exit /b 0
)
if not exist "%~dp0logs\launcher" mkdir "%~dp0logs\launcher"
if not exist "%~dp0runtime" mkdir "%~dp0runtime"
set "LLOG=%~dp0logs\launcher\kira_wpf_launch.log"
set "KIRA_PROGRESS=%~dp0runtime\kira_launch_progress.txt"
>>"%LLOG%" echo.
>>"%LLOG%" echo %date% %time% ===== Kira WPF.bat inicio (args: %*)
>"%KIRA_PROGRESS%" echo 1^|Conferindo a Kira
start "" /b powershell -NoProfile -STA -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0scripts\kira_splash.ps1" -ProgressFile "%KIRA_PROGRESS%"
set "KIRA_UI=wpf"
set "KIRA_BAT_ARG="
if /i "%~1"=="--autostart" set "KIRA_BAT_ARG=--autostart"
set "WPF_EXE=%~dp0wpf\KiraWpf\bin\Release\net10.0-windows10.0.19041.0\KiraWpf.exe"
rem Kira ja aberta no modo certo = so mostra a WPF; servidor web existente precisa ser reiniciado em modo WPF.
powershell -NoProfile -Command "$mode = ''; try { $mode = (Get-Content '%~dp0runtime\kira_ui_mode' -Raw).Trim().ToLowerInvariant() } catch {}; try { $s = Invoke-RestMethod -Uri http://127.0.0.1:3000/api/boot/state -TimeoutSec 3; if ($s.ready) { if ($mode -eq 'wpf') { exit 7 }; exit 8 } } catch { }; exit 0" >nul 2>&1
if errorlevel 8 (
  >>"%LLOG%" echo %time% Kira aberta no modo HTML: reiniciando no modo WPF
  >"%KIRA_PROGRESS%" echo 2^|Reiniciando a Kira no modo WPF
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\preboot_cleanup_kira.ps1" >>"%LLOG%" 2>&1
  if errorlevel 2 (
    >>"%LLOG%" echo %time% [ERRO] nao foi possivel encerrar a instancia HTML
    >"%KIRA_PROGRESS%" echo error^|Nao foi possivel fechar a Kira aberta no modo HTML.
    exit /b 2
  )
)
if errorlevel 7 (
  >>"%LLOG%" echo %time% Kira ja aberta no modo WPF: so mostra a janela
  start "" "%WPF_EXE%" --kira
  >"%KIRA_PROGRESS%" echo done
  exit /b 0
)
taskkill /im KiraWpf.exe /f >nul 2>&1
rem Instalador (passo 11): versao publicada (com o .NET dentro) - nunca compila no PC do usuario
if exist "%~dp0wpf\publish\KiraWpf.exe" (
  set "WPF_EXE=%~dp0wpf\publish\KiraWpf.exe"
  goto :wpf_pronta
)
rem compila a WPF so quando o codigo dela mudou (antes compilava toda vez: era boa parte da demora)
powershell -NoProfile -Command "$exe = $env:WPF_EXE; if (-not (Test-Path $exe)) { exit 1 }; $t = (Get-Item $exe).LastWriteTime; $new = Get-ChildItem '%~dp0wpf\KiraWpf' -Recurse -File -Include *.cs,*.xaml,*.csproj | Where-Object { $_.FullName -notmatch '\\(obj|bin)\\' -and $_.LastWriteTime -gt $t }; if ($new) { exit 1 }; exit 0" >nul 2>&1
if errorlevel 1 (
  >>"%LLOG%" echo %time% compilando a WPF
  >"%KIRA_PROGRESS%" echo 3^|Atualizando a interface
  pushd "%~dp0wpf\KiraWpf"
  dotnet build -c Release -nologo -v q >>"%LLOG%" 2>&1
  if errorlevel 1 (
    >>"%LLOG%" echo %time% [ERRO] a WPF nao compilou
    >"%KIRA_PROGRESS%" echo error^|A interface WPF nao compilou. Veja logs\launcher\kira_wpf_launch.log
    popd
    exit /b 1
  )
  popd
)
:wpf_pronta
>"%KIRA_PROGRESS%" echo 4^|Limpando e preparando
>>"%LLOG%" echo %time% subindo a Kira (Kira.bat escondido)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\kira_boot_anim.ps1" -Bat "%~dp0Kira.bat" -WpfExe "%WPF_EXE%" -ProgressFile "%KIRA_PROGRESS%" >>"%LLOG%" 2>&1
>>"%LLOG%" echo %time% abertura terminou (codigo %errorlevel%)
exit /b 0
