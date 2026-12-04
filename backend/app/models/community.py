from sqlalchemy import JSON, Boolean, CheckConstraint, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models._mixins import TimestampMixin


class Community(TimestampMixin, Base):
    __tablename__ = "communities"
    __table_args__ = (
        CheckConstraint(
            "community_type in ('residential','campus','commercial','industrial','mixed')",
            name="ck_community_type",
        ),
        CheckConstraint("num_units >= 1", name="ck_community_units"),
        CheckConstraint("solar_capacity_kw >= 0", name="ck_community_solar"),
        CheckConstraint("retail_tariff_per_kwh >= 0 and export_tariff_per_kwh >= 0", name="ck_tariffs"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    community_type: Mapped[str] = mapped_column(String(16), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    city: Mapped[str] = mapped_column(String(80), nullable=False)
    region: Mapped[str] = mapped_column(String(80), default="")
    country: Mapped[str] = mapped_column(String(80), default="India")
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    # Distribution network / grid zone identifier used for network compatibility in matching
    grid_zone: Mapped[str] = mapped_column(String(40), default="")
    num_units: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    solar_capacity_kw: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    retail_tariff_per_kwh: Mapped[float] = mapped_column(Float, default=8.0, nullable=False)
    export_tariff_per_kwh: Mapped[float] = mapped_column(Float, default=3.0, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    emission_factor_kg_per_kwh: Mapped[float | None] = mapped_column(Float)
    # Matching preferences, e.g. {"max_distance_km": 150, "same_grid_zone_only": false,
    # "renewable_only": true, "min_price": 4.0, "max_price": 7.5}
    preferences: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    memberships: Mapped[list["CommunityMembership"]] = relationship(
        back_populates="community", cascade="all, delete-orphan"
    )
    buildings: Mapped[list["Building"]] = relationship(back_populates="community", cascade="all, delete-orphan")


class CommunityMembership(TimestampMixin, Base):
    __tablename__ = "community_memberships"
    __table_args__ = (UniqueConstraint("user_id", "community_id", name="uq_membership"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    community_id: Mapped[int] = mapped_column(
        ForeignKey("communities.id", ondelete="CASCADE"), index=True, nullable=False
    )
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"), nullable=False)

    user: Mapped["User"] = relationship(back_populates="memberships")  # noqa: F821
    community: Mapped[Community] = relationship(back_populates="memberships")
    role: Mapped["Role"] = relationship(lazy="joined")  # noqa: F821


class Building(TimestampMixin, Base):
    __tablename__ = "buildings"
    id: Mapped[int] = mapped_column(primary_key=True)
    community_id: Mapped[int] = mapped_column(
        ForeignKey("communities.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    building_type: Mapped[str] = mapped_column(String(40), default="residential")
    units: Mapped[int] = mapped_column(Integer, default=1)

    community: Mapped[Community] = relationship(back_populates="buildings")
