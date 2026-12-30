<#
.SYNOPSIS
    Lance la pile locale complete RAGTIME (FastAPI :8000 + Worker ARQ + Frontend Vite :3000).
.DESCRIPTION
    Conforme a US-DEVOPS-11 (Cloture Jalon 4) :
    1. Verifie PostgreSQL (5432), Redis (6379) et Ollama (11434)
    2. Verifie la disponibilite des ports 8000 (API) et 3000 (Frontend)
    3. Applique les migrations Alembic (alembic upgrade head)
    4. Demarre Uvicorn FastAPI (port 8000) + Worker ARQ, attend /health OK
    5. Demarre Vite (port 3000 --strictPort) avec proxy /api -> http://localhost:8000
#>

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

Write-Host "================================================================================" -ForegroundColor Cyan
Write-Host "  RAGTIME - DEMARRAGE LOCAL FULL-STACK (API + ARQ WORKER + FRONTEND)" -ForegroundColor Cyan
Write-Host "================================================================================" -ForegroundColor Cyan

python scripts/verify_backend_readiness.py
if ($LASTEXITCODE -ne 0) {
    Write-Error "Infrastructure socle (PostgreSQL, Redis ou Ollama) indisponible."
    exit 1
}

foreach ($port in @(8000, 3000)) {
    $existing = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($existing) {
        $proc = Get-Process -Id $existing.OwningProcess -ErrorAction SilentlyContinue
        Write-Error ("Le port {0} est deja occupe par {1} (PID {2}). Fermez cet ancien processus (Stop-Process -Id {2} -Force) avant de lancer npm run dev:stack." -f $port, $proc.ProcessName, $existing.OwningProcess)
        exit 1
    }
}

$env:PYTHONPATH = Join-Path $RepoRoot "backend"

Write-Host "`n[1/4] Verification des migrations Alembic..." -ForegroundColor Yellow
alembic upgrade head
if ($LASTEXITCODE -ne 0) {
    Write-Error "Echec lors de la migration Alembic."
    exit 1
}

$ApiProc = $null
$WorkerProc = $null

try {
    Write-Host "[2/4] Demarrage du backend FastAPI (http://localhost:8000)..." -ForegroundColor Yellow
    $ApiProc = Start-Process -FilePath "uvicorn" `
        -ArgumentList "app.main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8000" `
        -WorkingDirectory $RepoRoot `
        -PassThru -NoNewWindow

    Write-Host "[3/4] Demarrage du Worker ARQ (ingestion asynchrone Redis -> pgvector)..." -ForegroundColor Yellow
    $WorkerProc = Start-Process -FilePath "arq" `
        -ArgumentList "app.core.worker.WorkerSettings" `
        -WorkingDirectory $RepoRoot `
        -PassThru -NoNewWindow

    $apiReady = $false
    for ($i = 0; $i -lt 30; $i++) {
        if ($ApiProc.HasExited) {
            throw "Le serveur FastAPI a quitte prematurement."
        }
        try {
            $health = Invoke-RestMethod -Uri "http://127.0.0.1:8000/health" -TimeoutSec 1
            if ($health.status -eq "healthy" -or $health.status -eq "ok") {
                $apiReady = $true
                break
            }
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }
    if (-not $apiReady) {
        throw "Le serveur FastAPI sur http://127.0.0.1:8000/health n'a pas repondu a temps."
    }

    Write-Host "[4/4] Demarrage du Frontend Vite (http://localhost:3000, mode reel strictPort)..." -ForegroundColor Green
    Write-Host "Ouvrez http://localhost:3000 et appuyez sur Ctrl+C pour arreter toute la pile." -ForegroundColor DarkGray
    npx vite --port=3000 --strictPort --host=0.0.0.0
}
finally {
    Write-Host "`nArret des processus backend RAGTIME..." -ForegroundColor Yellow
    if ($WorkerProc -and -not $WorkerProc.HasExited) {
        Stop-Process -Id $WorkerProc.Id -Force -ErrorAction SilentlyContinue
    }
    if ($ApiProc -and -not $ApiProc.HasExited) {
        Stop-Process -Id $ApiProc.Id -Force -ErrorAction SilentlyContinue
    }
    Write-Host "Pile locale arretee." -ForegroundColor Green
}
