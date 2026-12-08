# ⚡ Gridly4 — AI-Powered Community Energy Management & P2P Trading

<p align="center">
  <strong>Connecting energy communities. Optimising consumption. Building a smarter energy ecosystem.</strong>
</p>

Gridly4 is an AI-powered community energy management platform designed to connect residential societies, university campuses, commercial buildings and other energy communities through intelligent energy forecasting, community-to-community peer-to-peer (P2P) trading and transparent transaction records.

The platform enables communities to identify energy surpluses and shortages, discover compatible trading partners, generate explainable energy matches, estimate financial savings and monitor their environmental impact.

**Gridly4 puts communities at the centre of the energy marketplace.**

> **Important:** Gridly4 coordinates energy information, matching and commercial transaction records. It does not physically deliver electricity, operate the electricity grid or independently process real-world energy settlements. Demo data and simulated integrations are explicitly identified.

---

## 🌱 The Problem

Energy communities often face challenges such as:

- Inefficient utilisation of locally generated renewable energy.
- Limited visibility into future electricity demand.
- Difficulty identifying energy surpluses and shortages.
- Rising electricity procurement costs.
- Limited coordination between energy-producing and energy-consuming communities.
- Lack of transparent and accessible energy performance analytics.

Gridly4 aims to address these challenges through an integrated platform combining AI-driven energy intelligence, community-level trading workflows and verifiable transaction records.

## 💡 What Gridly4 Offers

### 1. Community-to-Community Energy Marketplace

A marketplace designed around communities rather than individual households.

- Create and manage energy communities.
- Publish surplus energy offers.
- Submit energy requirements.
- Discover compatible communities.
- Compare energy availability and proposed prices.
- Generate explainable AI-powered matches.
- Create, accept and manage trade proposals.
- Track the complete trade lifecycle.

### 2. AI-Powered Energy Forecasting

Analyse historical energy data to estimate future generation and consumption.

- Electricity demand forecasting.
- Solar generation forecasting.
- Energy surplus and deficit prediction.
- Peak demand identification.
- Actual versus predicted energy comparisons.
- Forecast evaluation using MAE and RMSE where sufficient test data exists.

### 3. Intelligent Energy Matching

Gridly4 uses an explainable matching engine to identify potential community trading partners.

Matching considers factors such as:

- Available energy surplus.
- Required energy quantity.
- Time-window compatibility.
- Proposed energy prices.
- Community preferences.
- Configured trading constraints.

Matches include a score and explanation so communities can understand why an opportunity was recommended.

### 4. Financial Analytics

Understand the financial impact of energy management decisions.

- Estimated electricity expenditure.
- Energy procurement costs.
- Energy sales revenue.
- Estimated savings.
- Cost-per-kWh analysis.
- Monthly financial trends.
- Projected energy expenditure.

Financial estimates are distinguished from actual recorded transactions.

### 5. Battery Management

Monitor battery information and explore energy optimisation opportunities.

- Battery capacity and state of charge.
- Charge and discharge history.
- Available stored energy.
- Suggested charging windows.
- Suggested discharge windows.
- Peak-demand management recommendations.

### 6. Carbon Intelligence

Understand the estimated environmental impact of renewable energy utilisation.

- Estimated emissions avoided.
- Renewable energy utilisation.
- Community-level carbon impact.
- Historical carbon reduction trends.

Calculations use configurable emission factors and are estimates, not certified carbon credits.

### 7. Blockchain-Based Transaction Registry

Gridly4 incorporates an Ethereum-compatible blockchain architecture for recording important energy trade events.

- Smart-contract-based trade registration.
- Trade identifiers and agreed transaction terms.
- Verifiable transaction references.
- Transaction event monitoring.
- Blockchain transaction history.
- Simulated, local blockchain and Sepolia testnet modes.

Blockchain is used as a transparency and audit layer, while PostgreSQL remains the primary application database.

### 8. AI Energy Assistant

An application assistant designed to help communities understand their energy data and recommendations.

Example questions:

