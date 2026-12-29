@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv\pret.txt (
  echo Premiere utilisation : installation de Flower, PyTorch et Streamlit ^(environ 1,3 Go^)...
  py -3.13 -m venv .venv || goto erreur
  .venv\Scripts\python -m pip install -q -r requirements.txt || goto erreur
  echo ok> .venv\pret.txt
)
.venv\Scripts\python -X utf8 demarrer.py %*
pause
exit /b
:erreur
echo Installation impossible. Verifiez Python 3.13 et la connexion internet.
pause
