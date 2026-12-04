# Gridly4 — Implemented Features

Status legend: **Fully implemented** · **Partially implemented** · **Simulated** · **Configured but not
connected** · **Not implemented**. "Fully implemented" means the feature works end-to-end in this codebase
and is covered by automated tests (named where useful). This file reflects the verified state on
2026-12-02 (see DEVELOPMENT.md §7).

## 1. Product overview
Gridly4 is a community energy management platform with community-to-community P2P trading coordination at
its centre. The community (residential society, campus, commercial park…) is the unit of management and
trading. Gridly4 records energy information, matches, agreed terms and verification/settlement records. It
**does not** deliver electricity, operate the grid or move money.

## 2. User roles — Fully implemented
| Role | Scope | Can |
|---|---|---|
| Platform administrator | global | everything, all communities, Administration area |
| Community administrator | per community | settings, members/roles, assets, CSV import, simulated data, trading |
| Energy manager | per community | publish offers/requirements, propose/accept/progress trades, import CSV |
| Community member | per community | view data, run forecasts, use assistant |
| Read-only viewer | per community | view data only |
Enforced server-side (`core/deps.py`); tested in `test_auth_rbac.py` and the e2e viewer test.

## 3. Authentication — Fully implemented
Registration with validation (8+ chars, letters and digits), bcrypt hashing, login, JWT bearer tokens
(12 h default), `/auth/me`, logout (audited; client discards token), auth rate limiting (20/min/IP),
deactivated accounts blocked, failed logins audited.
*Not implemented*: password reset, email verification, refresh tokens / server-side revocation.

## 4. Community management — Fully implemented
Create (creator becomes admin; optional battery; optional 120 days of simulated data), edit settings
(tariffs, grid zone, units, solar, emission factor, matching preferences), members (add registered user
by email, change role, remove; last admin protected), buildings, solar systems, batteries, meters, data
coverage, energy history with hourly/daily/weekly/monthly views and date ranges, public directory (profile
info only for non-members), comparison of up to 6 communities (energy availability, demand, solar,
battery, history chart, savings, carbon, trading activity).

## 5. Community-to-community marketplace — Fully implemented
* Offers (surplus) and requirements: quantity, price / max price, minimum price, time window, renewable
  flag/requirement, notes, draft or open; validation server- and client-side; cancel; publish drafts;
  automatic closing when the window ends.
* Filters: status, own communities, minimum kWh, maximum price, renewable, community search.
* Market summary: open supply/demand, average ask/max bid, trades by status, volume by delivery day.
* Proposals: from an offer or a match; proposer's side counts as accepted; counterparty accepts/rejects;
  proposer can withdraw.
* Trade lifecycle: accepted → awaiting verification → verified/failed → settlement pending → settled;
  cancellation (restores listing quantities). Every transition creates a status event, audit entry,
  notifications and a ledger record. Quantity checks use row locks.
* Trade detail with terms hash, timeline, verification evidence, settlement and ledger entries.
Tests: `test_workflows.py`, e2e "full trade workflow".

## 6. AI matching — Fully implemented (rule-based, explainable)
Deterministic weighted scoring (quantity 25 %, time 25 %, price 20 %, location/network 15 %, reliability
10 %, preferences 5 %) with hard constraints and per-factor explanations, matched kWh, proposed price,
time overlap, distance, buyer/seller benefit vs tariffs, limitations. Reliability uses only non-simulated
verified history. Ineligible pairs can be shown with their blocking reason. **Not ML** — labelled as such.

## 7. Energy forecasting — Fully implemented (on simulated or imported data)
Hourly demand and solar forecasts, horizon 1–168 h; candidates seasonal-naive daily/weekly and
scikit-learn Random Forest / Gradient Boosting; hold-out evaluation (MAE, RMSE, MAPE) and selection;
empirical ~80 % interval; actual vs forecast chart; hold-out actual vs predicted chart; surplus/deficit,
peak hours and battery requirement from demand+solar; model name/version and generation time stored;
evaluation history. On demo communities forecasts are trained on simulated data and are labelled.

## 8. Dynamic pricing — Fully implemented (rule-based)
Suggested price = midpoint(export, retail tariff) × time-of-day × supply/demand × battery, clamped to
floor/cap, with step-by-step explanation and disclaimer ("not a regulated tariff"). Per-community
configuration in Settings; used in the publish-offer dialog.

## 9. Financial analytics — Fully implemented (estimates)
KPIs with formula, inputs and nature (actual/estimated/simulated): baseline cost, grid expenditure, trade
expenditure, trade revenue, export credit, net cost, savings vs baseline, cost per kWh; series by
day/week/month; 30-day projection (trailing average, method shown); assumptions list; trades in period.
Filters: date range presets/custom, granularity, series toggles. No actual payments exist, so nothing is
labelled "actual".

## 10. Battery management — Simulated
Capacity, power limits, efficiency, min SoC, current SoC, usable energy, charge/discharge history chart,
observed efficiency, cycles, recommended charge/discharge windows from forecasts (greedy rules, peak hours
first). Battery behaviour comes from a dispatch model; **no hardware is connected or controlled**.

