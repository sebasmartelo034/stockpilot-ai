@echo off
rem Copia de seguridad de la base de datos de StockPilot.
cd /d "%~dp0"
if not exist respaldos mkdir respaldos
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd-HHmm"') do set FECHA=%%i
docker compose exec -T db pg_dump -U stockpilot -Fc stockpilot > "respaldos\stockpilot-%FECHA%.dump"
echo Respaldo guardado en la carpeta respaldos.
if /i not "%~1"=="nopause" pause
