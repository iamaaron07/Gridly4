from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models._mixins import TimestampMixin, utcnow

_LISTING_CK = "status in ('draft','open','matched','closed','cancelled')"


class MarketplaceOffer(TimestampMixin, Base):
    """A community publishing available surplus energy."""

    __tablename__ = "marketplace_offers"
    __table_args__ = (
        CheckConstraint("energy_kwh > 0", name="ck_offer_energy"),
        CheckConstraint("remaining_kwh >= 0 and remaining_kwh <= energy_kwh", name="ck_offer_remaining"),
        CheckConstraint("price_per_kwh > 0", name="ck_offer_price"),
        CheckConstraint("min_price_per_kwh is null or min_price_per_kwh <= price_per_kwh", name="ck_offer_minp"),
        CheckConstraint("window_end > window_start", name="ck_offer_window"),
        CheckConstraint(_LISTING_CK, name="ck_offer_status"),
        Index("ix_offer_status_window", "status", "window_start", "window_end"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    community_id: Mapped[int] = mapped_column(ForeignKey("communities.id", ondelete="CASCADE"), index=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    energy_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    remaining_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    price_per_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    min_price_per_kwh: Mapped[float | None] = mapped_column(Float)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    window_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    renewable: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(16), default="open", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    community: Mapped["Community"] = relationship(lazy="joined")  # noqa: F821


class EnergyRequirement(TimestampMixin, Base):
    """A community publishing an energy need."""

    __tablename__ = "energy_requirements"
    __table_args__ = (
        CheckConstraint("energy_kwh > 0", name="ck_req_energy"),
        CheckConstraint("remaining_kwh >= 0 and remaining_kwh <= energy_kwh", name="ck_req_remaining"),
        CheckConstraint("max_price_per_kwh > 0", name="ck_req_price"),
        CheckConstraint("window_end > window_start", name="ck_req_window"),
        CheckConstraint(_LISTING_CK, name="ck_req_status"),
        Index("ix_req_status_window", "status", "window_start", "window_end"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    community_id: Mapped[int] = mapped_column(ForeignKey("communities.id", ondelete="CASCADE"), index=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    energy_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    remaining_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    max_price_per_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    window_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    renewable_only: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(16), default="open", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    community: Mapped["Community"] = relationship(lazy="joined")  # noqa: F821


class TradeProposal(TimestampMixin, Base):
    __tablename__ = "trade_proposals"
    __table_args__ = (
        CheckConstraint("energy_kwh > 0", name="ck_prop_energy"),
        CheckConstraint("price_per_kwh > 0", name="ck_prop_price"),
        CheckConstraint("seller_community_id <> buyer_community_id", name="ck_prop_distinct"),
        CheckConstraint("status in ('proposed','accepted','rejected','cancelled')", name="ck_prop_status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    offer_id: Mapped[int] = mapped_column(ForeignKey("marketplace_offers.id", ondelete="CASCADE"), index=True)
    requirement_id: Mapped[int | None] = mapped_column(
        ForeignKey("energy_requirements.id", ondelete="SET NULL"), index=True
    )
    seller_community_id: Mapped[int] = mapped_column(ForeignKey("communities.id", ondelete="CASCADE"), index=True)
    buyer_community_id: Mapped[int] = mapped_column(ForeignKey("communities.id", ondelete="CASCADE"), index=True)
    proposed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    energy_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    price_per_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    delivery_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    delivery_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    match_score: Mapped[float | None] = mapped_column(Float)
    match_explanation: Mapped[dict] = mapped_column(JSON, default=dict)
    seller_decision: Mapped[str | None] = mapped_column(String(16))  # accepted | rejected
    buyer_decision: Mapped[str | None] = mapped_column(String(16))
    seller_decided_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    buyer_decided_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(16), default="proposed", nullable=False)
    message: Mapped[str] = mapped_column(Text, default="")

    seller: Mapped["Community"] = relationship(foreign_keys=[seller_community_id], lazy="joined")  # noqa: F821
    buyer: Mapped["Community"] = relationship(foreign_keys=[buyer_community_id], lazy="joined")  # noqa: F821


class Trade(TimestampMixin, Base):
    __tablename__ = "trades"
    __table_args__ = (
        CheckConstraint("energy_kwh > 0", name="ck_trade_energy"),
        CheckConstraint("seller_community_id <> buyer_community_id", name="ck_trade_distinct"),
        CheckConstraint(
            "status in ('accepted','awaiting_verification','verified','settlement_pending',"
            "'settled','cancelled','failed')",
            name="ck_trade_status",
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    proposal_id: Mapped[int] = mapped_column(ForeignKey("trade_proposals.id", ondelete="RESTRICT"), unique=True)
    seller_community_id: Mapped[int] = mapped_column(ForeignKey("communities.id", ondelete="RESTRICT"), index=True)
    buyer_community_id: Mapped[int] = mapped_column(ForeignKey("communities.id", ondelete="RESTRICT"), index=True)
    energy_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    price_per_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    total_value: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    delivery_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    delivery_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="accepted", nullable=False, index=True)
    # True whenever any step (verification, settlement) is simulated. Never cleared by simulation.
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # SHA-256 of the canonical agreed terms; anchored on-chain when blockchain is enabled
    terms_hash: Mapped[str] = mapped_column(String(66), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    seller: Mapped["Community"] = relationship(foreign_keys=[seller_community_id], lazy="joined")  # noqa: F821
    buyer: Mapped["Community"] = relationship(foreign_keys=[buyer_community_id], lazy="joined")  # noqa: F821
    events: Mapped[list["TradeStatusEvent"]] = relationship(
        order_by="TradeStatusEvent.id", cascade="all, delete-orphan"
    )


class TradeStatusEvent(Base):
    __tablename__ = "trade_status_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    trade_id: Mapped[int] = mapped_column(ForeignKey("trades.id", ondelete="CASCADE"), index=True)
    from_status: Mapped[str | None] = mapped_column(String(32))
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    note: Mapped[str] = mapped_column(Text, default="")
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TradeVerification(TimestampMixin, Base):
    __tablename__ = "trade_verifications"
    __table_args__ = (
        CheckConstraint("method in ('simulated','meter_data','external_authority')", name="ck_verif_method"),
        CheckConstraint("delivered_kwh >= 0", name="ck_verif_kwh"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    trade_id: Mapped[int] = mapped_column(ForeignKey("trades.id", ondelete="CASCADE"), index=True)
    method: Mapped[str] = mapped_column(String(32), nullable=False)
    delivered_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False)
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    evidence_hash: Mapped[str] = mapped_column(String(66), nullable=False)
    verified_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class SettlementRecord(TimestampMixin, Base):
    __tablename__ = "settlement_records"
    __table_args__ = (
        CheckConstraint("status in ('pending','settled','failed')", name="ck_settle_status"),
        CheckConstraint("method in ('simulated','payment_gateway','offline_manual')", name="ck_settle_method"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    trade_id: Mapped[int] = mapped_column(ForeignKey("trades.id", ondelete="CASCADE"), index=True)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    method: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False)
    # Only populated when a real provider returned a reference
    provider_reference: Mapped[str | None] = mapped_column(String(128))
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
