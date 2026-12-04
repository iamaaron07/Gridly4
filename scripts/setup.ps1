# Gridly4 one-time setup for Windows PowerShell. Run from the repository root:
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
# Prerequisites: Python 3.12+ (3.13 verified), Node.js 20+ (22 verified), PostgreSQL 16 running,
# with a role/database created (see README "Database").
$ErrorActionPreference = "Stop"
if (-not (Test-Path .env)) { Copy-Item .env.example .env; Write-Host "Created .env from .env.example - edit JWT_SECRET and DATABASE_URL." }

Write-Host "== Backend (virtualenv + dependencies)"
python -m venv backend\.venv
& backend\.venv\Scripts\python.exe -m pip install --upgrade pip
& backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt

Write-Host "== Database migrations + demo seed"
Push-Location backend
& .\.venv\Scripts\alembic.exe upgrade head
& .\.venv\Scripts\python.exe -m app.seed
Pop-Location

Write-Host "== Frontend"
Push-Location frontend; npm install; Pop-Location

Write-Host "== Smart contract"
Push-Location blockchain; npm install; npm run compile; Pop-Location

Write-Host "Done. Start the API:  cd backend; .\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000"
Write-Host "Start the web app:     cd frontend; npm run dev   ->  http://localhost:5173"
