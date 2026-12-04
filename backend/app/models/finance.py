from datetime import datetime

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models._mixins import TimestampMixin


class PricingConfiguration(TimestampMixin, Base):
    """Parameters for the dynamic pricing engine. community_id NULL = platform default."""

    __tablename__ = "pricing_configurations"
    __table_args__ = (
        CheckConstraint("floor_price_per_kwh > 0 and cap_price_per_kwh > floor_price_per_kwh", name="ck_price_bounds"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    community_id: Mapped[int | None] = mapped_column(
        ForeignKey("communities.id", ondelete="CASCADE"), unique=True, index=True
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    peak_hours: Mapped[list] = mapped_column(JSON, default=lambda: [18, 19, 20, 21, 22])
    offpeak_hours: Mapped[list] = mapped_column(JSON, default=lambda: [0, 1, 2, 3, 4, 5])
    peak_multiplier: Mapped[float] = mapped_column(Float, default=1.15)
    offpeak_multiplier: Mapped[float] = mapped_column(Float, default=0.9)
    solar_hours_multiplier: Mapped[float] = mapped_column(Float, default=0.95)
    supply_demand_sensitivity: Mapped[float] = mapped_column(Float, default=0.25)
    battery_adjustment: Mapped[float] = mapped_column(Float, default=0.03)
    floor_price_per_kwh: Mapped[float] = mapped_column(Float, default=2.5)
    cap_price_per_kwh: Mapped[float] = mapped_column(Float, default=12.0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class FinancialRecord(TimestampMixin, Base):
    """Monetary events. Grid costs are derived from readings×tariffs; this table holds
    transaction-like entries (trade purchases/sales, imported bills)."""

    __tablename__ = "financial_records"
    __table_args__ = (
        CheckConstraint(
            "record_type in ('trade_purchase','trade_sale','grid_bill','export_credit','adjustment')",
            name="ck_fin_type",
        ),
        CheckConstraint("nature in ('actual','estimated','simulated')", name="ck_fin_nature"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    community_id: Mapped[int] = mapped_column(ForeignKey("communities.id", ondelete="CASCADE"), index=True)
    trade_id: Mapped[int | None] = mapped_column(ForeignKey("trades.id", ondelete="SET NULL"), index=True)
    record_type: Mapped[str] = mapped_column(String(32), nullable=False)
    nature: Mapped[str] = mapped_column(String(16), nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)  # positive = money out for purchases
    energy_kwh: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, default="")


class EmissionFactor(TimestampMixin, Base):
    __tablename__ = "emission_factors"
    id: Mapped[int] = mapped_column(primary_key=True)
    region: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    kg_co2_per_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    source: Mapped[str] = mapped_column(Text, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)


class CarbonCalculation(TimestampMixin, Base):
    """Snapshot of a carbon calculation, persisted so reports are reproducible."""

    __tablename__ = "carbon_calculations"
    id: Mapped[int] = mapped_column(primary_key=True)
    community_id: Mapped[int] = mapped_column(ForeignKey("communities.id", ondelete="CASCADE"), index=True)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    renewable_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    shared_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    avoided_kg_co2: Mapped[float] = mapped_column(Float, nullable=False)
    emission_factor: Mapped[float] = mapped_column(Float, nullable=False)
    factor_source: Mapped[str] = mapped_column(Text, nullable=False)
    assumptions: Mapped[dict] = mapped_column(JSON, default=dict)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)  # never set true without a verifier
