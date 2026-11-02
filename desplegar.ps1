# Publica StockPilot AI en Google Cloud Run (plan gratuito) usando Neon como base de datos.
# Lo ejecuta el usuario con doble clic en DESPLEGAR.bat. Primera vez: configura todo. Despues: actualiza.
# Las claves se escriben en esta ventana; no se guardan en el proyecto (el archivo temporal se borra).
$ErrorActionPreference = "Continue"
Set-Location -Path $PSScriptRoot

$Region = "us-central1"      # region de nivel 1: entra en el plan gratuito
$Service = "stockpilot"
$ConfigPath = Join-Path $PSScriptRoot "deploy.local.json"
$EnvFile = Join-Path $PSScriptRoot "cloudrun-env.yaml"

function Titulo($t) { Write-Host ""; Write-Host "== $t ==" -ForegroundColor Cyan }
function Ok($t) { Write-Host "  OK  $t" -ForegroundColor Green }
function Aviso($t) { Write-Host "  !!  $t" -ForegroundColor Yellow }
function Fin($t, $code) {
    if (Test-Path $EnvFile) { Remove-Item $EnvFile -Force }
    Write-Host ""; Write-Host $t; Read-Host "Presiona Enter para cerrar"; exit $code
}
function Secreto([int]$bytes) {
    $b = New-Object byte[] $bytes
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b)
    return ([Convert]::ToBase64String($b) -replace '[+/=]', '')
}
function ClaveFernet {
    # 32 bytes aleatorios en base64 "urlsafe" (formato de clave de Fernet).
    $b = New-Object byte[] 32
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b)
    return ([Convert]::ToBase64String($b).Replace('+', '-').Replace('/', '_'))
}
function Yaml($v) { return "'" + ($v -replace "'", "''") + "'" }
function Escribir($ruta, $texto) {
    [System.IO.File]::WriteAllText($ruta, $texto, (New-Object System.Text.UTF8Encoding($false)))
}
function LeerSecreto($prompt) {
    $s = Read-Host $prompt -AsSecureString
    return [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s))
}

# 1. Google Cloud CLI
Titulo "1/6 Herramienta de Google Cloud"
if (-not (Get-Command gcloud -ErrorAction SilentlyContinue)) {
    Aviso "No esta instalada la herramienta de Google Cloud. Se instalara con winget."
    winget install -e --id Google.CloudSDK --accept-package-agreements --accept-source-agreements
    Fin "Instalada. CIERRA esta ventana y vuelve a hacer doble clic en DESPLEGAR.bat." 0
}
Ok "gcloud instalado."

$cuenta = (gcloud auth list --filter=status:ACTIVE --format="value(account)" 2>$null | Select-Object -First 1)
if (-not $cuenta) {
    Aviso "Se abrira el navegador para que inicies sesion con tu cuenta de Google y autorices."
    gcloud auth login
    $cuenta = (gcloud auth list --filter=status:ACTIVE --format="value(account)" 2>$null | Select-Object -First 1)
    if (-not $cuenta) { Fin "No se completo el inicio de sesion en Google." 1 }
}
Ok "Sesion de Google: $cuenta"

