<#
.SYNOPSIS
    Lance la pile locale complete RAGTIME (FastAPI :8000 + Worker ARQ + Frontend Vite :3000).
.DESCRIPTION
    Conforme a US-DEVOPS-11 (Cloture Jalon 4) :
    1. Verifie PostgreSQL (5432), Redis (6379) et Ollama (11434)
    2. Applique les migrations Alembic (alembic upgrade head)
    3. Demarre Uvicorn FastAPI (port 8000) et le Worker ARQ (ingestion asynchrone)
    4. Demarre Vite (port 3000) avec proxy /api -> http://localhost:8000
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

    Start-Sleep -Seconds 2
    if ($ApiProc.HasExited) {
        throw "Le serveur FastAPI a quitte prematurement (verifiez si le port 8000 est deja utilise)."
    }

    Write-Host "[4/4] Demarrage du Frontend Vite (http://localhost:3000, mode reel)..." -ForegroundColor Green
    Write-Host "Appuyez sur Ctrl+C pour arreter proprement toute la pile." -ForegroundColor DarkGray
    npm run dev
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
