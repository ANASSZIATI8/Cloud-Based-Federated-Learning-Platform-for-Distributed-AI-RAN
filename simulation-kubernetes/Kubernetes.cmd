@echo off
chcp 65001 >nul
cd /d "%~dp0"
wsl -d Ubuntu -u root bash kubernetes.sh
pause
