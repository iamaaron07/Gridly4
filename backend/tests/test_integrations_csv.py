from datetime import UTC, datetime, timedelta

from integrations.csv_import import parse_energy_csv
from integrations.timegrid import floor_to_grid
from tests.conftest import make_community, register


def test_csv_parser_validation():
    assert parse_energy_csv(b"foo,bar\n1,2\n").errors
    ok = parse_energy_csv(b"timestamp,consumption_kwh,generation_kwh\n2026-01-01T00:00:00+05:30,10,0\n"
                          b"2026-01-01T00:30:00+05:30,5,0\nbad,1,1\n")
    assert not ok.errors and len(ok.hourly) == 1 and ok.hourly.iloc[0]["consumption_kwh"] == 15
    assert any("unparseable" in w for w in ok.warnings)


def test_integration_statuses_are_honest(client):
    h, _ = register(client, "int@example.com")
    make_community(client, h, "Int", demo=False)
    rows = {r["key"]: r for r in client.get("/api/integrations", headers=h).json()["integrations"]}
    assert rows["smart_meter_simulated"]["status"] == "simulated"
    assert rows["payment_stripe"]["status"] == "not_configured"
    assert "STRIPE_SECRET_KEY" in rows["payment_stripe"]["missing_credentials"]
    assert rows["blockchain_registry"]["status"] == "simulated"
    assert not any(r["status"] == "connected" for r in rows.values())
    # testing an unconfigured integration never yields connected
    r = client.post("/api/integrations/payment_stripe/test", headers=h).json()
    assert r["ok"] is False and r["integration"]["status"] == "not_configured"
    r = client.post("/api/integrations/smart_meter_csv/test", headers=h).json()
    assert r["integration"]["status"] != "connected"
    w = client.get("/api/integrations/weather?community_id=1", headers=h).json()
    assert w["available"] is False


def test_csv_import_enables_meter_data_verification(client):
    hs, _ = register(client, "cs@example.com")
    hb, _ = register(client, "cb@example.com")
    s = make_community(client, hs, "CSV Seller", demo=False)
    b = make_community(client, hb, "CSV Buyer", demo=False)
    start = floor_to_grid(datetime.now(UTC)) + timedelta(hours=1)
    end = start + timedelta(hours=4)

    def csv(cons, gen):
        lines = ["timestamp,consumption_kwh,generation_kwh"]
        for i in range(4):
            lines.append(f"{(start + timedelta(hours=i)).isoformat()},{cons},{gen}")
        return "\n".join(lines).encode()

    r = client.post(f"/api/communities/{s['id']}/import-csv", headers=hs, files={"file": ("s.csv", csv(10, 60), "text/csv")})
    assert r.status_code == 200 and r.json()["hours_imported"] == 4
    client.post(f"/api/communities/{b['id']}/import-csv", headers=hb, files={"file": ("b.csv", csv(70, 0), "text/csv")})
    rows = {r["key"]: r for r in client.get("/api/integrations", headers=hs).json()["integrations"]}
    assert rows["smart_meter_csv"]["status"] == "connected"

    offer = client.post("/api/marketplace/offers", headers=hs, json={"community_id": s["id"], "energy_kwh": 150,
                        "price_per_kwh": 6, "window_start": start.isoformat(), "window_end": end.isoformat()}).json()
    p = client.post("/api/proposals", headers=hb, json={"offer_id": offer["id"], "buyer_community_id": b["id"],
                                                        "energy_kwh": 150}).json()
    tid = client.post(f"/api/proposals/{p['id']}/accept", headers=hs).json()["trade_id"]
    client.post(f"/api/trades/{tid}/start-verification", headers=hs)
    t = client.post(f"/api/trades/{tid}/verify", headers=hs, json={}).json()
    v = t["verifications"][0]
    assert v["method"] == "meter_data" and v["is_simulated"] is False
    assert v["evidence"]["seller_net_export_kwh"] == 200 and t["status"] == "verified"
    # bad CSV
    r = client.post(f"/api/communities/{s['id']}/import-csv", headers=hs, files={"file": ("x.csv", b"a,b\n1,2", "text/csv")})
    assert r.status_code == 422