- Which communities currently have an energy surplus?
- When is our expected peak demand?
- How much could our community save?
- What is our predicted energy deficit?
- Which communities are suitable trading partners?

The assistant can provide deterministic insights without requiring an external LLM API key.

### 9. Integration Management

A modular architecture designed to support external energy and service providers.

Potential integration categories include:

- Smart meters.
- Solar inverters.
- MQTT-based IoT devices.
- REST APIs.
- CSV energy data imports.
- Weather data.
- Payment services.
- External AI services.

Integration states distinguish simulated data, configured-but-not-connected services and verified connections.

---

## 🏗️ System Architecture

Gridly4 follows a modular architecture separating the frontend, backend, AI engine, database, blockchain and external integrations.

```text
                  GRIDLY4 PLATFORM
                         |
          +--------------+--------------+
          |                             |
     React Frontend                API Layer
          |                             |
          |                          FastAPI
          |                             |
          +--------------+--------------+
                         |
             +-----------+-----------+
             |           |           |
          AI Engine   PostgreSQL  Integrations
             |           |           |
        Forecasting   Application   Smart Meters
        Matching      Records       MQTT / REST
        Pricing       Trade Data    CSV / Weather
        Optimisation
                         |
                  Blockchain Layer
                         |
                 Solidity Smart
                    Contracts
                         |
                 Ethereum-Compatible
                    Networks
```

### Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React 19, TypeScript 7, Vite 8 |
| UI and Styling | Tailwind CSS 3, shadcn-style components, Framer Motion |
| Charts | Recharts |
| Frontend Data | TanStack Query, React Router |
| Backend | Python 3.13, FastAPI, Pydantic |
| ORM and Migrations | SQLAlchemy 2, Alembic |
| Authentication | JWT, PyJWT, bcrypt |
| Database | PostgreSQL 16 |
| AI / ML | Pandas, NumPy, Scikit-learn |
| Blockchain | Solidity 0.8.24, Hardhat 2, ethers v6, Web3.py |
| IoT / Integrations | MQTT, REST adapters, CSV imports |
| Testing | Pytest, Hardhat/Mocha, Vitest, React Testing Library, Playwright |

---

## 📁 Project Structure

```text
Gridly4/
│
├── ai_engine/
│   ├── forecasting/
│   ├── matching/
│   ├── pricing/
│   └── battery/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   └── services/
│   ├── alembic/
│   └── tests/
│
├── blockchain/
│   ├── contracts/
│   ├── scripts/
│   └── test/
│
├── database/
│   └── schema documentation
│
├── documentation/
│   ├── architecture guides
│   ├── API documentation
│   └── blockchain guides
│
├── frontend/
│   ├── src/
│   ├── e2e/
│   └── tests
│
├── integrations/
│   ├── adapters/
│   ├── simulator/
│   └── data import
│
├── scripts/
│
├── tests/
│
├── DEVELOPMENT.md
├── FEATURES.md
├── README.md
├── .env.example
└── docker-compose.yml
```

---

## 🚀 Getting Started

Follow these instructions to run Gridly4 locally.

### Prerequisites

Install the following:

- Python 3.12 or later.
- Node.js 20 or later.
- PostgreSQL 16.
- Git.
- PowerShell 5+ on Windows.

### 1. Clone the repository

```bash
git clone https://github.com/iamaaron07/Gridly4.git
cd Gridly4
```

### 2. Create the PostgreSQL databases

Ensure PostgreSQL is running, then execute:

```powershell
psql -U postgres -c "CREATE USER gridly WITH PASSWORD 'gridly' CREATEDB;"
psql -U postgres -c "CREATE DATABASE gridly4 OWNER gridly;"
psql -U postgres -c "CREATE DATABASE gridly4_test OWNER gridly;"
```

If the user or databases already exist, do not recreate them.

### 3. Configure environment variables

```powershell
Copy-Item .env.example .env
```

Open `.env` and configure the required values.

At minimum, review:

- `DATABASE_URL`
- `JWT_SECRET`
- `DEMO_MODE`
- `BLOCKCHAIN_MODE`

