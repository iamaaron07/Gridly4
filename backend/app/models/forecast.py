from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models._mixins import TimestampMixin


class Forecast(TimestampMixin, Base):
    __tablename__ = "forecasts"
    __table_args__ = (CheckConstraint("target in ('demand','solar')", name="ck_forecast_target"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    community_id: Mapped[int] = mapped_column(ForeignKey("communities.id", ondelete="CASCADE"), index=True)
    target: Mapped[str] = mapped_column(String(16), nullable=False)
    model_name: Mapped[str] = mapped_column(String(64), nullable=False)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    horizon_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    start_ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # simulated | historical: whether training data was simulated demo data or real imported data
    data_basis: Mapped[str] = mapped_column(String(16), nullable=False)
    # [{"ts": iso, "value": float, "lower": float, "upper": float}]
    points: Mapped[list] = mapped_column(JSON, nullable=False)
    evaluation_id: Mapped[int | None] = mapped_column(ForeignKey("forecast_evaluations.id", ondelete="SET NULL"))


class ForecastEvaluation(TimestampMixin, Base):
    __tablename__ = "forecast_evaluations"
    id: Mapped[int] = mapped_column(primary_key=True)
    community_id: Mapped[int] = mapped_column(ForeignKey("communities.id", ondelete="CASCADE"), index=True)
    target: Mapped[str] = mapped_column(String(16), nullable=False)
    model_name: Mapped[str] = mapped_column(String(64), nullable=False)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    mae: Mapped[float] = mapped_column(Float, nullable=False)
    rmse: Mapped[float] = mapped_column(Float, nullable=False)
    mape: Mapped[float | None] = mapped_column(Float)
    n_train: Mapped[int] = mapped_column(Integer, nullable=False)
    n_test: Mapped[int] = mapped_column(Integer, nullable=False)
    test_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    test_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # all candidate models and their scores, so the selection is auditable
    candidates: Mapped[list] = mapped_column(JSON, default=list)
    selected: Mapped[bool] = mapped_column(default=True)
