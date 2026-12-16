@echo off
setlocal
cd /d "%~dp0"
echo Deteniendo solo la demostracion de MICELIO.
docker compose -f docker-compose.demo.yml stop organismo-demo
pause