Use a strong, randomly generated JWT secret. Never commit your `.env` file or private keys.

### 4. Install dependencies and initialise the project

Run the provided setup script:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

Alternatively, install the components separately:

**Backend**

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements-dev.txt
.\.venv\Scripts\alembic upgrade head
.\.venv\Scripts\python -m app.seed
cd ..
```

**Frontend**

```powershell
cd frontend
npm install
cd ..
```

**Blockchain**

```powershell
cd blockchain
npm install
npm run compile
cd ..
```

### 5. Start the application

Open two separate terminals.

**Terminal 1 — Backend**

```powershell
cd backend
.\.venv\Scripts\uvicorn app.main:app --reload --port 8000
```

Backend:

`http://localhost:8000`

API documentation:

`http://localhost:8000/docs`

**Terminal 2 — Frontend**

```powershell
cd frontend
npm run dev
```

Frontend:

`http://localhost:5173`

Gridly4 should now be accessible locally.

For macOS/Linux, use `bash scripts/setup.sh` and the corresponding virtual-environment executable paths.

---

## 👤 Demo Accounts

Gridly4 provides fictional demonstration accounts with simulated community and energy data.

**Demo password:** `Demo@1234`

| Account | Role |
|---|---|
| `admin@demo.example.com` | Platform Administrator |
| `manager.lakeside@demo.example.com` | Lakeside Business Park Administrator |
| `manager.greenfield@demo.example.com` | Greenfield Institute Campus Administrator |
| `manager.riverbend@demo.example.com` | Riverbend Apartments Administrator |
| `manager.sunrise@demo.example.com` | Sunrise Residency Administrator |
| `member.sunrise@demo.example.com` | Community Member |
| `viewer@demo.example.com` | Read-only Viewer |

Additional demo accounts are documented in the seed configuration.

These accounts and all associated energy records are fictional and intended for development and demonstration only. Do not use demo credentials in a production deployment.

To refresh the demonstration data:

```powershell
cd backend
.\.venv\Scripts\python -m app.seed --reset
```

To disable demo seeding, configure:

```env
DEMO_MODE=false
```

---

## ⛓️ Blockchain Development

Gridly4 supports multiple blockchain operating modes.

| Mode | Purpose |
|---|---|
| `simulated` | Demonstrate blockchain workflows without an actual chain transaction |
| `local` | Test smart contracts on a local Hardhat network |
| `sepolia` | Test deployment and interactions on Ethereum Sepolia |

### Run a local blockchain

**Terminal A**

```bash
cd blockchain
npx hardhat node
```

**Terminal B**

```bash
cd blockchain
npm run deploy:local
```

Configure the backend environment with the actual local network RPC URL, deployed contract address and a development-only test private key.

See [`documentation/BLOCKCHAIN.md`](documentation/BLOCKCHAIN.md) for detailed instructions.

Never use a real wallet's private key for development or commit private keys to GitHub.

---

## 🧪 Testing

Gridly4 includes tests across its main application components.

| Component | Test command |
|---|---|
| Backend | `cd backend && pytest` |
| Smart Contracts | `cd blockchain && npx hardhat test` |
| Frontend | `cd frontend && npm test` |
| Frontend Build | `cd frontend && npm run build` |
| End-to-End | `cd frontend && npx playwright test` |

The documented test suite includes:

- 42 backend tests.
- 5 smart-contract tests.
- 16 frontend unit tests.
- 7 Playwright end-to-end tests.

Some blockchain tests require a running local Hardhat node. End-to-end tests require the API and frontend development server to be running with freshly seeded data.

Test counts describe the current documented suite; run the commands to verify results in your own environment.

---

## 🔐 Configuration and Integrations

