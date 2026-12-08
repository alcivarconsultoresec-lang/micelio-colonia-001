# Arranque reproducible de MICELIO en Windows (sin privilegios, sin instalar nada).
#
# Uso:
#   .\arrancar-micelio.ps1
#   .\arrancar-micelio.ps1 -Generaciones 12 -Minutos 5
#   .\arrancar-micelio.ps1 -Reanudar
#   .\arrancar-micelio.ps1 -Consultar          # autoriza consultas externas gratuitas
#   .\arrancar-micelio.ps1 -Python "C:\ruta\python.exe"
#
# El script localiza un Python 3.10+ válido, valida que el proyecto importe,
# lanza la colonia con presupuesto de tiempo y registra todo en .runs\v5\.

[CmdletBinding()]
param(
    [int]$Generaciones = 8,
    [double]$Minutos = 2,
    [int]$Poblacion = 12,
    [switch]$Reanudar,
    [switch]$Consultar,
    [int]$ConsultasMax = 30,
    [string]$Python = ""
)

$raiz = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $raiz
$base = Join-Path $raiz ".runs\v5"
New-Item -ItemType Directory -Force -Path $base | Out-Null
$log = Join-Path $base "launcher.log"

function Escribir-Log([string]$texto) {
    $linea = "[{0}] {1}" -f (Get-Date -Format "yyyy-MM-ddTHH:mm:ss"), $texto
    Write-Host $linea
    Add-Content -Path $log -Value $linea -Encoding UTF8
}

$candidatos = @()
if (-not [string]::IsNullOrWhiteSpace($Python)) { $candidatos += $Python }
if (-not [string]::IsNullOrWhiteSpace($env:MICELIO_PYTHON)) { $candidatos += $env:MICELIO_PYTHON }
$candidatos += (Join-Path $env:USERPROFILE ".dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe")
$candidatos += "python"
$candidatos += "py"

Escribir-Log "MICELIO v5 - arranque"
$elegido = $null
$version = $null
foreach ($candidato in $candidatos) {
    if ([string]::IsNullOrWhiteSpace($candidato)) { continue }
    if ($candidato -like "*\*" -and -not (Test-Path $candidato)) { continue }
    try {
        $salida = & $candidato -c "import sys;print('%d.%d' % sys.version_info[:2])" 2>$null
        if ($LASTEXITCODE -eq 0 -and -not [string]::IsNullOrWhiteSpace($salida)) {
            $texto = ([string]$salida).Trim()
            if ($texto -match '^3\.([1-9][0-9]|[1-9])$') {
                $elegido = $candidato
                $version = $texto
                break
            }
        }
    } catch { }
}

if ([string]::IsNullOrWhiteSpace($elegido)) {
    Escribir-Log "BLOQUEO: no se encontro Python 3.10 o superior."
    Escribir-Log "Instala desde https://www.python.org/downloads/windows/ marcando 'Add python.exe to PATH'."
    Escribir-Log "Tambien puedes indicar el interprete con: .\arrancar-micelio.ps1 -Python <ruta>\python.exe"
    exit 2
}
Escribir-Log ("Python {0} en {1}" -f $version, $elegido)

$env:PYTHONPATH = $raiz
if ($Consultar) {
    if ([string]::IsNullOrWhiteSpace($env:OPENROUTER_API_KEY)) {
        Escribir-Log "Aviso: -Consultar sin OPENROUTER_API_KEY; se usara solo el determinista."
    } else {
        $env:MICELIO_ALLOW_NETWORK = "1"
        Escribir-Log "Red autorizada para consultas gratuitas; la clave no se registra."
    }
}

$validacion = & $elegido -c "import micelio.v5; print('import ok')" 2>&1
if ($LASTEXITCODE -ne 0) {
    Escribir-Log ("BLOQUEO: el proyecto no importa -> " + ($validacion -join " "))
    exit 3
}
Escribir-Log ("Validacion: " + (($validacion | Select-Object -Last 1)))

$argumentos = @("-m", "micelio.v5",
    "--generaciones", $Generaciones,
    "--minutos", $Minutos,
    "--poblacion", $Poblacion,
    "--consultas-max", $ConsultasMax,
    "--base", $base)
if ($Reanudar) { $argumentos += "--reanudar" }
if ($Consultar) { $argumentos += "--consultar" }

Escribir-Log ("Ejecutando: {0} {1}" -f $elegido, ($argumentos -join " "))
& $elegido @argumentos 2>&1 | Tee-Object -FilePath (Join-Path $base "ultima-ejecucion.log") -Append
$codigo = $LASTEXITCODE
Escribir-Log ("Finalizado con codigo {0}. Estado en {1}" -f $codigo, (Join-Path $base "estado.json"))
exit $codigo