$primera = -not (Test-Path $ConfigPath)
if ($primera) {
    # 2. Proyecto y facturacion
    Titulo "2/6 Proyecto de Google Cloud"
    Write-Host "  Si es tu primera vez en Google Cloud, abre antes https://console.cloud.google.com y acepta los terminos."
    $Project = "stockpilot-" + (Get-Random -Minimum 10000 -Maximum 99999)
    Write-Host "  Se creara el proyecto $Project"
    gcloud projects create $Project --name="StockPilot AI"
    if ($LASTEXITCODE -ne 0) { Fin "No se pudo crear el proyecto. Revisa el mensaje de arriba." 1 }
    gcloud config set project $Project | Out-Null

    $cuentas = @(gcloud billing accounts list --filter="open=true" --format="value(name)" 2>$null | Where-Object { $_ })
    if ($cuentas.Count -eq 0) {
        Escribir $ConfigPath (@{ project = $Project; region = $Region; pending = "billing" } | ConvertTo-Json)
        Fin ("No tienes una cuenta de facturacion. Creala en https://console.cloud.google.com/billing " +
             "(pide tarjeta solo para verificar; con el plan gratuito no se cobra) y vuelve a ejecutar DESPLEGAR.bat.") 1
    }
    $Billing = $cuentas[0]
    if ($cuentas.Count -gt 1) {
        for ($i = 0; $i -lt $cuentas.Count; $i++) { Write-Host "  [$i] $($cuentas[$i])" }
        $Billing = $cuentas[[int](Read-Host "  Numero de la cuenta de facturacion a usar")]
    }
    $Billing = $Billing -replace '^billingAccounts/', ''
    gcloud billing projects link $Project --billing-account=$Billing
    if ($LASTEXITCODE -ne 0) { Fin "No se pudo vincular la facturacion." 1 }
    Ok "Facturacion vinculada (con el plan gratuito el costo esperado es 0 USD)."
} else {
    $cfg = Get-Content $ConfigPath -Raw | ConvertFrom-Json
    $Project = $cfg.project
    gcloud config set project $Project | Out-Null
    if ($cfg.pending -eq "billing") {
        $cuentas = @(gcloud billing accounts list --filter="open=true" --format="value(name)" 2>$null | Where-Object { $_ })
        if ($cuentas.Count -eq 0) { Fin "Aun no hay cuenta de facturacion. Creala en https://console.cloud.google.com/billing y vuelve a intentar." 1 }
        $Billing = $cuentas[0] -replace '^billingAccounts/', ''
        gcloud billing projects link $Project --billing-account=$Billing
        if ($LASTEXITCODE -ne 0) { Fin "No se pudo vincular la facturacion." 1 }
        Remove-Item $ConfigPath -Force
        $primera = $true
        $cfg = $null
    } else {
        Ok "Proyecto existente: $Project"
    }
}

if ($primera) {
    # 3. Servicios, almacenamiento y alerta de costos
    Titulo "3/6 Activando servicios (tarda 1-2 minutos)"
    gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com storage.googleapis.com billingbudgets.googleapis.com
    if ($LASTEXITCODE -ne 0) { Fin "No se pudieron activar los servicios." 1 }

    $Bucket = "$Project-archivos"
    gcloud storage buckets create "gs://$Bucket" --location=$Region --uniform-bucket-level-access --public-access-prevention
    if ($LASTEXITCODE -ne 0) { Fin "No se pudo crear el almacenamiento de archivos." 1 }

    $Number = (gcloud projects describe $Project --format="value(projectNumber)")
    $Sa = "$Number-compute@developer.gserviceaccount.com"
    gcloud storage buckets add-iam-policy-binding "gs://$Bucket" --member="serviceAccount:$Sa" --role="roles/storage.objectAdmin" | Out-Null
    gcloud projects add-iam-policy-binding $Project --member="serviceAccount:$Sa" --role="roles/run.builder" --condition=None | Out-Null
    Ok "Almacenamiento privado creado: $Bucket"

    gcloud billing budgets create --billing-account=$Billing --display-name="StockPilot - alerta de costos" --budget-amount=1USD `
        --threshold-rule=percent=0.5 --threshold-rule=percent=1.0 --filter-projects="projects/$Project" | Out-Null
    if ($LASTEXITCODE -eq 0) { Ok "Alerta de presupuesto: te llega un correo si el gasto pasa de 0,50 USD." }
    else { Aviso "No se pudo crear la alerta de presupuesto; puedes crearla en https://console.cloud.google.com/billing/budgets" }

    # 4. Datos de configuracion
    Titulo "4/6 Configuracion"
    Write-Host "  Pega la cadena de conexion de Neon (Dashboard > Connect > copia la que empieza por postgresql://)."
    do {
        $neon = (LeerSecreto "  Conexion de Neon").Trim()
        $ok = $neon -match '^postgres(ql)?://'
        if (-not $ok) { Aviso "Debe empezar por postgresql:// . Vuelve a copiarla desde Neon." }
    } while (-not $ok)
    $dbUrl = $neon -replace '^postgres(ql)?://', 'postgresql+psycopg://'
    if ($dbUrl -notmatch 'sslmode=') { $dbUrl += $(if ($dbUrl.Contains('?')) { '&' } else { '?' }) + 'sslmode=require' }

    Write-Host ""
    Write-Host "  Tu usuario administrador de StockPilot en internet:"
    do { $email = Read-Host "  Correo" } while ($email -notmatch '^[^@\s]+@[^@\s]+\.[^@\s]+$')
    do {
        $pw = LeerSecreto "  Contrasena (minimo 12 caracteres)"
        if ($pw.Length -lt 12) { Aviso "Debe tener al menos 12 caracteres." }
    } while ($pw.Length -lt 12)
    $ak = (LeerSecreto "  ANTHROPIC_API_KEY (opcional, Enter para omitir)").Trim()

    $vars = [ordered]@{
        ENVIRONMENT = "production"
        DATABASE_URL = $dbUrl
        SECRET_KEY = (Secreto 48)
        CREDENTIALS_ENCRYPTION_KEY = (ClaveFernet)
        STORAGE_BACKEND = "gcs"
        GCS_BUCKET = $Bucket
        BOOTSTRAP_ADMIN_EMAIL = $email.Trim()
        BOOTSTRAP_ADMIN_PASSWORD = $pw
    }
    if ($ak) { $vars["ANTHROPIC_API_KEY"] = $ak }
    $yaml = ($vars.GetEnumerator() | ForEach-Object { "$($_.Key): $(Yaml $_.Value)" }) -join "`n"
    Escribir $EnvFile $yaml
    $pw = $null; $neon = $null; $ak = $null
    Escribir $ConfigPath (@{ project = $Project; region = $Region; bucket = $Bucket; service = $Service } | ConvertTo-Json)
    Ok "Configuracion lista (las claves no se guardan en el proyecto)."
} else {
    Titulo "3/6 Servicios ya configurados"
    Titulo "4/6 Configuracion existente"
    $nueva = (LeerSecreto "  Nueva ANTHROPIC_API_KEY (Enter para dejar la actual)").Trim()
    if ($nueva) {
        gcloud run services update $Service --region=$Region --update-env-vars="ANTHROPIC_API_KEY=$nueva" --quiet | Out-Null
        Ok "Clave de Anthropic actualizada."
    }
}