## 11. Carbon intelligence — Fully implemented (unverified estimates)
Avoided CO₂ = solar generation × configurable emission factor (community → regional table → default),
renewable utilisation, solar coverage, energy shared via trades (not double counted), trend + cumulative
chart, community comparison, persisted snapshots, assumptions. Never presented as certified credits.

## 12. AI assistant — Fully implemented (deterministic) · LLM phrasing Configured but not connected
Answers surplus communities, trade matches, peak demand, savings, battery storage, tomorrow's deficit and
carbon questions by calling real services; shows intent, engine, sources and raw data. Optional Anthropic
phrasing is used only when `ANTHROPIC_API_KEY` is set **and** the integration test passed; untested here.

## 13. Blockchain — Fully implemented (simulated & local chain) · Sepolia Partially implemented
Solidity `EnergyTradeRegistry` (registrar role, state machine, events, no personal data), Hardhat
compile/deploy/tests, Web3.py service (submission, receipts, pending → refresh, revert → failed, event
reading with DB cross-check), Blockchain Ledger page, explorer links for Sepolia.
* `simulated`: DB records only, no hashes (DB constraint) — default.
* `local`: verified with 3 backend on-chain tests and a 26-transaction seed run.
* `sepolia`: same code path, **not tested** (needs RPC + funded test key).

## 14. External integrations
| Integration | Status |
|---|---|
| Simulated smart meters / inverters / battery / settlement | **Simulated** |
| CSV energy import | **Fully implemented** (becomes "connected" only after a successful import) |
| REST smart-meter API | **Configured but not connected** until env vars set and test passes; connection test only, **no ingestion mapping** |
| MQTT meters | Connection/handshake test only (`paho-mqtt` optional); **no ingestion** |
| REST inverter API | Connection test only; **no ingestion** |
| Open-Meteo weather | Test + display after success; not a forecast feature |
| Stripe | Authentication test only; **payments not implemented** |
| Anthropic LLM | Optional assistant phrasing |
Integration page shows provider, category, status, demo/live, configuration, missing credentials, last
test/sync, last error, docs and a test button (admins). Tested in `test_integrations_csv.py`.

## 15. Admin features — Fully implemented
System analytics (users, communities, listings, trades, chain status, logins, daily activity), user
management (activate/deactivate, grant/revoke platform admin, self-protection), audit log with filter and
paging, model performance (all forecast evaluations), error monitoring (server errors with reference IDs,
failed chain transactions, integration errors), link to integration health. Marketplace oversight: admins
see all communities' trades/proposals.

## 16. Notifications — Fully implemented (in-app)
Created for proposals, acceptances/rejections and every trade transition for the involved communities'
managers; bell with unread count (30 s polling), mark one/all read, deep links. *Not implemented*: email/SMS/push.

## 17. Security — Fully implemented (with listed gaps)
bcrypt, JWT, RBAC on every endpoint, Pydantic validation, SQLAlchemy parameterised queries, CORS
allow-list, auth rate limiting, audit log, secrets only from env, production refuses default JWT secret,
no personal data on-chain, global error handler that hides internals behind reference IDs, uploads capped
at 15 MB. Gaps listed in DEVELOPMENT.md §6.

## 18. API capabilities — Fully implemented
73 REST endpoints under `/api` (listed in `documentation/API.md`); interactive OpenAPI docs at
`http://localhost:8000/docs`.

## 19. Database capabilities — Fully implemented
PostgreSQL, 29 tables, FKs, check constraints, indexes, Alembic migration, demo seed (`python -m app.seed
[--reset] [--no-demo]`), see `database/README.md`.

## 20. Testing — Fully implemented
pytest (42 + 3 on-chain), Hardhat (5), Vitest (16), Playwright e2e (7). Commands in README and
`tests/README.md`.

## 21. Deployment — Partially implemented
Local development fully documented and verified. `docker-compose.yml` + Dockerfiles provided but untested.
No hosted deployment.

## 22. Demo Mode limitations
* Six fictional "(Demo)" communities, all energy readings **simulated** (deterministic generator).
* Demo offers/requirements are sized from each community's own forecasts; historical trades from its
  simulated actuals — but all of it is demonstration data.
* Demo trades are simulated: verification and settlement are labelled simulations; no electricity or money
  moved.
* Forecast accuracy on demo communities describes simulated data only.

## 23. Live integration requirements
* Real meter data: CSV export from your meters (works today), or credentials/endpoint for a REST/MQTT
  source **plus** a vendor-specific ingestion mapping (to be built).
* Blockchain on Sepolia: RPC URL, funded Sepolia key, `npm run deploy:sepolia`, env vars.
* Payments: a payment provider account and an implemented payment flow (not yet built).
* Weather: `WEATHER_PROVIDER=open-meteo` and outbound internet.
* LLM phrasing: `ANTHROPIC_API_KEY`.
* Physical trading: distribution utility/regulator approval, open-access/wheeling arrangements,
  settlement-grade metering and authorised partners.

## 24. Future roadmap
Meter/inverter ingestion pipelines; weather features in solar forecasts; background chain event listener;
payment integration; password reset/email verification and refresh tokens; optimisation-based
multi-party matching; scheduled forecast retraining and model registry; WebSocket updates; multi-timezone
grid; regulator-specific tariff/wheeling models; carbon verification workflow.
