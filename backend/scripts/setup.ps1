# .SYNOPSIS
#     Local development setup script for the News Pipeline (Windows).
#     Replaces Docker - guides through native PostgreSQL + Redis setup.
#
# .DESCRIPTION
#     This script:
#     1. Creates a Python virtual environment
#     2. Installs Python dependencies
#     3. Checks for PostgreSQL and helps configure it
#     4. Checks for Redis (optional) or confirms in-memory mode
#     5. Copies .env.example to .env if needed
#     6. Runs database migrations
#     7. Starts the development server

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = $ProjectRoot

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  News Pipeline - Local Development Setup (Windows)" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

# -- Step 1: Python Virtual Environment -------------------
Write-Host "[1/6] Setting up Python virtual environment..." -ForegroundColor Yellow

$VenvPath = Join-Path $BackendDir "venv"
if (-not (Test-Path $VenvPath)) {
    Write-Host "  Creating venv at: $VenvPath"
    python -m venv $VenvPath
} else {
    Write-Host "  venv already exists" -ForegroundColor Green
}

$ActivateScript = Join-Path $VenvPath "Scripts\Activate.ps1"
Write-Host "  Activating venv..."
. $ActivateScript

# -- Step 2: Install Dependencies ------------------------
Write-Host ""
Write-Host "[2/6] Installing Python dependencies..." -ForegroundColor Yellow
pip install -r (Join-Path $BackendDir "requirements.txt")
Write-Host "  Dependencies installed" -ForegroundColor Green

# -- Step 3: Environment File ----------------------------
Write-Host ""
Write-Host "[3/6] Checking environment file..." -ForegroundColor Yellow

$EnvFile = Join-Path $BackendDir ".env"
$EnvExample = Join-Path $BackendDir ".env.example"

if (-not (Test-Path $EnvFile)) {
    Copy-Item $EnvExample $EnvFile
    Write-Host "  Created .env from .env.example" -ForegroundColor Green
    Write-Host ""
    Write-Host "  +--------------------------------------------------+" -ForegroundColor Magenta
    Write-Host "  |  IMPORTANT: Edit backend/.env and set:          |" -ForegroundColor Magenta
    Write-Host "  |  GROQ_API_KEY=gsk_your_key_here                 |" -ForegroundColor Magenta
    Write-Host "  |                                                  |" -ForegroundColor Magenta
    Write-Host "  |  Get a free key at: https://console.groq.com    |" -ForegroundColor Magenta
    Write-Host "  +--------------------------------------------------+" -ForegroundColor Magenta
} else {
    Write-Host "  .env already exists" -ForegroundColor Green
}

# -- Step 4: Check PostgreSQL ----------------------------
Write-Host ""
Write-Host "[4/6] Checking PostgreSQL..." -ForegroundColor Yellow

$PgAvailable = $false
try {
    $pgVersion = & psql --version 2>$null
    if ($pgVersion) {
        Write-Host "  PostgreSQL found: $pgVersion" -ForegroundColor Green
        $PgAvailable = $true
    }
} catch {}

if (-not $PgAvailable) {
    Write-Host "  PostgreSQL not found in PATH" -ForegroundColor Red
    Write-Host ""
    Write-Host "  To install PostgreSQL on Windows:" -ForegroundColor White
    Write-Host "    1. Download from: https://www.postgresql.org/download/windows/" -ForegroundColor Gray
    Write-Host "    2. Run the installer (include pgAdmin and command-line tools)" -ForegroundColor Gray
    Write-Host "    3. After install, run these commands in psql:" -ForegroundColor Gray
    Write-Host '       CREATE USER pipeline WITH PASSWORD '"'"'pipeline_secret'"'"';' -ForegroundColor DarkGray
    Write-Host '       CREATE DATABASE pipeline_db OWNER pipeline;' -ForegroundColor DarkGray
    Write-Host '       \c pipeline_db' -ForegroundColor DarkGray
    Write-Host '       CREATE EXTENSION vector;' -ForegroundColor DarkGray
    Write-Host ""
    Write-Host "    Or install via winget:" -ForegroundColor Gray
    Write-Host "       winget install PostgreSQL.PostgreSQL.16" -ForegroundColor DarkGray
    Write-Host ""
} else {
    Write-Host "  To set up the database, run in psql:" -ForegroundColor White
    Write-Host '    CREATE USER pipeline WITH PASSWORD '"'"'pipeline_secret'"'"';' -ForegroundColor DarkGray
    Write-Host '    CREATE DATABASE pipeline_db OWNER pipeline;' -ForegroundColor DarkGray
    Write-Host '    \c pipeline_db' -ForegroundColor DarkGray
    Write-Host '    CREATE EXTENSION vector;' -ForegroundColor DarkGray
}

# -- Step 5: Check Redis (Optional) ----------------------
Write-Host ""
Write-Host "[5/6] Checking Redis (optional)..." -ForegroundColor Yellow

$RedisAvailable = $false
try {
    $redisVersion = & redis-cli --version 2>$null
    if ($redisVersion) {
        Write-Host "  Redis found: $redisVersion" -ForegroundColor Green
        $RedisAvailable = $true
    }
} catch {}

if (-not $RedisAvailable) {
    Write-Host "  Redis not found - using in-memory mode (USE_REDIS=false)" -ForegroundColor Yellow
    Write-Host ""
    Write-Host "  This is fine for development. For production Redis:" -ForegroundColor Gray
    Write-Host "    Option 1: Install Memurai (Redis-compatible for Windows)" -ForegroundColor Gray
    Write-Host "              https://www.memurai.com/get-memurai" -ForegroundColor DarkGray
    Write-Host "    Option 2: Use Redis via WSL2" -ForegroundColor Gray
    Write-Host "              wsl --install && wsl sudo apt install redis-server" -ForegroundColor DarkGray
    Write-Host ""
}

# -- Step 6: Run Migrations ------------------------------
Write-Host ""
Write-Host "[6/6] Database migrations..." -ForegroundColor Yellow

if ($PgAvailable) {
    Write-Host "  Attempting to run migrations..."
    try {
        python -m scripts.run_migration
        Write-Host "  Migrations applied" -ForegroundColor Green
    } catch {
        Write-Host "  Migration failed (set up PostgreSQL first): $_" -ForegroundColor Yellow
    }
} else {
    Write-Host "  Skipping (PostgreSQL not available)" -ForegroundColor Yellow
}

# -- Summary ---------------------------------------------
Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  Setup Complete!" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "  To start the backend server:" -ForegroundColor White
Write-Host "    cd backend" -ForegroundColor Gray
# Note: we use standard backslash for paths on Windows
Write-Host "    .\venv\Scripts\Activate.ps1" -ForegroundColor Gray
Write-Host "    uvicorn app.main:app --reload --host 0.0.0.0 --port 8000" -ForegroundColor Gray
Write-Host ""
Write-Host "  To start the frontend:" -ForegroundColor White
Write-Host "    cd frontend" -ForegroundColor Gray
Write-Host "    npm install" -ForegroundColor Gray
Write-Host "    npm run dev" -ForegroundColor Gray
Write-Host ""
Write-Host "  API Docs:  http://localhost:8000/docs" -ForegroundColor Green
Write-Host "  Frontend:  http://localhost:3000" -ForegroundColor Green
Write-Host ""
