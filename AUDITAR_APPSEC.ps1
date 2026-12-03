# R24 - Auditoria local reproducible. No despliega ni modifica bases.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$report = Join-Path $PSScriptRoot 'security-reports'
New-Item -ItemType Directory -Force -Path $report | Out-Null
$fail = @()
function Run-Check($Name, [scriptblock]$Command) {
    Write-Host "=== $Name ==="
    try {
        & $Command
        if ($LASTEXITCODE -ne 0) { $script:fail += $Name }
    } catch {
        Write-Warning "$Name no pudo completarse."
        $script:fail += $Name
    }
}
Run-Check 'Git diff --check' { git diff --check HEAD }
Run-Check 'Entorno ignorado por Git' {
    git check-ignore --quiet .env
}
$tracked = @(git ls-files)
$private = @($tracked | Where-Object {
    $_ -match '(^|/)(\.env($|\.)|.*\.(p12|pfx|pem|key|sqlite3?|tar\.gz)$|VINCULAR_IMPRESORA_.*\.json$)' -and
    $_ -ne '.env.example'
})
if ($private.Count -gt 0) {
    Write-Warning 'Hay nombres de archivos potencialmente privados rastreados. Revisar localmente.'
    $fail += 'Archivos privados'
}
Run-Check 'Django Desktop check' { python manage.py check --settings=SisPedidos.settings_desktop }
Run-Check 'Django modelos' { python manage.py makemigrations --check --dry-run --settings=SisPedidos.settings_desktop }
Run-Check 'Dependencias compatibles' { python -m pip check }
Run-Check 'Auditoria dependencias' { python -m pip_audit --format json --output (Join-Path $report 'pip-audit.json') }
Run-Check 'Bandit - codigo Python' {
    python -m bandit -r SisPedidos pedidos marca desktop6c desktop6d desktop6e sf_neon_media -f json -o (Join-Path $report 'bandit.json')
}
if (Get-Command gitleaks -ErrorAction SilentlyContinue) {
    Run-Check 'Gitleaks - historial Git' {
        gitleaks git --redact=100 --log-opts="--all" --report-format json --report-path (Join-Path $report 'gitleaks.json') .
    }
} else {
    Write-Warning 'Gitleaks no instalado. El historial NO fue auditado.'
    $fail += 'Gitleaks pendiente'
}
# Solo prueba del perfil web con variables ficticias, sin heredar credenciales
# reales y sin conectar a Neon. La validacion de Render se hace por separado.
Run-Check 'Django check --deploy (entorno simulado)' {
    python -c "import os,secrets,subprocess,sys; env=dict(os.environ); env.update(DJANGO_SETTINGS_MODULE='SisPedidos.settings',RENDER='false',STERAK_PRODUCTION='1',SECRET_KEY=secrets.token_urlsafe(60),DEBUG='False',ALLOWED_HOSTS='localhost',CSRF_TRUSTED_ORIGINS='',DATABASE_URL=''); sys.exit(subprocess.call([sys.executable,'manage.py','check','--deploy','--settings=SisPedidos.settings'],env=env))"
}
Write-Host 'Reportes privados en security-reports. No subirlos al repositorio.'
if ($fail.Count -gt 0) {
    Write-Warning ('Revisar: ' + ($fail -join ', '))
    exit 1
}
Write-Host 'Escaneos ejecutados. Revisar advertencias y falsos positivos antes del despliegue.'
