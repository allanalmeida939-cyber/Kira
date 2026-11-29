@echo off
rem Gera o Kira.exe na pasta da Kira (usa o compilador que ja vem no Windows)
cd /d "%~dp0"
"%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /out:..\Kira.exe /win32icon:..\wpf\KiraWpf\kira.ico /r:System.Windows.Forms.dll KiraLauncher.cs
