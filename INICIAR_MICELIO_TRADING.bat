@echo off
setlocal
cd /d "%~dp0"
where docker >nul 2>nul
if errorlevel 1 (
  echo Docker Desktop no esta instalado o no esta en PATH.
  echo Instala Docker Desktop: https://www.docker.com/products/docker-desktop/
  pause
  exit /b 1
)
docker info >nul 2>nul
if errorlevel 1 (
  echo Abre Docker Desktop y espera a que indique que esta funcionando.
  pause
  exit /b 1
)
if not exist .env (
  powershell -NoProfile -Command "$a=[guid]::NewGuid().ToString('N'); $b=[guid]::NewGuid().ToString('N'); Set-Content -NoNewline .env ('FT_API_PASSWORD='+$a+[Environment]::NewLine+'FT_JWT_SECRET='+$b+[Environment]::NewLine)"
)
if not exist user_data\strategies mkdir user_data\strategies
echo Iniciando Freqtrade y MICELIO en simulacion...
docker compose up -d --build
if errorlevel 1 (
  echo No se pudo iniciar. Revisa Docker Desktop y vuelve a ejecutar.
  pause
  exit /b 1
)
echo.
echo Dashboard: http://127.0.0.1:8899
echo Freqtrade API local: http://127.0.0.1:8081
start "" http://127.0.0.1:8899
docker compose ps
pause
