"""End-to-end API workflows 1–7 from the specification."""
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import BlockchainTransaction, FinancialRecord
from tests.conftest import make_community, register


def window(h0=2, h1=6):
    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    return (now + timedelta(hours=h0)).isoformat(), (now + timedelta(hours=h1)).isoformat()


@pytest.fixture
def two_communities(client):
    hs, _ = register(client, "seller@example.com", "Seller")
    hb, _ = register(client, "buyer@example.com", "Buyer")
    s = make_community(client, hs, "Seller Society", solar_capacity_kw=400)
    b = make_community(client, hb, "Buyer Park", community_type="commercial", num_units=10, solar_capacity_kw=50,
                       retail_tariff_per_kwh=10.0)
    return hs, hb, s, b


def test_workflow1_register_community_dashboard(client):
    h, _ = register(client, "w1@example.com")
    c = make_community(client, h, "Workflow One", battery_capacity_kwh=120)
    d = client.get(f"/api/communities/{c['id']}/dashboard", headers=h).json()
    assert d["community"]["name"] == "Workflow One" and d["my_role"] == "community_admin"
    assert d["current"] is not None and d["data_sources"] == ["simulated"]
    assert d["batteries"]["batteries"][0]["capacity_kwh"] == 120
    assert d["finance_30d"]["savings"]["nature"] == "simulated"


def test_workflows_2_to_4_offer_match_trade_settle(client, db, two_communities):
    hs, hb, s, b = two_communities
    ws, we = window()
    # Workflow 2: publish offer
    r = client.post("/api/marketplace/offers", headers=hs, json={"community_id": s["id"], "energy_kwh": 300,
                    "price_per_kwh": 6.0, "min_price_per_kwh": 5.5, "window_start": ws, "window_end": we})
    assert r.status_code == 201
    offer = r.json()
    assert any(o["id"] == offer["id"] for o in client.get("/api/marketplace/offers", headers=hb).json())
    # invalid offer rejected
    assert client.post("/api/marketplace/offers", headers=hs, json={"community_id": s["id"], "energy_kwh": -1,
                       "price_per_kwh": 6.0, "window_start": ws, "window_end": we}).status_code == 422
    # Workflow 3: requirement + match with explanation
    r = client.post("/api/marketplace/requirements", headers=hb, json={"community_id": b["id"], "energy_kwh": 200,
                    "max_price_per_kwh": 7.0, "window_start": ws, "window_end": we})
    assert r.status_code == 201
    req = r.json()
    assert req["matches"] and req["matches"][0]["offer_id"] == offer["id"]
    m = client.get(f"/api/marketplace/matches?requirement_id={req['id']}", headers=hb).json()["matches"][0]
    assert m["eligible"] and m["score"] > 50 and len(m["factors"]) == 6 and m["summary"]
    # Workflow 4: proposal → acceptance → trade
    r = client.post("/api/proposals", headers=hb, json={"offer_id": offer["id"], "requirement_id": req["id"],
                                                        "energy_kwh": 200, "price_per_kwh": 6.0})
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["buyer_decision"] == "accepted" and p["seller_decision"] is None and p["match_score"]
    assert client.post(f"/api/proposals/{p['id']}/accept", headers=hb).status_code == 403  # buyer already decided
    p = client.post(f"/api/proposals/{p['id']}/accept", headers=hs).json()
    assert p["status"] == "accepted" and p["trade_id"]
    tid = p["trade_id"]
    o = next(x for x in client.get("/api/marketplace/offers?status=", headers=hs).json() if x["id"] == offer["id"])
    assert o["remaining_kwh"] == 100
    # invalid transition
    assert client.post(f"/api/trades/{tid}/settlement/initiate", headers=hs).status_code == 400
    assert client.post(f"/api/trades/{tid}/start-verification", headers=hs).status_code == 200
    t = client.post(f"/api/trades/{tid}/verify", headers=hb, json={}).json()
    assert t["status"] == "verified" and t["is_simulated"]
    assert t["verifications"][0]["method"] == "simulated" and t["verifications"][0]["is_simulated"]
    client.post(f"/api/trades/{tid}/settlement/initiate", headers=hs)
    t = client.post(f"/api/trades/{tid}/settlement/complete", headers=hs).json()
    assert t["status"] == "settled" and t["settlements"][0]["method"] == "simulated"
    assert t["settlements"][0]["provider_reference"] is None
    assert [e["to"] for e in t["events"]] == ["accepted", "awaiting_verification", "verified",
                                              "settlement_pending", "settled"]
    # Blockchain: simulated records only, never a hash
    txs = client.get(f"/api/blockchain/transactions?trade_id={tid}", headers=hs).json()
    assert txs and all(x["mode"] == "simulated" and x["status"] == "simulated" and x["tx_hash"] is None for x in txs)
    # Financial records are labelled simulated
    recs = db.execute(select(FinancialRecord).where(FinancialRecord.trade_id == tid)).scalars().all()
    assert {r.nature for r in recs} == {"simulated"} and len(recs) == 2


