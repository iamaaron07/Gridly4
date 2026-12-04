"""Blockchain anchoring of trade events.

Modes (BLOCKCHAIN_MODE):
* ``simulated`` – records a row with status 'simulated'. No hash, block or
  address is generated (a DB check constraint enforces this).
* ``local``     – a Hardhat node (or any dev JSON-RPC). Real transactions.
* ``sepolia``   – Ethereum Sepolia testnet. Real transactions.

For local/sepolia, every status shown comes from the RPC node: submission
errors are stored as 'failed' with the real error; receipts that do not
arrive within the wait window stay 'pending' until refreshed.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import ROOT_DIR, get_settings
from app.models import BlockchainTransaction, Trade

log = logging.getLogger("gridly4.blockchain")
ABI_PATH = ROOT_DIR / "blockchain" / "abi" / "EnergyTradeRegistry.json"

STATUS_CODES = {
    "accepted": 0, "awaiting_verification": 1, "verified": 2, "settlement_pending": 3,
    "settled": 4, "cancelled": 5, "failed": 6,
}
NETWORK_NAMES = {"simulated": "simulation (no chain)", "local": "hardhat-local", "sepolia": "sepolia"}
EXPLORERS = {"sepolia": "https://sepolia.etherscan.io"}


def canonical_hash(payload: dict) -> str:
    data = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
    return "0x" + hashlib.sha256(data).hexdigest()


@lru_cache
def _abi() -> list:
    if not ABI_PATH.exists():
        raise FileNotFoundError(f"Contract ABI not found at {ABI_PATH}. Run `npm run compile` in blockchain/.")
    return json.loads(ABI_PATH.read_text())["abi"]


class ChainClient:
    def __init__(self):
        self.s = get_settings()
        self.mode = self.s.blockchain_mode.lower()
        self._w3 = None
        self._contract = None
        self._account = None

    # -- connection ------------------------------------------------------------
    def _connect(self):
        from web3 import Web3

        if not self.s.blockchain_rpc_url:
            raise RuntimeError("BLOCKCHAIN_RPC_URL is not set")
        if not self.s.blockchain_private_key:
            raise RuntimeError("BLOCKCHAIN_PRIVATE_KEY is not set")
        if not self.s.blockchain_contract_address:
            raise RuntimeError("BLOCKCHAIN_CONTRACT_ADDRESS is not set (deploy the contract first)")
        w3 = Web3(Web3.HTTPProvider(self.s.blockchain_rpc_url, request_kwargs={"timeout": 15}))
        if not w3.is_connected():
            raise RuntimeError(f"Cannot reach RPC endpoint {self.s.blockchain_rpc_url}")
        addr = Web3.to_checksum_address(self.s.blockchain_contract_address)
        if not w3.eth.get_code(addr):
            raise RuntimeError(f"No contract code at {addr} on chain {w3.eth.chain_id}")
        self._w3 = w3
        self._account = w3.eth.account.from_key(self.s.blockchain_private_key)
        self._contract = w3.eth.contract(address=addr, abi=_abi())

    def status(self) -> dict:
        info = {
            "mode": self.mode,
            "network": NETWORK_NAMES.get(self.mode, self.mode),
            "is_simulated": self.mode == "simulated",
            "connected": False,
            "chain_id": None,
            "latest_block": None,
            "contract_address": None,
            "registrar_address": None,
            "explorer_url": self.explorer_base(),
            "error": None,
        }
        if self.mode == "simulated":
            info["error"] = None
            return info
        try:
            self._connect()
            info.update(
                connected=True,
                chain_id=self._w3.eth.chain_id,
                latest_block=self._w3.eth.block_number,
                contract_address=self._contract.address,
                registrar_address=self._account.address,
                trade_count=self._contract.functions.tradeCount().call(),
            )
        except Exception as e:  # noqa: BLE001
            info["error"] = f"{type(e).__name__}: {e}"
        return info

    def explorer_base(self) -> str | None:
        return self.s.blockchain_explorer_url or EXPLORERS.get(self.mode)

    # -- writes ------------------------------------------------------------------
    def _send(self, fn) -> tuple[str, dict | None]:
        w3, acct = self._w3, self._account
        tx = fn.build_transaction({
            "from": acct.address,
            "nonce": w3.eth.get_transaction_count(acct.address, "pending"),
            "chainId": w3.eth.chain_id,
        })
        signed = acct.sign_transaction(tx)
        h = w3.eth.send_raw_transaction(signed.raw_transaction)
        try:
            receipt = w3.eth.wait_for_transaction_receipt(h, timeout=self.s.blockchain_receipt_timeout_seconds)
            return h.hex() if h.hex().startswith("0x") else "0x" + h.hex(), dict(receipt)
        except Exception:  # timeout -> pending
            return h.hex() if h.hex().startswith("0x") else "0x" + h.hex(), None

    def submit(self, event_type: str, trade: Trade, payload: dict) -> dict:
        from web3 import Web3

        self._connect()
        trade_key = Web3.keccak(text=trade.reference)
        c = self._contract.functions
        if event_type == "trade_registered":
            fn = c.registerTrade(
                trade_key,
                Web3.keccak(text=trade.seller.code),
                Web3.keccak(text=trade.buyer.code),
                int(round(trade.energy_kwh * 1000)),  # Wh
                int(round(trade.price_per_kwh * 1_000_000)),  # micro-units per kWh
                bytes.fromhex(trade.terms_hash[2:]),
            )
        elif event_type == "settlement_recorded":
            fn = c.recordSettlement(
                trade_key, int(round(payload["amount"] * 1_000_000)),
                bytes.fromhex(payload["settlement_hash"][2:]), bool(payload["simulated"]),
            )
        else:
            fn = c.updateStatus(
                trade_key, STATUS_CODES[payload["status"]], bytes.fromhex(payload.get("evidence_hash", "0x" + "0" * 64)[2:])
            )
        tx_hash, receipt = self._send(fn)
        return {"tx_hash": tx_hash, "receipt": receipt, "chain_id": self._w3.eth.chain_id,
                "contract": self._contract.address}

    def refresh(self, tx: BlockchainTransaction) -> None:
        self._connect()
        try:
            r = self._w3.eth.get_transaction_receipt(tx.tx_hash)
        except Exception:  # noqa: BLE001 - not yet mined
            return
        _apply_receipt(tx, dict(r))

    def events(self, from_block: int = 0) -> list[dict]:
        self._connect()
        out = []
        for ev_name in ("TradeRegistered", "TradeStatusUpdated", "SettlementRecorded"):
            ev = getattr(self._contract.events, ev_name)
            for log_ in ev.get_logs(from_block=from_block):
                args = {k: (v.hex() if isinstance(v, (bytes, bytearray)) else v) for k, v in log_["args"].items()}
                out.append({"event": ev_name, "block_number": log_["blockNumber"],
                            "tx_hash": "0x" + log_["transactionHash"].hex().removeprefix("0x"), "args": args})
        return sorted(out, key=lambda e: e["block_number"])


def _apply_receipt(tx: BlockchainTransaction, receipt: dict) -> None:
    tx.block_number = receipt.get("blockNumber")
    tx.gas_used = receipt.get("gasUsed")
    if receipt.get("status") == 1:
        tx.status = "confirmed"
        tx.confirmed_at = datetime.now(UTC)
        tx.error = None
    else:
        tx.status = "failed"
        tx.error = "Transaction reverted (receipt status 0)"


def record_event(db: Session, trade: Trade, event_type: str, payload: dict) -> BlockchainTransaction:
    """Anchor an event. Never raises: failures are recorded as status='failed' with the real error."""
    client = ChainClient()
    mode = client.mode if client.mode in NETWORK_NAMES else "simulated"
    full_payload = {"trade_reference": trade.reference, "event": event_type, **payload}
    tx = BlockchainTransaction(
        trade_id=trade.id,
        event_type=event_type,
        mode=mode,
        network=NETWORK_NAMES[mode],
        payload=full_payload,
        payload_hash=canonical_hash(full_payload),
        status="simulated" if mode == "simulated" else "pending",
    )
    if mode != "simulated":
        try:
            res = client.submit(event_type, trade, payload)
            tx.tx_hash = res["tx_hash"]
            tx.chain_id = res["chain_id"]
            tx.contract_address = res["contract"]
            if res["receipt"] is not None:
                _apply_receipt(tx, res["receipt"])
        except Exception as e:  # noqa: BLE001
            tx.status = "failed"
            tx.error = f"{type(e).__name__}: {e}"[:2000]
            log.warning("blockchain submission failed: %s", tx.error)
    db.add(tx)
    return tx
