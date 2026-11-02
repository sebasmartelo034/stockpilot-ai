@echo off
rem Aplica una nueva version de StockPilot AI en este PC (conserva tus datos y tu archivo .env).
rem Antes: copia los archivos nuevos encima de esta carpeta.
cd /d "%~dp0"
if not exist ".env" (
  echo No encuentro el archivo .env. Esta carpeta no parece tener StockPilot instalado: usa INSTALAR.bat.
  pause
  exit /b 1
)
echo == 1/4 Copia de seguridad de la base de datos ==
docker compose up -d db
timeout /t 10 /nobreak >nul
call RESPALDAR.bat nopause
echo.
echo == 2/4 Construyendo la nueva version (puede tardar unos minutos) ==
docker compose up -d --build
if errorlevel 1 (
  echo No se pudo construir. Abre Docker Desktop y vuelve a intentar.
  pause
  exit /b 1
)
echo.
echo == 3/4 Esperando al servidor ==
set /a intentos=0
:esperar
set /a intentos+=1
powershell -NoProfile -Command "try { $r = Invoke-WebRequest -UseBasicParsing -Uri http://localhost:8000/api/health -TimeoutSec 5; exit [int]($r.StatusCode -ne 200) } catch { exit 1 }"
if not errorlevel 1 goto listo
if %intentos% GEQ 40 (
  docker compose logs --tail 60 backend
  echo El servidor no respondio. Copia lo que aparece arriba y compartelo.
  pause
  exit /b 1
)
timeout /t 5 /nobreak >nul
goto esperar
:listo
echo Servidor funcionando.
echo.
echo == 4/4 Pruebas automaticas ==
docker compose exec -T backend pytest -q
set pruebas=%errorlevel%
docker compose exec -T backend alembic check
set migr=%errorlevel%
if "%pruebas%%migr%"=="00" (
  echo Todas las pruebas pasaron.
) else (
  echo Algunas verificaciones fallaron. Copia lo que aparece arriba y compartelo.
)
start "" http://localhost:3000
pause