def test_cancel_restores_listing_and_reject(client, two_communities):
    hs, hb, s, b = two_communities
    ws, we = window()
    offer = client.post("/api/marketplace/offers", headers=hs, json={"community_id": s["id"], "energy_kwh": 100,
                        "price_per_kwh": 6.0, "window_start": ws, "window_end": we}).json()
    p = client.post("/api/proposals", headers=hb, json={"offer_id": offer["id"], "buyer_community_id": b["id"],
                                                        "energy_kwh": 100}).json()
    p = client.post(f"/api/proposals/{p['id']}/accept", headers=hs).json()
    o = next(x for x in client.get("/api/marketplace/offers?status=", headers=hs).json() if x["id"] == offer["id"])
    assert o["status"] == "matched"
    t = client.post(f"/api/trades/{p['trade_id']}/cancel", headers=hb, json={"reason": "test"}).json()
    assert t["status"] == "cancelled"
    o = next(x for x in client.get("/api/marketplace/offers?status=", headers=hs).json() if x["id"] == offer["id"])
    assert o["status"] == "open" and o["remaining_kwh"] == 100
    # over-quantity and self-trade rejected
    assert client.post("/api/proposals", headers=hb, json={"offer_id": offer["id"], "buyer_community_id": b["id"],
                                                           "energy_kwh": 500}).status_code == 400
    assert client.post("/api/proposals", headers=hs, json={"offer_id": offer["id"], "buyer_community_id": s["id"],
                                                           "energy_kwh": 10}).status_code == 400
    p2 = client.post("/api/proposals", headers=hb, json={"offer_id": offer["id"], "buyer_community_id": b["id"],
                                                         "energy_kwh": 50}).json()
    assert client.post(f"/api/proposals/{p2['id']}/reject", headers=hs).json()["status"] == "rejected"


def test_failed_verification_when_delivery_short(client, two_communities):
    hs, hb, s, b = two_communities
    ws, we = window()
    offer = client.post("/api/marketplace/offers", headers=hs, json={"community_id": s["id"], "energy_kwh": 100,
                        "price_per_kwh": 6.0, "window_start": ws, "window_end": we}).json()
    p = client.post("/api/proposals", headers=hs, json={"offer_id": offer["id"], "buyer_community_id": b["id"],
                                                        "energy_kwh": 100}).json()
    tid = client.post(f"/api/proposals/{p['id']}/accept", headers=hb).json()["trade_id"]
    client.post(f"/api/trades/{tid}/start-verification", headers=hs)
    t = client.post(f"/api/trades/{tid}/verify", headers=hs, json={"delivered_kwh": 40}).json()
    assert t["status"] == "failed"


