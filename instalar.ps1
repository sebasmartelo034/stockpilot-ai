# Instalador de StockPilot AI para Windows.
# Lo ejecuta el usuario con doble clic en INSTALAR.bat. Se puede ejecutar varias veces sin problema.
# Continue: en Windows PowerShell 5.1 la salida de error de docker no debe detener el script;
# cada paso revisa $LASTEXITCODE.
$ErrorActionPreference = "Continue"
Set-Location -Path $PSScriptRoot

function Titulo($t) { Write-Host ""; Write-Host "== $t ==" -ForegroundColor Cyan }
function Ok($t) { Write-Host "  OK  $t" -ForegroundColor Green }
function Aviso($t) { Write-Host "  !!  $t" -ForegroundColor Yellow }
function Fin($t, $code) { Write-Host ""; Write-Host $t; Read-Host "Presiona Enter para cerrar"; exit $code }

function Secreto([int]$bytes) {
    $b = New-Object byte[] $bytes
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b)
    return ([Convert]::ToBase64String($b) -replace '[+/=]', '')
}

function Escribir-Env($ruta, $texto) {
    # UTF-8 sin BOM: el backend lee este archivo directamente.
    [System.IO.File]::WriteAllText($ruta, $texto, (New-Object System.Text.UTF8Encoding($false)))
}

# 1. Docker
Titulo "1/5 Docker Desktop"
$docker = Get-Command docker -ErrorAction SilentlyContinue
if (-not $docker) {
    Aviso "Docker Desktop no esta instalado. Se instalara ahora con winget (programa oficial de Microsoft)."
    Aviso "Windows te pedira permiso de administrador: acepta."
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if (-not $winget) {
        Fin "No se encontro winget. Instala Docker Desktop desde https://www.docker.com/products/docker-desktop/ y vuelve a ejecutar INSTALAR.bat." 1
    }
    winget install -e --id Docker.DockerDesktop --accept-package-agreements --accept-source-agreements
    Fin "Docker Desktop quedo instalado. AHORA: 1) reinicia el PC, 2) abre Docker Desktop y acepta sus terminos (puedes omitir crear cuenta), 3) vuelve a ejecutar INSTALAR.bat." 0
}
Ok "Docker esta instalado."

docker info *> $null
if ($LASTEXITCODE -ne 0) {
    Aviso "Docker Desktop no esta encendido. Intentando abrirlo..."
    $exe = Join-Path $env:ProgramFiles "Docker\Docker\Docker Desktop.exe"
    if (Test-Path $exe) { Start-Process $exe }
    $listo = $false
    for ($i = 0; $i -lt 36; $i++) {
        Start-Sleep -Seconds 5
        docker info *> $null
        if ($LASTEXITCODE -eq 0) { $listo = $true; break }
    }
    if (-not $listo) {
        Fin "Docker no arranco. Abre Docker Desktop, espera a que diga 'Engine running' y vuelve a ejecutar INSTALAR.bat." 1
    }
}
Ok "Docker esta encendido."

