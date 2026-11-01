@echo off
rem Apaga StockPilot AI (los datos se conservan).
cd /d "%~dp0"
docker compose down
echo StockPilot apagado. Tus datos quedan guardados.
pause
