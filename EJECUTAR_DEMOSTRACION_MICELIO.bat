@echo off
setlocal
cd /d "%~dp0"

for /f %%I in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd-HHmmss"') do set "RUN_ID=%%I"
if not defined RUN_ID set "RUN_ID=%RANDOM%"
set "MICELIO_RUN_NAME=ejecucion-viva-%RUN_ID%"
if not exist ".runs" mkdir ".runs"

echo Iniciando una espora MICELIO en CartPole con dashboard en vivo.
echo Esta demostracion no conecta con Freqtrade ni envia operaciones.
docker compose -f docker-compose.demo.yml up -d --build --force-recreate organismo-demo
if errorlevel 1 (
  echo No se pudo iniciar la demostracion. Revisa el mensaje de Docker.
  pause
  exit /b 1
)
start "" "http://127.0.0.1:8890"
echo Dashboard: http://127.0.0.1:8890
echo La espora sigue aprendiendo en segundo plano.
echo Para detenerla, ejecuta DETENER_DEMOSTRACION_MICELIO.bat.
echo Resultados: .runs%MICELIO_RUN_NAME%
pause