def test_simulated_chain_record_cannot_hold_hash(db):
    db.add(BlockchainTransaction(event_type="x", mode="simulated", network="sim", payload={}, payload_hash="0x0",
                                 status="simulated", tx_hash="0xabc"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_workflow5_forecast(client):
    h, _ = register(client, "fc@example.com")
    c = make_community(client, h, "Forecast Town")
    r = client.post("/api/forecasts/run", headers=h, json={"community_id": c["id"], "target": "demand", "horizon_hours": 24})
    assert r.status_code == 200, r.text
    f = r.json()
    assert len(f["points"]) == 24 and f["evaluation"]["mae"] > 0 and f["data_basis"] == "simulated"
    assert len(f["evaluation"]["candidates"]) == 4 and f["holdout"]
    latest = client.get(f"/api/forecasts/latest?community_id={c['id']}&target=demand", headers=h).json()
    assert latest["forecast"]["id"] == f["id"] and latest["actual"]
    assert client.post("/api/forecasts/run", headers=h, json={"community_id": c["id"], "target": "demand",
                                                              "horizon_hours": 500}).status_code == 422


def test_forecast_without_data_returns_422(client):
    h, _ = register(client, "nodata@example.com")
    c = make_community(client, h, "Empty", demo=False)
    assert client.post("/api/forecasts/run", headers=h, json={"community_id": c["id"], "target": "demand"}).status_code == 422
    fin = client.get(f"/api/finance?community_id={c['id']}", headers=h).json()
    assert fin["empty"] is True


def test_workflow6_finance_formulas_consistent(client):
    h, _ = register(client, "fin@example.com")
    c = make_community(client, h, "Finance Ville")
    f = client.get(f"/api/finance?community_id={c['id']}&granularity=monthly", headers=h).json()
    k = {x["key"]: x for x in f["kpis"]}
    assert k["savings"]["value"] == pytest.approx(k["baseline_cost"]["value"] - k["optimised_cost"]["value"], abs=0.05)
    assert k["optimised_cost"]["value"] == pytest.approx(
        k["grid_cost"]["value"] + k["trade_expenditure"]["value"] - k["export_revenue"]["value"] - k["trade_revenue"]["value"],
        abs=0.05)
    assert all(x["formula"] for x in f["kpis"])
    assert sum(s["baseline_cost"] for s in f["series"]) == pytest.approx(k["baseline_cost"]["value"], rel=1e-3)
    # filter changes values
    end = datetime.fromisoformat(f["range"]["end"])
    f2 = client.get("/api/finance", headers=h, params={"community_id": c["id"], "start": (end - timedelta(days=7)).isoformat(),
                                                      "end": end.isoformat()}).json()
    assert "kpis" in f2, f2
    k2 = {x["key"]: x["value"] for x in f2["kpis"]}
    assert k2["baseline_cost"] < k["baseline_cost"]["value"]


def test_carbon_and_battery(client):
    h, _ = register(client, "carbon@example.com")
    c = make_community(client, h, "Carbon City", battery_capacity_kwh=100)
    r = client.get(f"/api/carbon?community_id={c['id']}", headers=h).json()
    assert r["avoided_kg_co2"] == pytest.approx(r["renewable_kwh"] * r["emission_factor"], rel=1e-3)
    assert r["verified"] is False
    assert client.patch(f"/api/communities/{c['id']}", headers=h, json={"emission_factor_kg_per_kwh": 0.5}).status_code == 200
    r2 = client.get(f"/api/carbon?community_id={c['id']}", headers=h).json()
    assert r2["emission_factor"] == 0.5
    assert client.post(f"/api/carbon/snapshot?community_id={c['id']}", headers=h).status_code == 201
    b = client.get(f"/api/battery?community_id={c['id']}", headers=h).json()
    assert b["batteries"][0]["data_source"] == "simulated" and b["batteries"][0]["history"]
    assert b["batteries"][0]["hardware_control_enabled"] is False
    for t in ("demand", "solar"):
        client.post("/api/forecasts/run", headers=h, json={"community_id": c["id"], "target": t, "horizon_hours": 48})
    s = client.get(f"/api/battery/schedule?community_id={c['id']}", headers=h).json()
    assert s["available"] and "charge_windows" in s


def test_pricing_suggest_and_config(client, two_communities):
    hs, hb, s, b = two_communities
    ws, we = window(10, 12)
    r = client.post("/api/pricing/suggest", headers=hs, json={"seller_community_id": s["id"], "buyer_community_id": b["id"],
                                                             "window_start": ws, "window_end": we}).json()
    assert r["suggested_price_per_kwh"] > 0 and len(r["steps"]) == 4
    cfg = client.put(f"/api/pricing/config/{s['id']}", headers=hs, json={"floor_price_per_kwh": 1, "cap_price_per_kwh": 3}).json()
    assert cfg["cap_price_per_kwh"] == 3
    r2 = client.post("/api/pricing/suggest", headers=hs, json={"seller_community_id": s["id"], "window_start": ws,
                                                              "window_end": we}).json()
    assert r2["suggested_price_per_kwh"] <= 3


def test_assistant_uses_data(client, two_communities):
    hs, hb, s, b = two_communities
    ws, we = window()
    client.post("/api/marketplace/offers", headers=hs, json={"community_id": s["id"], "energy_kwh": 321,
                "price_per_kwh": 6.0, "window_start": ws, "window_end": we})
    r = client.post("/api/assistant/ask", headers=hb, json={"question": "Which communities have energy surplus?",
                                                            "community_id": b["id"]}).json()
    assert r["intent"] == "surplus_communities" and "Seller Society" in r["text"] and "321" in r["text"]
    r = client.post("/api/assistant/ask", headers=hb, json={"question": "What is our predicted energy deficit tomorrow?",
                                                            "community_id": b["id"]}).json()
    assert r["intent"] == "deficit" and "kWh" in r["text"]
    r = client.post("/api/assistant/ask", headers=hb, json={"question": "How much could our community save?",
                                                            "community_id": b["id"]}).json()
    assert r["intent"] == "savings" and "simulated" in r["text"]


def test_compare_and_energy_filters(client):
    h, _ = register(client, "cmp@example.com")
    a = make_community(client, h, "A Town")
    b = make_community(client, h, "B Town", community_type="campus", num_units=20)
    r = client.get(f"/api/communities/compare?ids={a['id']},{b['id']}", headers=h).json()
    assert len(r["communities"]) == 2 and r["communities"][0]["daily"]
    e_d = client.get(f"/api/communities/{a['id']}/energy?granularity=daily", headers=h).json()
    e_w = client.get(f"/api/communities/{a['id']}/energy?granularity=weekly", headers=h).json()
    assert len(e_d["rows"]) > len(e_w["rows"])
    assert e_d["totals"]["consumption_kwh"] == pytest.approx(e_w["totals"]["consumption_kwh"])