Important environment variables include:

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection |
| `JWT_SECRET` | Authentication token signing |
| `DEMO_MODE` | Enables demonstration data |
| `BLOCKCHAIN_MODE` | Blockchain operating mode |
| `BLOCKCHAIN_RPC_URL` | Blockchain RPC endpoint |
| `BLOCKCHAIN_PRIVATE_KEY` | Development/test wallet key |
| `BLOCKCHAIN_CONTRACT_ADDRESS` | Deployed contract address |
| `ANTHROPIC_API_KEY` | Optional AI assistant phrasing |
| `WEATHER_PROVIDER` | Optional weather provider |
| `STRIPE_SECRET_KEY` | Optional payment integration configuration |
| `SMART_METER_REST_*` | Smart meter adapter configuration |
| `MQTT_*` | MQTT integration configuration |
| `INVERTER_REST_*` | Solar inverter adapter configuration |

See [`.env.example`](.env.example) for the complete configuration reference.

---

## ⚠️ Current Limitations

Gridly4 is an evolving platform. The following distinctions are important:

- Demo energy readings are simulated unless a real data source has been configured and verified.
- Forecasting quality depends on the availability and quality of historical data.
- Community matching provides recommendations; it does not guarantee a physically feasible or authorised electricity transfer.
- Blockchain records are simulated unless an actual transaction has been submitted to the configured network and confirmed.
- Payment provider configuration does not itself mean payments are implemented or processed.
- Smart meter, inverter and battery integrations require compatible hardware, APIs and credentials.
- Actual electricity trading requires the applicable regulatory approvals, utility participation, metering and settlement arrangements.

For the verified implementation status of individual features, see [FEATURES.md](FEATURES.md).

---

## ☁️ Production Deployment (Render + Vercel + Neon)

- **Backend (Render, native Python runtime, root directory `backend/`)**: the start command must run
  migrations and the idempotent seed before the server, exactly like the Docker image does:

  ```
  alembic upgrade head && python -m app.seed && uvicorn app.main:app --host 0.0.0.0 --port $PORT
  ```

  Running only `uvicorn` leaves the database without Gridly's tables (`relation "users" does not exist`).
  `python -m app.seed` skips demo data once it exists and refuses `--reset` in production.
- **Database (Neon)**: Render's `DATABASE_URL` must use the `postgresql+psycopg://` scheme with `sslmode=require`.
  Running `alembic` locally migrates whatever `DATABASE_URL` your local `.env` points to (normally
  `localhost`), not Neon, so a local `0001 (head)` says nothing about production.
- **Frontend (Vercel, root directory `frontend/`)**: set `VITE_API_URL` to `https://<backend>/api`;
  `frontend/vercel.json` rewrites client-side routes to `index.html` so deep links and refreshes work.
  Add the Vercel URL to the backend's `CORS_ORIGINS`.

---

## 📚 Documentation

| Document | Description |
|---|---|
| [FEATURES.md](FEATURES.md) | Implemented features, partial functionality and simulated capabilities |
| [DEVELOPMENT.md](DEVELOPMENT.md) | Development history, engineering decisions, problems and resolutions |
| [documentation/](documentation/) | Architecture, API and blockchain documentation |
| [database/README.md](database/README.md) | Database schema documentation |

---

## 🛣️ Future Direction

Potential areas for further development include:

- Real smart meter and inverter integrations.
- Improved forecasting with larger real-world datasets.
- Advanced community-level energy optimisation.
- Battery storage coordination.
- Integration with authorised energy market participants.
- Verified trade settlement workflows.
- Production blockchain deployment where justified.
- Real-world pilot deployments with residential societies and commercial communities.

---

## 🤝 Contributing

Contributions, suggestions and technical feedback are welcome.

1. Fork the repository.
2. Create a feature branch.
3. Implement your changes.
4. Add or update relevant tests.
5. Update documentation.
6. Submit a pull request describing your changes.

Please avoid committing credentials, private keys or sensitive data.

---

## 👨‍💻 Project

**Gridly4 — AI-Powered Community Energy Management & P2P Trading**

Built with React, FastAPI, Python, PostgreSQL, Scikit-learn and Solidity.

GitHub: [iamaaron07/Gridly4](https://github.com/iamaaron07/Gridly4)

*Building a more intelligent, transparent and community-driven energy ecosystem.*
