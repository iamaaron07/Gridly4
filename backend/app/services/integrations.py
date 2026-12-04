"""Integration registry and honest status management."""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import IntegrationConfig
from app.services.blockchain import ChainClient
from integrations.adapters import ALL_ADAPTERS
from integrations.base import Adapter, ConnectionResult

BLOCKCHAIN_KEY = "blockchain_registry"


def env_map() -> dict[str, str]:
    s = get_settings()
    return {
        "SMART_METER_REST_URL": s.smart_meter_rest_url, "SMART_METER_REST_TOKEN": s.smart_meter_rest_token,
        "MQTT_BROKER_HOST": s.mqtt_broker_host, "MQTT_BROKER_PORT": str(s.mqtt_broker_port), "MQTT_TOPIC": s.mqtt_topic,
        "INVERTER_REST_URL": s.inverter_rest_url, "INVERTER_REST_TOKEN": s.inverter_rest_token,
        "WEATHER_PROVIDER": s.weather_provider, "STRIPE_SECRET_KEY": s.stripe_secret_key,
        "ANTHROPIC_API_KEY": s.anthropic_api_key,
    }


def adapter_for(key: str) -> Adapter | None:
    for cls in ALL_ADAPTERS:
        if cls.key == key:
            return cls(env_map())
    return None


def _baseline_status(a: Adapter) -> str:
    if a.simulated:
        return "simulated"
    return "configured_not_connected" if a.is_configured() else "not_configured"


def sync_registry(db: Session) -> None:
    """Create/refresh rows for all known adapters. Resets status if configuration changed."""
    for cls in ALL_ADAPTERS:
        a = cls(env_map())
        row = db.execute(select(IntegrationConfig).where(IntegrationConfig.key == a.key)).scalar_one_or_none()
        base = _baseline_status(a)
        if row is None:
            row = IntegrationConfig(key=a.key, name=a.name, provider=a.provider, category=a.category,
                                    adapter=cls.__name__, is_demo=a.simulated, status=base, docs=a.docs,
                                    settings={"required_env": list(a.required_env)})
            db.add(row)
        else:
            row.docs, row.name, row.provider = a.docs, a.name, a.provider
            # credentials removed -> cannot remain connected
            if base == "not_configured" and row.status != "not_configured":
                row.status = "not_configured"
            elif base == "configured_not_connected" and row.status == "not_configured":
                row.status = base
    chain = db.execute(select(IntegrationConfig).where(IntegrationConfig.key == BLOCKCHAIN_KEY)).scalar_one_or_none()
    mode = get_settings().blockchain_mode
    chain_base = "simulated" if mode == "simulated" else "configured_not_connected"
    if chain is None:
        db.add(IntegrationConfig(
            key=BLOCKCHAIN_KEY, name="Energy trade registry (smart contract)", provider="Ethereum-compatible",
            category="blockchain", adapter="ChainClient", is_demo=mode == "simulated", status=chain_base,
            settings={"mode": mode, "required_env": ["BLOCKCHAIN_MODE", "BLOCKCHAIN_RPC_URL", "BLOCKCHAIN_PRIVATE_KEY",
                                                     "BLOCKCHAIN_CONTRACT_ADDRESS"]},
            docs="BLOCKCHAIN_MODE=simulated|local|sepolia. For local: run `npx hardhat node` and "
                 "`npm run deploy:local` in blockchain/. For Sepolia: set an RPC URL, a funded test-account private "
                 "key and deploy with `npm run deploy:sepolia`. See documentation/BLOCKCHAIN.md."))
    elif chain.settings.get("mode") != mode:
        chain.settings = {**chain.settings, "mode": mode}
        chain.status, chain.is_demo, chain.last_success_at = chain_base, mode == "simulated", None
    db.flush()


def test(db: Session, row: IntegrationConfig) -> ConnectionResult:
    now = datetime.now(UTC)
    if row.key == BLOCKCHAIN_KEY:
        st = ChainClient().status()
        if st["is_simulated"]:
            res = ConnectionResult(True, "Simulated mode: no chain connection exists.", True)
        elif st["connected"]:
            res = ConnectionResult(True, f"Connected to chain {st['chain_id']}, block {st['latest_block']}, "
                                         f"contract {st['contract_address']}.", sample=st)
        else:
            res = ConnectionResult(False, st["error"] or "Not connected")
    elif row.key == "smart_meter_csv":
        # CSV import has no external endpoint. It becomes 'connected' only after a real file
        # has been imported successfully (set by the import endpoint), never via this test.
        row.last_tested_at = now
        return ConnectionResult(row.status == "connected",
                                "CSV import is ready. Status changes to connected only after a file has been "
                                "imported successfully" + (f" (last import {row.last_sync_at:%Y-%m-%d %H:%M} UTC)."
                                                           if row.last_sync_at else "."))
    else:
        a = adapter_for(row.key)
        if a is None:
            res = ConnectionResult(False, "Unknown adapter")
        elif not a.is_configured():
            res = ConnectionResult(False, "Missing configuration: " + ", ".join(a.missing_credentials()))
        else:
            res = a.test_connection()
    row.last_tested_at = now
    if res.is_simulated:
        row.status = "simulated"
        row.last_error = None
    elif res.ok:
        row.status, row.last_success_at, row.last_error = "connected", now, None
    else:
        a = adapter_for(row.key)
        row.status = "not_configured" if (a is not None and not a.is_configured()) else "error"
        row.last_error = res.message
    return res


def serialize(row: IntegrationConfig) -> dict:
    a = adapter_for(row.key)
    missing = a.missing_credentials() if a else []
    if row.key == BLOCKCHAIN_KEY:
        s = get_settings()
        if s.blockchain_mode != "simulated":
            missing = [k for k, v in (("BLOCKCHAIN_RPC_URL", s.blockchain_rpc_url),
                                      ("BLOCKCHAIN_PRIVATE_KEY", s.blockchain_private_key),
                                      ("BLOCKCHAIN_CONTRACT_ADDRESS", s.blockchain_contract_address)) if not v]
    return {
        "id": row.id, "key": row.key, "name": row.name, "provider": row.provider, "category": row.category,
        "adapter": row.adapter, "status": row.status, "is_demo": row.is_demo,
        "mode": "demo" if row.status == "simulated" else "live",
        "configured": not missing, "missing_credentials": missing,
        "last_tested_at": row.last_tested_at.isoformat() if row.last_tested_at else None,
        "last_success_at": row.last_success_at.isoformat() if row.last_success_at else None,
        "last_sync_at": row.last_sync_at.isoformat() if row.last_sync_at else None,
        "last_error": row.last_error, "docs": row.docs, "enabled": row.enabled,
    }


def is_connected(db: Session, key: str) -> bool:
    row = db.execute(select(IntegrationConfig).where(IntegrationConfig.key == key)).scalar_one_or_none()
    return row is not None and row.status == "connected"
