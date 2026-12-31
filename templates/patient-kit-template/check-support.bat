@echo off
setlocal
set "SCRIPT=%~dp0enable-ssh.ps1"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT%" -SelfCheck
