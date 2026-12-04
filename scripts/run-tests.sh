#!/usr/bin/env bash
# Runs every automated suite. Requires PostgreSQL with database gridly4_test (owner gridly).
# E2E tests additionally need the API (seeded) and `npm run dev` running.
set -uo pipefail
PY=${PY:-python3}
echo "== Backend (pytest)";            (cd backend && $PY -m pytest)
echo "== Smart contract (hardhat)";     (cd blockchain && npx hardhat test)
echo "== Frontend unit (vitest)";       (cd frontend && npx vitest run)
echo "== Frontend typecheck + build";   (cd frontend && npm run build)
if [ "${RUN_E2E:-0}" = "1" ]; then echo "== E2E (playwright)"; (cd frontend && npx playwright test); fi
