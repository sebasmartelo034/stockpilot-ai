@echo off
rem Enciende StockPilot AI y abre el navegador.
cd /d "%~dp0"
docker compose up -d
if errorlevel 1 (
  echo No se pudo encender. Abre Docker Desktop y vuelve a intentar.
  pause
  exit /b 1
)
echo Esperando a que StockPilot arranque...
timeout /t 15 /nobreak >nul
start "" http://localhost:3000
