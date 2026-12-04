"""Real on-chain integration test against a local Hardhat node.

Skipped unless TEST_BLOCKCHAIN_MODE=local and BLOCKCHAIN_RPC_URL / BLOCKCHAIN_PRIVATE_KEY /
BLOCKCHAIN_CONTRACT_ADDRESS point at a running node with the deployed registry:

    cd blockchain && npx hardhat node            # terminal 1
    npm run deploy:local                         # terminal 2
    TEST_BLOCKCHAIN_MODE=local BLOCKCHAIN_RPC_URL=http://127.0.0.1:8545 \
    BLOCKCHAIN_PRIVATE_KEY=<hardhat account #0 key> BLOCKCHAIN_CONTRACT_ADDRESS=<addr> pytest tests/test_blockchain_local.py
"""
import os
from datetime import UTC, datetime, timedelta

import pytest

from tests.conftest import make_community, register

pytestmark = pytest.mark.skipif(os.environ.get("TEST_BLOCKCHAIN_MODE") != "local",
                                reason="requires a local Hardhat node (TEST_BLOCKCHAIN_MODE=local)")


def test_trade_lifecycle_is_anchored_on_local_chain(client):
    st = client.get("/api/blockchain/status", headers=register(client, "chk@example.com")[0]).json()
    assert st["connected"] and st["chain_id"] == 31337, st

    hs, _ = register(client, "chain-s@example.com")
    hb, _ = register(client, "chain-b@example.com")
    s = make_community(client, hs, "Chain Seller", demo=False)
    b = make_community(client, hb, "Chain Buyer", demo=False)
    now = datetime.now(UTC)
    offer = client.post("/api/marketplace/offers", headers=hs, json={
        "community_id": s["id"], "energy_kwh": 100, "price_per_kwh": 6.0,
        "window_start": (now + timedelta(hours=1)).isoformat(), "window_end": (now + timedelta(hours=4)).isoformat()}).json()
    p = client.post("/api/proposals", headers=hb, json={"offer_id": offer["id"], "buyer_community_id": b["id"],
                                                        "energy_kwh": 100}).json()
    tid = client.post(f"/api/proposals/{p['id']}/accept", headers=hs).json()["trade_id"]
    client.post(f"/api/trades/{tid}/start-verification", headers=hs)
    client.post(f"/api/trades/{tid}/verify", headers=hs, json={})
    client.post(f"/api/trades/{tid}/settlement/initiate", headers=hs)
    client.post(f"/api/trades/{tid}/settlement/complete", headers=hs)

    txs = client.get(f"/api/blockchain/transactions?trade_id={tid}", headers=hs).json()
    assert len(txs) == 6
    for t in txs:
        assert t["mode"] == "local" and t["status"] == "confirmed", t
        assert t["tx_hash"].startswith("0x") and len(t["tx_hash"]) == 66 and t["block_number"] > 0
    ev = client.get("/api/blockchain/events", headers=hs).json()["events"]
    ours = [e for e in ev if e["matched_in_database"]]
    assert {e["event"] for e in ours} >= {"TradeRegistered", "TradeStatusUpdated", "SettlementRecorded"}


def test_invalid_transition_is_reported_as_failed(client, db):
    """Registering the same trade twice reverts on-chain; the backend must store 'failed' with the error."""
    from app.models import Trade
    from app.services import blockchain

    hs, _ = register(client, "dup-s@example.com")
    hb, _ = register(client, "dup-b@example.com")
    s = make_community(client, hs, "Dup Seller", demo=False)
    b = make_community(client, hb, "Dup Buyer", demo=False)
    now = datetime.now(UTC)
    offer = client.post("/api/marketplace/offers", headers=hs, json={
        "community_id": s["id"], "energy_kwh": 50, "price_per_kwh": 6.0,
        "window_start": (now + timedelta(hours=1)).isoformat(), "window_end": (now + timedelta(hours=4)).isoformat()}).json()
    p = client.post("/api/proposals", headers=hb, json={"offer_id": offer["id"], "buyer_community_id": b["id"],
                                                        "energy_kwh": 50}).json()
    tid = client.post(f"/api/proposals/{p['id']}/accept", headers=hs).json()["trade_id"]
    t = db.get(Trade, tid)
    tx = blockchain.record_event(db, t, "trade_registered", {"duplicate": True})
    db.commit()
    assert tx.status == "failed", tx.status
    assert tx.error and "TradeExists" in tx.error or "revert" in tx.error.lower(), tx.error
    print("REVERT ERROR:", tx.error[:160])


def test_pending_transaction_then_refresh_confirms(client, db, monkeypatch):
    """With automine off the receipt cannot arrive: the record must stay 'pending' (with the real
    tx hash) until a block is mined and the refresh endpoint reads the receipt."""
    import httpx

    from app.core.config import get_settings
    from app.models import Trade
    from app.services import blockchain

    monkeypatch.setattr(get_settings(), "blockchain_receipt_timeout_seconds", 2)
    rpc = os.environ["BLOCKCHAIN_RPC_URL"]
    hs, _ = register(client, "pend-s@example.com")
    hb, _ = register(client, "pend-b@example.com")
    s = make_community(client, hs, "Pend Seller", demo=False)
    b = make_community(client, hb, "Pend Buyer", demo=False)
    now = datetime.now(UTC)
    offer = client.post("/api/marketplace/offers", headers=hs, json={
        "community_id": s["id"], "energy_kwh": 20, "price_per_kwh": 6.0,
        "window_start": (now + timedelta(hours=1)).isoformat(), "window_end": (now + timedelta(hours=4)).isoformat()}).json()
    p = client.post("/api/proposals", headers=hb, json={"offer_id": offer["id"], "buyer_community_id": b["id"],
                                                        "energy_kwh": 20}).json()
    tid = client.post(f"/api/proposals/{p['id']}/accept", headers=hs).json()["trade_id"]
    t = db.get(Trade, tid)
    httpx.post(rpc, json={"jsonrpc": "2.0", "id": 1, "method": "evm_setAutomine", "params": [False]})
    try:
        tx = blockchain.record_event(db, t, "status_updated", {"status": "awaiting_verification"})
        db.commit()
        assert tx.status == "pending" and tx.tx_hash and tx.block_number is None
        httpx.post(rpc, json={"jsonrpc": "2.0", "id": 2, "method": "evm_mine", "params": []})
        r = client.post(f"/api/blockchain/transactions/{tx.id}/refresh", headers=hs).json()
        assert r["status"] == "confirmed" and r["block_number"] > 0
    finally:
        httpx.post(rpc, json={"jsonrpc": "2.0", "id": 3, "method": "evm_setAutomine", "params": [True]})
