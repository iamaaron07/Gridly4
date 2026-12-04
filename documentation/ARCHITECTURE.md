# Gridly4 Architecture

```mermaid
flowchart LR
  subgraph Browser
    UI[React SPA<br/>Vite · Tailwind · Recharts · TanStack Query]
  end
  subgraph API[FastAPI backend]
    R[Routers<br/>auth · communities · marketplace · analytics · system]
    D[deps.py<br/>JWT + RBAC]
    S[Services<br/>trade_lifecycle · matching · forecasting · finance · carbon<br/>pricing · battery · assistant · blockchain · integrations]
  end
  AI[ai_engine<br/>forecasting · matching · pricing · battery]
  IN[integrations<br/>simulator · CSV · REST · MQTT · weather · Stripe · LLM]
  DB[(PostgreSQL<br/>29 tables)]
  CH[(EVM chain<br/>EnergyTradeRegistry)]
  UI -- /api JSON --> R --> D
  R --> S
  S --> AI
  S --> IN
  S -- SQLAlchemy --> DB
  S -- Web3.py (local/sepolia) --> CH
```

## Principles
1. **Community is the unit.** Every energy record, listing, trade, forecast and permission hangs off a
   community; users act through community memberships.
2. **Truthful by construction.** Data source (`simulated` / `csv_import` / `live`) is stored on every
   reading and surfaced in the UI; financial records carry a `nature`; simulated chain records cannot hold
   hashes (DB constraint); integration status is derived from real tests; trades flip `is_simulated` when
   any simulated step occurs and never flip back.
3. **Algorithms isolated from I/O.** `ai_engine` takes plain data structures and returns explained
   results; services adapt DB rows to it. Swapping the matching engine for an optimiser means replacing
   `ai_engine/matching.py::score_pair/rank_matches`.
4. **External dependencies are optional.** Missing chain, weather, payment or LLM configuration degrades
   to a labelled simulation or an "unavailable" state; the core app keeps working.

## Time model
Hourly energy buckets follow the **local clock hour** (`integrations/timegrid.py`, `LOCAL_TZ =
Asia/Kolkata`). With IST (UTC+05:30) buckets begin at :30 UTC. Timestamps are stored as `timestamptz`;
the UI renders IST. Date-range presets are anchored on the latest available data, not wall-clock time,
so historical/demo data stays visible.

## Trade lifecycle
```mermaid
stateDiagram-v2
  [*] --> proposed: proposal (proposer side accepted)
  proposed --> rejected
  proposed --> cancelled: proposer withdraws
  proposed --> accepted: counterparty accepts → Trade created, listings decremented, terms hashed
  accepted --> awaiting_verification
  accepted --> cancelled: listings restored
  awaiting_verification --> verified: meter_data or simulated (≥98% delivered)
  awaiting_verification --> failed
  awaiting_verification --> cancelled
  verified --> settlement_pending: simulated settlement initiated
  settlement_pending --> settled: simulated settlement confirmed → financial_records (simulated)
  settlement_pending --> failed
```
Every transition: `trade_status_events` row, audit log, notifications to both communities' managers, and
a ledger record (`blockchain_transactions`).

## Request flow example (accepting a proposal)
`POST /api/proposals/{id}/accept` → `deps.get_current_user` (JWT) → `trade_lifecycle.decide_proposal`
(role check on the deciding side) → `_create_trade` (row-locks offer & requirement, decrements, computes
SHA-256 terms hash) → `blockchain.record_event` (simulated row, or Web3 transaction with receipt) →
audit + notifications → commit.

## Frontend structure
`src/App.tsx` (lazy routes) · `components/Layout.tsx` (sidebar, switcher, notifications) ·
`hooks/session.tsx` (auth & selected community) · `api/client.ts` · `components/ui/*` (design system) ·
`components/Filters.tsx` (range, granularity, series toggles) · `pages/*`.
