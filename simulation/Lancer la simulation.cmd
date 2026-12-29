@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv\pret.txt (
  echo Premiere utilisation : installation des bibliotheques...
  py -3 -m venv .venv || goto erreur
  .venv\Scripts\python -m pip install -q -r requirements.txt || goto erreur
  echo ok> .venv\pret.txt
)
.venv\Scripts\python lancer.py %*
pause
exit /b
:erreur
echo Installation impossible. Verifiez Python 3.10 ou plus et la connexion internet.
pause
