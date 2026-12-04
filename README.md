# Gridly4

**AI-powered community energy management, with community-to-community P2P energy trading at its centre.**

Residential societies, campuses and commercial parks forecast their demand and solar generation, publish
surplus or requirements, get explainable matches with other communities, agree trades, and keep a
verifiable record of every trade event. Gridly4 coordinates information, matching and commercial
records — it does **not** physically deliver electricity, operate the grid or move money. Simulated data,
integrations and settlements are always labelled as such.

* What exists and what is simulated: **[FEATURES.md](FEATURES.md)**
* How it was built, problems hit, test results: **[DEVELOPMENT.md](DEVELOPMENT.md)**
* Architecture, API, blockchain and database docs: [`documentation/`](documentation/), [`database/README.md`](database/README.md)

## Stack

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript 7, Vite 8, Tailwind CSS 3, shadcn-style components, Framer Motion, Recharts, lucide-react, React Router 6, TanStack Query 5 |
| Backend | Python 3.13, FastAPI, Pydantic 2, SQLAlchemy 2, Alembic, JWT (PyJWT) + bcrypt, slowapi |
| Database | PostgreSQL 16 |
| AI / ML | pandas, NumPy, scikit-learn (Random Forest, Gradient Boosting) + seasonal baselines |
| Blockchain | Solidity 0.8.24, Hardhat 2, ethers v6 (tests), Web3.py 8 (backend), Sepolia-ready |
| Integrations | Adapter architecture: simulated, CSV, REST, MQTT, Open-Meteo, Stripe, Anthropic |
| Testing | pytest, Hardhat/Mocha, Vitest + React Testing Library, Playwright |

## Repository layout

```
Gridly4/
├── backend/            FastAPI app (app/api, app/services, app/models, app/core), Alembic, tests
├── ai_engine/          forecasting, matching, pricing, battery – pure Python, no DB
├── integrations/       adapters, demo-data simulator, CSV import, hourly time grid
├── blockchain/         EnergyTradeRegistry.sol, Hardhat config/tests, deploy + ABI export scripts
├── frontend/           React app (src/), unit tests (src/test), Playwright e2e (e2e/)
├── database/           schema documentation (ERD)
├── documentation/      architecture, API, blockchain guides
├── scripts/            setup and test runners (PowerShell + bash)
├── tests/              index of all test suites
├── DEVELOPMENT.md  FEATURES.md  README.md  .env.example  docker-compose.yml
```

## Prerequisites

* **Python 3.12+** (3.13 verified) · **Node.js 20+** (22 verified) · **PostgreSQL 16**
* Git, and on Windows: PowerShell 5+ (or Windows Terminal)

## Local setup (Windows / PowerShell)

### 1. Database

Install PostgreSQL 16, then in a terminal (adjust the path to your PostgreSQL `bin` folder if `psql` is
not on PATH):

```powershell
psql -U postgres -c "CREATE USER gridly WITH PASSWORD 'gridly' CREATEDB;"
psql -U postgres -c "CREATE DATABASE gridly4 OWNER gridly;"
psql -U postgres -c "CREATE DATABASE gridly4_test OWNER gridly;"
```

### 2. Configuration

```powershell
Copy-Item .env.example .env
# edit .env: set JWT_SECRET to a long random string; DATABASE_URL if your credentials differ
```

### 3. Install, migrate, seed (one command)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

Or step by step:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements-dev.txt
.\.venv\Scripts\alembic upgrade head
.\.venv\Scripts\python -m app.seed          # add --reset to wipe and re-seed (development only)
cd ..\frontend;   npm install
cd ..\blockchain; npm install; npm run compile
```

### 4. Run

```powershell
# terminal 1 – API on http://localhost:8000  (OpenAPI docs: http://localhost:8000/docs)
cd backend; .\.venv\Scripts\uvicorn app.main:app --reload --port 8000

