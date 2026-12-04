# Gridly4 database

PostgreSQL 16. Schema defined by SQLAlchemy models in `backend/app/models/` and created by the Alembic
migration `backend/alembic/versions/0001_initial_schema.py`.

```bash
cd backend
alembic upgrade head          # create/upgrade schema
python -m app.seed            # reference data (+ demo data when DEMO_MODE=true)
python -m app.seed --reset    # TRUNCATE everything and re-seed (refused when ENVIRONMENT=production)
alembic downgrade base        # drop everything (the test suite does this each run)
```

## Entity relationships (main)

```mermaid
erDiagram
  users ||--o{ community_memberships : has
  roles ||--o{ community_memberships : grants
  roles |o--o{ users : "platform role"
  communities ||--o{ community_memberships : has
  communities ||--o{ buildings : has
  communities ||--o{ energy_meters : has
  energy_meters ||--o{ energy_readings : records
  communities ||--o{ consumption_records : "hourly"
  communities ||--o{ generation_records : "hourly"
  communities ||--o{ solar_systems : has
  communities ||--o{ batteries : has
  batteries ||--o{ battery_readings : records
  communities ||--o{ forecasts : has
  forecast_evaluations ||--o{ forecasts : evaluates
  communities ||--o{ marketplace_offers : publishes
  communities ||--o{ energy_requirements : publishes
  marketplace_offers ||--o{ trade_proposals : "proposed on"
  energy_requirements |o--o{ trade_proposals : "matched to"
  trade_proposals ||--o| trades : "becomes"
  trades ||--o{ trade_status_events : history
  trades ||--o{ trade_verifications : verified_by
  trades ||--o{ settlement_records : settled_by
  trades |o--o{ financial_records : produces
  trades |o--o{ blockchain_transactions : anchored_by
  communities |o--o| pricing_configurations : configures
  communities ||--o{ carbon_calculations : snapshots
  users ||--o{ notifications : receives
  users |o--o{ audit_logs : performs
```

Standalone: `emission_factors`, `integration_configs`.

## Integrity rules worth knowing
* Status columns are constrained to their allowed values (offers/requirements, proposals, trades,
  settlements, chain records, integrations).
* Energy and capacities are non-negative; `remaining_kwh ≤ energy_kwh`; windows must end after they start;
  a trade/proposal cannot have the same seller and buyer.
* `ck_chain_sim_no_hash`: a simulated ledger record can never contain a transaction hash or block number.
* Unique `(community_id, ts)` for hourly consumption/generation; unique `(meter_id, ts)` for raw readings;
  unique membership per user/community.
* `source` on every reading/record: `simulated`, `csv_import`, `live` or `manual`.
* Personal data (names, emails) stays in PostgreSQL; only hashes and hashed community codes go on-chain.

## Seed data
Six fictional "(Demo)" communities in Maharashtra/Karnataka with 120 days of simulated hourly data,
demo users at `@demo.example.com`, historical trades in every lifecycle state, open offers/requirements
sized from each community's forecasts, one pending proposal, forecasts with evaluations. Production
databases should be seeded with `--no-demo` (or `DEMO_MODE=false`).
