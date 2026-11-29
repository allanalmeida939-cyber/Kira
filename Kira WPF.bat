@echo off
rem Kira completa (servidor, voz, memoria, ferramentas) com a interface WPF.
rem 2026-11-22: so esta janela aparece, com a animacao de abertura; a Kira sobe escondida e, pronta, a WPF abre,
rem o icone fica na bandeja (perto do relogio) e esta janela fecha. O X da WPF esconde (Sair = pela bandeja).
rem O Kira.bat continua abrindo a Kira com a interface web de sempre.
title Kira - iniciando
cd /d "%~dp0"
set "KIRA_UI=wpf"
set "KIRA_BAT_ARG="
if /i "%~1"=="--autostart" set "KIRA_BAT_ARG=--autostart"
set "WPF_EXE=%~dp0wpf\KiraWpf\bin\Release\net10.0-windows10.0.19041.0\KiraWpf.exe"
if exist "%~dp0wpf\publish\KiraWpf.exe" set "WPF_EXE=%~dp0wpf\publish\KiraWpf.exe"
rem Kira ja aberta e respondendo = so mostra a WPF (abrir de novo acorda a que esta escondida)
powershell -NoProfile -Command "try { $s = Invoke-RestMethod -Uri http://127.0.0.1:3000/api/boot/state -TimeoutSec 3; if ($s.ready) { exit 7 } } catch { }; exit 0" >nul 2>&1
if errorlevel 7 (
  start "" "%WPF_EXE%" --kira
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
  echo Atualizando a interface...
  pushd "%~dp0wpf\KiraWpf"
  dotnet build -c Release -nologo -v q
  if errorlevel 1 (
    echo.
    echo A interface WPF nao compilou. Veja o erro acima.
    popd
    pause
    exit /b 1
  )
  popd
  cls
)
:wpf_pronta
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\kira_boot_anim.ps1" -Bat "%~dp0Kira.bat" -WpfExe "%WPF_EXE%"
exit /b 0
