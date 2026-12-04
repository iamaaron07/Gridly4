# Gridly4 REST API

Base path `/api`. Authentication: `Authorization: Bearer <token>` from `/auth/login` or `/auth/register`
(all endpoints except register, login and health). Interactive OpenAPI documentation with request/response
schemas: run the API and open `http://localhost:8000/docs`.

Errors are JSON `{"detail": ...}`: 400 business-rule violation, 401 unauthenticated, 403 role/membership,
404 not found, 409 conflict (e.g. listing no longer has enough energy), 422 validation, 429 rate limit,
500 with a reference ID (logged in Administration → Errors).

Permission notes: community data requires membership (`viewer` or higher); publishing and trading require
`energy_manager` or `community_admin`; settings/members require `community_admin`; `/admin/*` requires
platform administrator. Marketplace listings are visible to all authenticated users (drafts only to their
community).

| Method | Path |
|---|---|
| GET | `/api/admin/audit-logs` |
| GET | `/api/admin/errors` |
| GET | `/api/admin/model-performance` |
| GET | `/api/admin/stats` |
| PATCH | `/api/admin/users/{uid}` |
| GET | `/api/admin/users` |
| POST | `/api/assistant/ask` |
| POST | `/api/auth/login` |
| POST | `/api/auth/logout` |
| GET | `/api/auth/me` |
| POST | `/api/auth/register` |
| GET | `/api/battery/schedule` |
| GET | `/api/battery` |
| GET | `/api/blockchain/events` |
| GET | `/api/blockchain/status` |
| POST | `/api/blockchain/transactions/{tx_id}/refresh` |
| GET | `/api/blockchain/transactions` |
| GET | `/api/carbon/compare` |
| POST | `/api/carbon/snapshot` |
| GET | `/api/carbon` |
| GET | `/api/communities/compare` |
| GET | `/api/communities/{community_id}/assets` |
| POST | `/api/communities/{community_id}/batteries` |
| POST | `/api/communities/{community_id}/buildings` |
| GET | `/api/communities/{community_id}/dashboard` |
| GET | `/api/communities/{community_id}/energy` |
| POST | `/api/communities/{community_id}/import-csv` |
| DELETE | `/api/communities/{community_id}/members/{user_id}` |
| PATCH | `/api/communities/{community_id}/members/{user_id}` |
| GET | `/api/communities/{community_id}/members` |
| POST | `/api/communities/{community_id}/members` |
| POST | `/api/communities/{community_id}/simulate` |
| GET | `/api/communities/{community_id}` |
| PATCH | `/api/communities/{community_id}` |
| GET | `/api/communities` |
| POST | `/api/communities` |
| GET | `/api/energy/compare-daily` |
| GET | `/api/finance` |
| GET | `/api/forecasts/evaluations` |
| GET | `/api/forecasts/latest` |
| GET | `/api/forecasts/net` |
| POST | `/api/forecasts/run` |
| GET | `/api/health` |
| GET | `/api/integrations/weather` |
| POST | `/api/integrations/{key}/test` |
| GET | `/api/integrations` |
| GET | `/api/marketplace/matches` |
| PATCH | `/api/marketplace/offers/{offer_id}` |
| GET | `/api/marketplace/offers` |
| POST | `/api/marketplace/offers` |
| PATCH | `/api/marketplace/requirements/{req_id}` |
| GET | `/api/marketplace/requirements` |
| POST | `/api/marketplace/requirements` |
| GET | `/api/marketplace/summary` |
| POST | `/api/notifications/read-all` |
| POST | `/api/notifications/{nid}/read` |
| GET | `/api/notifications` |
| GET | `/api/pricing/config/{community_id}` |
| PUT | `/api/pricing/config/{community_id}` |
| POST | `/api/pricing/suggest` |
| POST | `/api/proposals/{pid}/accept` |
| POST | `/api/proposals/{pid}/cancel` |
| POST | `/api/proposals/{pid}/reject` |
| GET | `/api/proposals/{pid}` |
| GET | `/api/proposals` |
| POST | `/api/proposals` |
| POST | `/api/trades/{tid}/cancel` |
| POST | `/api/trades/{tid}/settlement/complete` |
| POST | `/api/trades/{tid}/settlement/initiate` |
| POST | `/api/trades/{tid}/start-verification` |
| POST | `/api/trades/{tid}/verify` |
| GET | `/api/trades/{tid}` |
| GET | `/api/trades` |
