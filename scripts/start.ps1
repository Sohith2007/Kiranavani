param([int]$Port = 8000)
$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$PythonPath = Join-Path $ProjectRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $PythonPath)) { throw 'Run python -m venv .venv and install backend/requirements.txt first. See README.md.' }
if (-not (Test-Path -LiteralPath (Join-Path $ProjectRoot 'frontend/dist/index.html'))) { throw 'Build the frontend first: cd frontend; npm ci; npm run build' }
Push-Location (Join-Path $ProjectRoot 'backend')
try { & $PythonPath -m uvicorn app.main:app --host 127.0.0.1 --port $Port } finally { Pop-Location }