# terminal 2 – web app on http://localhost:5173 (proxies /api to :8000)
cd frontend; npm run dev
```

macOS/Linux: `bash scripts/setup.sh`, then `backend/.venv/bin/uvicorn …` and `npm run dev`.

### Demo accounts (fictional; all data simulated) — password `Demo@1234`

| Email | Role |
|---|---|
| `admin@demo.example.com` | Platform administrator |
| `manager.lakeside@demo.example.com` | Admin of Lakeside Business Park (a buyer) |
| `manager.greenfield@demo.example.com` | Admin of Greenfield Institute Campus (a seller) |
| `manager.riverbend@demo.example.com` | Admin of Riverbend Apartments (has a pending proposal) |
| `manager.sunrise@demo.example.com`, `manager.hilltop@…`, `manager.metro@…` | Other community admins |
| `member.sunrise@demo.example.com` | Member of Sunrise Residency |
| `viewer@demo.example.com` | Read-only viewer (Sunrise, Lakeside) |

Demo listings are dated relative to the seed time; re-run `python -m app.seed --reset` to refresh them.
Set `DEMO_MODE=false` to start with an empty platform.

## Tests

```powershell
cd backend;    .\.venv\Scripts\pytest                 # 42 tests (+3 on-chain tests, skipped without a node)
cd blockchain; npx hardhat test                       # 5 contract tests
cd frontend;   npm test                               # 16 unit tests (Vitest)
cd frontend;   npm run build                          # typecheck + production build
cd frontend;   npx playwright install chromium; npx playwright test   # 7 e2e tests; API + dev server running, fresh seed
```
`scripts\run-tests.ps1` / `scripts/run-tests.sh` run the non-e2e suites (`RUN_E2E=1` adds e2e). To use an
installed Chrome for e2e: `$env:PW_CHROME_PATH="C:\Program Files\Google\Chrome\Application\chrome.exe"`.

On-chain tests (real local chain):
```powershell
cd blockchain; npx hardhat node                       # terminal A (prints test accounts + keys)
cd blockchain; npm run deploy:local                   # terminal B → prints the contract address
cd backend
$env:TEST_BLOCKCHAIN_MODE="local"; $env:BLOCKCHAIN_RPC_URL="http://127.0.0.1:8545"
$env:BLOCKCHAIN_PRIVATE_KEY="<Account #0 key printed by hardhat node>"; $env:BLOCKCHAIN_CONTRACT_ADDRESS="<address>"
.\.venv\Scripts\pytest tests\test_blockchain_local.py
```

## Environment variables

All variables are documented in [`.env.example`](.env.example). Key ones:

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | SQLAlchemy URL (`postgresql+psycopg://…`) |
| `JWT_SECRET` | Token signing secret (≥ 32 chars required in production) |
| `DEMO_MODE` | Seed simulated demo communities |
| `BLOCKCHAIN_MODE` | `simulated` (default) · `local` · `sepolia` |
| `BLOCKCHAIN_RPC_URL`, `BLOCKCHAIN_PRIVATE_KEY`, `BLOCKCHAIN_CONTRACT_ADDRESS` | Chain connection (test networks only) |
| `HARDHAT_USE_LOCAL_SOLCJS` | `1` = compile with the solc npm package if the compiler download is blocked |
| `ANTHROPIC_API_KEY` | Optional assistant phrasing |
| `WEATHER_PROVIDER`, `STRIPE_SECRET_KEY`, `SMART_METER_REST_*`, `MQTT_*`, `INVERTER_REST_*` | Optional integrations |

## Enabling the real blockchain

See [`documentation/BLOCKCHAIN.md`](documentation/BLOCKCHAIN.md). In short: start `npx hardhat node`,
`npm run deploy:local`, set `BLOCKCHAIN_MODE=local` and the three `BLOCKCHAIN_*` variables, restart the
API. For Sepolia, use your RPC provider URL and a funded **test** key, `npm run deploy:sepolia`.

## Deployment

* Local development as above (verified).
* `docker compose up --build` (PostgreSQL + API + nginx-served frontend; `--profile chain` adds a
  Hardhat node). **Not verified** — see DEVELOPMENT.md §6.
* Production checklist: strong `JWT_SECRET`, `ENVIRONMENT=production`, `DEMO_MODE=false`, real CORS
  origins, TLS-terminating proxy, managed PostgreSQL with backups, `alembic upgrade head` on deploy,
  never a mainnet private key in env.

## What needs external credentials, hardware or approval

Real meter/inverter data feeds (or CSV exports), a Sepolia RPC + funded test key, a payment provider plus a
payment flow (not built), optional weather/LLM keys, and — for any physical P2P trading — the distribution
utility's and regulator's framework, wheeling/open-access arrangements, settlement-grade metering and
authorised partners.
