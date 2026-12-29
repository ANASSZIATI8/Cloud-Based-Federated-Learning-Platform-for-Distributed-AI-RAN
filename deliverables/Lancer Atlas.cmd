@echo off
cd /d "%~dp0"
node -e "fetch('http://127.0.0.1:8787/health',{signal:AbortSignal.timeout(1000)}).then(r=>r.json()).then(d=>process.exit(d.role==='coordinator'?0:1)).catch(()=>process.exit(1))"
if not errorlevel 1 (
  start "" http://127.0.0.1:8787/
  exit /b
)
node atlas-server.cjs --open
pause
