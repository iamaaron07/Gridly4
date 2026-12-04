from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models._mixins import TimestampMixin

_SOURCE_CK = "source in ('simulated','csv_import','live','manual')"


class EnergyMeter(TimestampMixin, Base):
    __tablename__ = "energy_meters"
    __table_args__ = (CheckConstraint("meter_type in ('consumption','generation','net')", name="ck_meter_type"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    community_id: Mapped[int] = mapped_column(ForeignKey("communities.id", ondelete="CASCADE"), index=True)
    building_id: Mapped[int | None] = mapped_column(ForeignKey("buildings.id", ondelete="SET NULL"))
    serial: Mapped[str] = mapped_column(String(64), nullable=False)
    meter_type: Mapped[str] = mapped_column(String(16), nullable=False)
    data_source: Mapped[str] = mapped_column(String(16), default="simulated")
    integration_key: Mapped[str | None] = mapped_column(String(64))


class EnergyReading(Base):
    """Raw meter-level interval reading (from CSV import, an adapter or the simulator)."""

    __tablename__ = "energy_readings"
    __table_args__ = (
        UniqueConstraint("meter_id", "ts", name="uq_reading_meter_ts"),
        CheckConstraint(_SOURCE_CK, name="ck_reading_source"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    meter_id: Mapped[int] = mapped_column(ForeignKey("energy_meters.id", ondelete="CASCADE"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    value_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)


class ConsumptionRecord(Base):
    """Hourly community-level consumption (aggregated)."""

    __tablename__ = "consumption_records"
    __table_args__ = (
        UniqueConstraint("community_id", "ts", name="uq_consumption_comm_ts"),
        CheckConstraint("kwh >= 0", name="ck_consumption_nonneg"),
        CheckConstraint(_SOURCE_CK, name="ck_consumption_source"),
        Index("ix_consumption_comm_ts", "community_id", "ts"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    community_id: Mapped[int] = mapped_column(ForeignKey("communities.id", ondelete="CASCADE"), nullable=False)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    kwh: Mapped[float] = mapped_column(Float, nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)


class SolarSystem(TimestampMixin, Base):
    __tablename__ = "solar_systems"
    __table_args__ = (CheckConstraint("capacity_kw > 0", name="ck_solar_capacity"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    community_id: Mapped[int] = mapped_column(ForeignKey("communities.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    capacity_kw: Mapped[float] = mapped_column(Float, nullable=False)
    install_date: Mapped[date | None] = mapped_column(Date)
    data_source: Mapped[str] = mapped_column(String(16), default="simulated")
    integration_key: Mapped[str | None] = mapped_column(String(64))


class GenerationRecord(Base):
    """Hourly community-level solar generation (aggregated)."""

    __tablename__ = "generation_records"
    __table_args__ = (
        UniqueConstraint("community_id", "ts", name="uq_generation_comm_ts"),
        CheckConstraint("kwh >= 0", name="ck_generation_nonneg"),
        CheckConstraint(_SOURCE_CK, name="ck_generation_source"),
        Index("ix_generation_comm_ts", "community_id", "ts"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    community_id: Mapped[int] = mapped_column(ForeignKey("communities.id", ondelete="CASCADE"), nullable=False)
    solar_system_id: Mapped[int | None] = mapped_column(ForeignKey("solar_systems.id", ondelete="SET NULL"))
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    kwh: Mapped[float] = mapped_column(Float, nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)


class Battery(TimestampMixin, Base):
    __tablename__ = "batteries"
    __table_args__ = (
        CheckConstraint("capacity_kwh > 0", name="ck_battery_capacity"),
        CheckConstraint("round_trip_efficiency > 0 and round_trip_efficiency <= 1", name="ck_battery_eff"),
        CheckConstraint("min_soc_pct >= 0 and min_soc_pct < 100", name="ck_battery_minsoc"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    community_id: Mapped[int] = mapped_column(ForeignKey("communities.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    capacity_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    max_charge_kw: Mapped[float] = mapped_column(Float, nullable=False)
    max_discharge_kw: Mapped[float] = mapped_column(Float, nullable=False)
    round_trip_efficiency: Mapped[float] = mapped_column(Float, default=0.9)
    min_soc_pct: Mapped[float] = mapped_column(Float, default=10.0)
    data_source: Mapped[str] = mapped_column(String(16), default="simulated")
    # Gridly4 never controls hardware unless an adapter explicitly supports it.
    hardware_control_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class BatteryReading(Base):
    __tablename__ = "battery_readings"
    __table_args__ = (
        UniqueConstraint("battery_id", "ts", name="uq_battery_reading"),
        CheckConstraint("soc_pct >= 0 and soc_pct <= 100", name="ck_soc_range"),
        CheckConstraint(_SOURCE_CK, name="ck_battery_reading_source"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    battery_id: Mapped[int] = mapped_column(ForeignKey("batteries.id", ondelete="CASCADE"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    soc_pct: Mapped[float] = mapped_column(Float, nullable=False)
    charge_kwh: Mapped[float] = mapped_column(Float, default=0.0)
    discharge_kwh: Mapped[float] = mapped_column(Float, default=0.0)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
