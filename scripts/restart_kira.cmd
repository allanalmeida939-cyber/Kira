@echo off
setlocal
set "PROJECT_DIR=%~dp0.."
cd /d "%PROJECT_DIR%"
timeout /t 3 /nobreak >nul
set "KIRA_MODE=web"
if exist "%PROJECT_DIR%\runtime\kira_ui_mode" set /p KIRA_MODE=<"%PROJECT_DIR%\runtime\kira_ui_mode"
rem 2026-11-22: reabre no mesmo modo em que estava (interface WPF ou web)
if /i "%KIRA_MODE%"=="wpf" (
  call "%PROJECT_DIR%\Kira WPF.bat"
) else (
  call "%PROJECT_DIR%\Kira.bat"
)
endlocal