# 5. Construir y publicar
Titulo "5/6 Construyendo y publicando (5 a 15 minutos)"
$deployArgs = @("run", "deploy", $Service, "--source", ".", "--region", $Region, "--allow-unauthenticated",
          "--min-instances", "0", "--max-instances", "1", "--memory", "512Mi", "--cpu", "1",
          "--timeout", "300", "--concurrency", "20", "--quiet")
if ($primera) { $deployArgs += @("--env-vars-file", $EnvFile) }
gcloud @deployArgs
$deployCode = $LASTEXITCODE
if (Test-Path $EnvFile) { Remove-Item $EnvFile -Force }
if ($deployCode -ne 0) { Fin "La publicacion fallo. Copia el mensaje de arriba y compartelo." 1 }

$Url = (gcloud run services describe $Service --region=$Region --format="value(status.url)")
Ok "Publicado en $Url"

# 6. Verificacion y limpieza
Titulo "6/6 Verificando"
$arriba = $false
for ($i = 0; $i -lt 30; $i++) {
    try { if ((Invoke-WebRequest -UseBasicParsing -Uri "$Url/api/health" -TimeoutSec 30).StatusCode -eq 200) { $arriba = $true; break } } catch { }
    Start-Sleep -Seconds 5
}
if (-not $arriba) {
    gcloud run services logs read $Service --region=$Region --limit=40
    Fin "El servicio no respondio. Copia lo que aparece arriba y compartelo." 1
}
Ok "StockPilot responde."

if ($primera) {
    # El administrador ya existe: se elimina la contrasena inicial de la configuracion del servicio.
    gcloud run services update $Service --region=$Region --remove-env-vars=BOOTSTRAP_ADMIN_PASSWORD --quiet | Out-Null
    Ok "Contrasena inicial eliminada de la configuracion del servicio."

    # Conserva solo las 2 imagenes mas recientes para no salir del almacenamiento gratuito.
    $policy = Join-Path $env:TEMP "stockpilot-cleanup.json"
    Escribir $policy '[{"name":"conservar-recientes","action":{"type":"Keep"},"mostRecentVersions":{"keepCount":2}},{"name":"borrar-antiguas","action":{"type":"Delete"},"condition":{"olderThan":"86400s"}}]'
    gcloud artifacts repositories set-cleanup-policies cloud-run-source-deploy --location=$Region --policy=$policy --no-dry-run --quiet | Out-Null
    Remove-Item $policy -Force
}

Write-Host ""
Write-Host "  IMPORTANTE - hazlo ahora mismo:" -ForegroundColor Yellow
Write-Host "  1. Entra con tu correo y contrasena en la pagina que se abre."
Write-Host "  2. StockPilot te pedira activar la verificacion en dos pasos con Google o Microsoft Authenticator."
Write-Host "  3. Guarda los 10 codigos de recuperacion fuera del computador (papel o gestor de contrasenas)."
Write-Host ""
Start-Process $Url
Fin "Listo. StockPilot esta en: $Url  (guarda esta direccion; para actualizar en el futuro vuelve a ejecutar DESPLEGAR.bat)" 0
