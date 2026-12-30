<#
.SYNOPSIS
    Lance la pile locale complète RAGTIME (FastAPI :8000 + Worker ARQ + Frontend Vite :3000).
.DESCRIPTION
    Conforme à US-DEVOPS-11 (Clôture Jalon 4) :
    1. Vérifie PostgreSQL (5432), Redis (6379) et Ollama (11434)
    2. Applique les migrations Alembic (alembic upgrade head)
    3. Démarre Uvicorn FastAPI (port 8000) et le Worker ARQ (ingestion asynchrone)
    4. Démarre Vite (port 3000) avec proxy /api -> http://localhost:8000
#>

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

Write-Host "================================================================================" -ForegroundColor Cyan
Write-Host "  RAGTIME — DÉMARRAGE LOCAL FULL-STACK (API + ARQ WORKER + FRONTEND)" -ForegroundColor Cyan
Write-Host "================================================================================" -ForegroundColor Cyan

python scripts/verify_backend_readiness.py
if ($LASTEXITCODE -ne 0) {
    Write-Error "L'infrastructure socle (PostgreSQL, Redis ou Ollama) n'est pas prête."
    exit 1
}

$env:PYTHONPATH = Join-Path $RepoRoot "backend"

Write-Host "`n[1/4] Vérification des migrations Alembic..." -ForegroundColor Yellow
alembic upgrade head
if ($LASTEXITCODE -ne 0) {
    Write-Error "Échec lors de la migration Alembic."
    exit 1
}

$ApiProc = $null
$WorkerProc = $null

try {
    Write-Host "[2/4] Démarrage du backend FastAPI (http://localhost:8000)..." -ForegroundColor Yellow
    $ApiProc = Start-Process -FilePath "uvicorn" `
        -ArgumentList "app.main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8000" `
        -WorkingDirectory $RepoRoot `
        -PassThru -NoNewWindow

    Write-Host "[3/4] Démarrage du Worker ARQ (ingestion asynchrone Redis -> pgvector)..." -ForegroundColor Yellow
    $WorkerProc = Start-Process -FilePath "arq" `
        -ArgumentList "app.core.worker.WorkerSettings" `
        -WorkingDirectory $RepoRoot `
        -PassThru -NoNewWindow

    Start-Sleep -Seconds 2
    if ($ApiProc.HasExited) {
        throw "Le serveur FastAPI s'est arrêté prématurément."
    }

    Write-Host "[4/4] Démarrage du Frontend Vite (http://localhost:3000, mode réel)..." -ForegroundColor Green
    Write-Host "Appuyez sur Ctrl+C pour arrêter proprement toute la pile." -ForegroundColor DarkGray
    npm run dev
}
finally {
    Write-Host "`nArrêt des processus backend RAGTIME..." -ForegroundColor Yellow
    if ($WorkerProc -and -not $WorkerProc.HasExited) {
        Stop-Process -Id $WorkerProc.Id -Force -ErrorAction SilentlyContinue
    }
    if ($ApiProc -and -not $ApiProc.HasExited) {
        Stop-Process -Id $ApiProc.Id -Force -ErrorAction SilentlyContinue
    }
    Write-Host "Pile locale arrêtée." -ForegroundColor Green
}