# 2. Configuracion (.env)
Titulo "2/5 Configuracion"
$envPath = Join-Path $PSScriptRoot ".env"
if (Test-Path $envPath) {
    Ok "Ya existe el archivo .env; se conserva."
} else {
    Write-Host "  Vas a crear tu usuario administrador de StockPilot."
    do { $email = Read-Host "  Tu correo" } while ($email -notmatch '^[^@\s]+@[^@\s]+\.[^@\s]+$')
    do {
        $sec = Read-Host "  Contrasena para StockPilot (minimo 12 caracteres)" -AsSecureString
        $plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
        if ($plain.Length -lt 12) { Aviso "Debe tener al menos 12 caracteres." }
        elseif ($plain.Contains("'")) { Aviso "No uses comillas simples ('). Elige otra."; $plain = "" }
    } while ($plain.Length -lt 12)
    Write-Host ""
    Write-Host "  Opcional: clave de la API de Anthropic para leer facturas en PDF y foto."
    Write-Host "  Si no la tienes, presiona Enter (los XML/ZIP funcionan sin ella)."
    $ak = Read-Host "  ANTHROPIC_API_KEY"

    $plantilla = Get-Content (Join-Path $PSScriptRoot ".env.example") -Raw
    $plantilla = $plantilla -replace '(?m)^POSTGRES_PASSWORD=.*$', ("POSTGRES_PASSWORD=" + (Secreto 24))
    $plantilla = $plantilla -replace '(?m)^SECRET_KEY=.*$', ("SECRET_KEY=" + (Secreto 48))
    $plantilla = $plantilla -replace '(?m)^BOOTSTRAP_ADMIN_EMAIL=.*$', ("BOOTSTRAP_ADMIN_EMAIL=" + $email.Trim())
    $plantilla = $plantilla -replace '(?m)^BOOTSTRAP_ADMIN_PASSWORD=.*$', ("BOOTSTRAP_ADMIN_PASSWORD='" + $plain.Replace('$', '$$') + "'")
    if ($ak.Trim()) { $plantilla = $plantilla -replace '(?m)^ANTHROPIC_API_KEY=.*$', ("ANTHROPIC_API_KEY=" + $ak.Trim()) }
    Escribir-Env $envPath $plantilla
    $plain = $null
    Ok "Configuracion creada (claves internas generadas al azar)."
}

# 3. Construir y arrancar
Titulo "3/5 Construyendo y arrancando (la primera vez tarda varios minutos)"
docker compose up -d --build
if ($LASTEXITCODE -ne 0) { Fin "Fallo al construir o arrancar. Copia el error de arriba y compartelo." 1 }

$arriba = $false
for ($i = 0; $i -lt 60; $i++) {
    try {
        $r = Invoke-WebRequest -UseBasicParsing -Uri "http://localhost:8000/api/health" -TimeoutSec 5
        if ($r.StatusCode -eq 200) { $arriba = $true; break }
    } catch { }
    Start-Sleep -Seconds 5
}
if (-not $arriba) {
    docker compose logs --tail 60 backend
    Fin "El servidor no respondio. Copia lo que aparece arriba y compartelo." 1
}
Ok "Servidor funcionando."

# El administrador ya se creo: se borra la contrasena del archivo .env.
$contenido = Get-Content $envPath -Raw
if ($contenido -match '(?m)^BOOTSTRAP_ADMIN_PASSWORD=.+\r?$') {
    Escribir-Env $envPath ($contenido -replace '(?m)^BOOTSTRAP_ADMIN_PASSWORD=.*$', 'BOOTSTRAP_ADMIN_PASSWORD=')
    Ok "Contrasena inicial borrada del archivo .env (tu usuario ya existe)."
}

# 4. Pruebas
Titulo "4/5 Verificando (pruebas automaticas)"
docker compose exec -T backend pytest -q
$pruebas = $LASTEXITCODE
docker compose exec -T backend alembic check
$migr = $LASTEXITCODE
if ($pruebas -eq 0 -and $migr -eq 0) { Ok "Todas las pruebas pasaron." } else { Aviso "Algunas verificaciones fallaron. Copia lo que aparece arriba y compartelo; puedes usar StockPilot mientras tanto." }

# 5. Interfaz
Titulo "5/5 Abriendo StockPilot"
$web = $false
for ($i = 0; $i -lt 60; $i++) {
    try {
        $r = Invoke-WebRequest -UseBasicParsing -Uri "http://localhost:3000/login" -TimeoutSec 10
        if ($r.StatusCode -eq 200) { $web = $true; break }
    } catch { }
    Start-Sleep -Seconds 5
}
if ($web) { Start-Process "http://localhost:3000" } else { Aviso "La interfaz aun esta compilando; abre http://localhost:3000 en un minuto." }

Fin "Listo. StockPilot esta en http://localhost:3000 (inicia sesion con tu correo y contrasena). Para apagarlo usa DETENER.bat y para encenderlo INICIAR.bat." 0
