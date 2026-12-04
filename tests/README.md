# Gridly4 test suites

| Suite | Location | Command |
|---|---|---|
| Backend unit + API + workflow tests (pytest, real PostgreSQL) | `backend/tests/` | `cd backend && pytest` |
| On-chain integration tests (local Hardhat node) | `backend/tests/test_blockchain_local.py` | see file docstring (`TEST_BLOCKCHAIN_MODE=local …`) |
| Smart contract tests (Hardhat/Mocha/Chai) | `blockchain/test/` | `cd blockchain && npx hardhat test` |
| Frontend unit tests (Vitest + React Testing Library) | `frontend/src/test/` | `cd frontend && npm test` |
| End-to-end browser tests (Playwright) | `frontend/e2e/` | `cd frontend && npx playwright test` (API + dev server running, freshly seeded DB) |

The e2e suite lives inside `frontend/` because Playwright resolves `@playwright/test` from the
nearest `node_modules`. `scripts/run-tests.sh` / `scripts/run-tests.ps1` run everything.
