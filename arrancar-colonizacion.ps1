# MICELIO — colonización continua (proceso persistente, reanudable).
#
# Este script mantiene viva la colonia sin depender de una conversación: en cada
# ronda reanuda desde el estado guardado, coloniza nuevos espacios y vuelve a
# guardar. Si el proceso muere, la siguiente ronda continúa exactamente donde
# quedó, porque el estado vive en disco y no en memoria.
#
# Uso:
#   .\arrancar-colonizacion.ps1
#   .\arrancar-colonizacion.ps1 -Rondas 0 -GeneracionesPorRonda 50 -PausaSegundos 2
#   .\arrancar-colonizacion.ps1 -Rondas 1          # una sola ronda y termina
#
# Rondas 0 = infinito. No instala nada, no pide permisos de administrador y no
# gasta dinero: toda la evolución es determinista y local.

[CmdletBinding()]
param(
    [int]$Rondas = 0,
    [int]$GeneracionesPorRonda = 40,
    [int]$MaxColonias = 40,
    [double]$PausaSegundos = 1.5,
    [string]$Base = ".runs/colonizacion-viva",
    [string]$Python = ""
)

$raiz = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $raiz
New-Item -ItemType Directory -Force -Path $Base | Out-Null
$log = Join-Path $Base "colonia.log"

function Escribir-Log([string]$texto) {
    $linea = "[{0}] {1}" -f (Get-Date -Format "yyyy-MM-ddTHH:mm:ss"), $texto
    Add-Content -Path $log -Value $linea -Encoding UTF8
}

$candidatos = @()
if (-not [string]::IsNullOrWhiteSpace($Python)) { $candidatos += $Python }
if (-not [string]::IsNullOrWhiteSpace($env:MICELIO_PYTHON)) { $candidatos += $env:MICELIO_PYTHON }
$candidatos += (Join-Path $env:USERPROFILE ".dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe")
$candidatos += "python"
$candidatos += "py"

$elegido = $null
foreach ($candidato in $candidatos) {
    if ([string]::IsNullOrWhiteSpace($candidato)) { continue }
    if ($candidato -like "*\*" -and -not (Test-Path $candidato)) { continue }
    try {
        $v = & $candidato -c "import sys;print('%d.%d' % sys.version_info[:2])" 2>$null
        if ($LASTEXITCODE -eq 0 -and ([string]$v).Trim() -match '^3\.([1-9][0-9]|[1-9])$') {
            $elegido = $candidato; break
        }
    } catch { }
}
if ([string]::IsNullOrWhiteSpace($elegido)) {
    Escribir-Log "BLOQUEO: sin Python 3.10+. Instala desde python.org o usa -Python <ruta>."
    exit 2
}

$env:PYTHONPATH = $raiz
Escribir-Log "MICELIO colonización continua: $elegido"
$ronda = 0
while ($true) {
    $ronda++
    Escribir-Log ("ronda {0}: reanudando y colonizando +{1} generaciones" -f $ronda, $GeneracionesPorRonda)
    $salida = & $elegido -m micelio.colonizacion --reanudar --generaciones 100000 `
        --max-colonias $MaxColonias --base $Base 2>&1
    $salida | Select-Object -Last 30 | ForEach-Object { Add-Content -Path $log -Value $_ -Encoding UTF8 }

    # La corrida en sí no se detiene por sí sola (generaciones 100000); el bucle
    # exterior existe para el caso de caída: al reiniciar, --reanudar continúa.
    if ($Rondas -gt 0 -and $ronda -ge $Rondas) { break }
    Start-Sleep -Seconds $PausaSegundos
}
Escribir-Log "fin: $ronda ronda(s). Estado en $Base\estado.json"
