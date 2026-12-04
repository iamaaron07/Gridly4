"""Enumerations shared across models, schemas and services."""
from enum import Enum


class StrEnum(str, Enum):
    def __str__(self) -> str:  # pragma: no cover
        return self.value


class RoleName(StrEnum):
    PLATFORM_ADMIN = "platform_admin"
    COMMUNITY_ADMIN = "community_admin"
    ENERGY_MANAGER = "energy_manager"
    MEMBER = "member"
    VIEWER = "viewer"


class CommunityType(StrEnum):
    RESIDENTIAL = "residential"
    CAMPUS = "campus"
    COMMERCIAL = "commercial"
    INDUSTRIAL = "industrial"
    MIXED = "mixed"


class DataSource(StrEnum):
    SIMULATED = "simulated"
    CSV_IMPORT = "csv_import"
    LIVE = "live"
    MANUAL = "manual"


class ListingStatus(StrEnum):
    DRAFT = "draft"
    OPEN = "open"
    MATCHED = "matched"  # fully allocated to accepted trades
    CLOSED = "closed"
    CANCELLED = "cancelled"


class ProposalStatus(StrEnum):
    PROPOSED = "proposed"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class TradeStatus(StrEnum):
    ACCEPTED = "accepted"
    AWAITING_VERIFICATION = "awaiting_verification"
    VERIFIED = "verified"
    SETTLEMENT_PENDING = "settlement_pending"
    SETTLED = "settled"
    CANCELLED = "cancelled"
    FAILED = "failed"


# Allowed trade lifecycle transitions (enforced by services.trade_lifecycle)
TRADE_TRANSITIONS: dict[TradeStatus, set[TradeStatus]] = {
    TradeStatus.ACCEPTED: {TradeStatus.AWAITING_VERIFICATION, TradeStatus.CANCELLED},
    TradeStatus.AWAITING_VERIFICATION: {TradeStatus.VERIFIED, TradeStatus.FAILED, TradeStatus.CANCELLED},
    TradeStatus.VERIFIED: {TradeStatus.SETTLEMENT_PENDING},
    TradeStatus.SETTLEMENT_PENDING: {TradeStatus.SETTLED, TradeStatus.FAILED},
    TradeStatus.SETTLED: set(),
    TradeStatus.CANCELLED: set(),
    TradeStatus.FAILED: set(),
}


class FinancialNature(StrEnum):
    ACTUAL = "actual"          # confirmed by an external payment/billing source
    ESTIMATED = "estimated"    # calculated from readings and tariffs
    SIMULATED = "simulated"    # produced by a demo/simulated workflow


class ChainTxStatus(StrEnum):
    SIMULATED = "simulated"
    PENDING = "pending"
    CONFIRMED = "confirmed"
    FAILED = "failed"


class IntegrationStatus(StrEnum):
    SIMULATED = "simulated"
    NOT_CONFIGURED = "not_configured"
    CONFIGURED_NOT_CONNECTED = "configured_not_connected"
    CONNECTED = "connected"
    ERROR = "error"
