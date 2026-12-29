@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Tableau de bord : http://127.0.0.1:8301
echo Garder cette fenetre ouverte. Ctrl+C pour tout arreter.
where docker >nul 2>nul
if errorlevel 1 (
  wsl -d Ubuntu -u root docker compose up --build
) else (
  docker compose up --build
)
pause
