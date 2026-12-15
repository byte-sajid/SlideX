@echo off
rem One-click Windows build: exe + installer. Run from anywhere.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build_exe.ps1"
if errorlevel 1 pause
