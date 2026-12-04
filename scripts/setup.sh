#!/usr/bin/env bash
# Gridly4 one-time setup (macOS/Linux). Run from the repository root: bash scripts/setup.sh
set -euo pipefail
[ -f .env ] || { cp .env.example .env; echo "Created .env – edit JWT_SECRET and DATABASE_URL."; }
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements-dev.txt
(cd backend && .venv/bin/alembic upgrade head && .venv/bin/python -m app.seed)
(cd frontend && npm install)
(cd blockchain && npm install && npm run compile)
echo "API:  cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000"
echo "Web:  cd frontend && npm run dev   ->  http://localhost:5173"
