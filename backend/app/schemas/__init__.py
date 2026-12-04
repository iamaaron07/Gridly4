"""Request/response schemas (Pydantic v2)."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

CommunityTypeLit = Literal["residential", "campus", "commercial", "industrial", "mixed"]
CommunityRoleLit = Literal["community_admin", "energy_manager", "member", "viewer"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- auth
class RegisterIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def strong(cls, v: str) -> str:
        if not any(ch.isdigit() for ch in v) or not any(ch.isalpha() for ch in v):
            raise ValueError("Password must contain letters and numbers")
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class MembershipOut(BaseModel):
    community_id: int
    community_name: str
    community_code: str
    role: str
    is_demo: bool


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    is_active: bool
    is_platform_admin: bool
    is_demo: bool
    created_at: datetime


class MeOut(UserOut):
    memberships: list[MembershipOut]


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: MeOut


# ---------------------------------------------------------------- communities
class Preferences(BaseModel):
    max_distance_km: float | None = Field(default=None, gt=0, le=5000)
    same_grid_zone_only: bool = False
    renewable_only: bool = False
    min_price: float | None = Field(default=None, gt=0)
    max_price: float | None = Field(default=None, gt=0)


class CommunityBase(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    community_type: CommunityTypeLit
    description: str = Field(default="", max_length=2000)
    city: str = Field(min_length=2, max_length=80)
    region: str = Field(default="", max_length=80)
    country: str = Field(default="India", max_length=80)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    grid_zone: str = Field(default="", max_length=40)
    num_units: int = Field(ge=1, le=100000)
    solar_capacity_kw: float = Field(ge=0, le=1_000_000)
    retail_tariff_per_kwh: float = Field(gt=0, le=100)
    export_tariff_per_kwh: float = Field(ge=0, le=100)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    emission_factor_kg_per_kwh: float | None = Field(default=None, gt=0, le=2)
    preferences: Preferences = Preferences()


class CommunityCreate(CommunityBase):
    battery_capacity_kwh: float | None = Field(default=None, gt=0, le=1_000_000)
    generate_demo_data: bool = False


class CommunityUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    city: str | None = None
    region: str | None = None
    grid_zone: str | None = None
    num_units: int | None = Field(default=None, ge=1)
    solar_capacity_kw: float | None = Field(default=None, ge=0)
    retail_tariff_per_kwh: float | None = Field(default=None, gt=0)
    export_tariff_per_kwh: float | None = Field(default=None, ge=0)
    emission_factor_kg_per_kwh: float | None = Field(default=None, gt=0, le=2)
    preferences: Preferences | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class CommunityOut(ORM):
    id: int
    code: str
    name: str
    community_type: str
    description: str
    city: str
    region: str
    country: str
    latitude: float | None
    longitude: float | None
    grid_zone: str
    num_units: int
    solar_capacity_kw: float
    retail_tariff_per_kwh: float
    export_tariff_per_kwh: float
    currency: str
    emission_factor_kg_per_kwh: float | None
    preferences: dict
    is_demo: bool
    created_at: datetime


class MemberAdd(BaseModel):
    email: EmailStr
    role: CommunityRoleLit = "member"


class MemberRoleUpdate(BaseModel):
    role: CommunityRoleLit


class BatteryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    capacity_kwh: float = Field(gt=0, le=1_000_000)
    max_charge_kw: float = Field(gt=0)
    max_discharge_kw: float = Field(gt=0)
    round_trip_efficiency: float = Field(default=0.9, gt=0, le=1)
    min_soc_pct: float = Field(default=10, ge=0, lt=100)


class BuildingCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    building_type: str = Field(default="residential", max_length=40)
    units: int = Field(default=1, ge=1)


# ---------------------------------------------------------------- marketplace
class _Window(BaseModel):
    window_start: datetime
    window_end: datetime

    @model_validator(mode="after")
    def check_window(self):
        if self.window_start.tzinfo is None or self.window_end.tzinfo is None:
            raise ValueError("Window timestamps must include a timezone offset")
        if self.window_end <= self.window_start:
            raise ValueError("window_end must be after window_start")
        if (self.window_end - self.window_start).days > 31:
            raise ValueError("Window may not exceed 31 days")
        return self


class OfferCreate(_Window):
    community_id: int
    energy_kwh: float = Field(gt=0, le=10_000_000)
    price_per_kwh: float = Field(gt=0, le=100)
    min_price_per_kwh: float | None = Field(default=None, gt=0, le=100)
    renewable: bool = True
    notes: str = Field(default="", max_length=1000)
    status: Literal["draft", "open"] = "open"

    @model_validator(mode="after")
    def check_min(self):
        if self.min_price_per_kwh is not None and self.min_price_per_kwh > self.price_per_kwh:
            raise ValueError("Minimum price cannot exceed the asking price")
        return self


class RequirementCreate(_Window):
    community_id: int
    energy_kwh: float = Field(gt=0, le=10_000_000)
    max_price_per_kwh: float = Field(gt=0, le=100)
    renewable_only: bool = False
    notes: str = Field(default="", max_length=1000)
    status: Literal["draft", "open"] = "open"


class ListingStatusUpdate(BaseModel):
    status: Literal["open", "closed", "cancelled"]


class ProposalCreate(BaseModel):
    offer_id: int
    requirement_id: int | None = None
    buyer_community_id: int | None = None
    energy_kwh: float = Field(gt=0)
    price_per_kwh: float | None = Field(default=None, gt=0)
    delivery_start: datetime | None = None
    delivery_end: datetime | None = None
    message: str = Field(default="", max_length=1000)


class VerifyIn(BaseModel):
    delivered_kwh: float | None = Field(default=None, ge=0)


class CancelIn(BaseModel):
    reason: str = Field(default="", max_length=500)


# ---------------------------------------------------------------- analytics
class ForecastRunIn(BaseModel):
    community_id: int
    target: Literal["demand", "solar"]
    horizon_hours: int = Field(default=48, ge=1, le=168)


class PriceSuggestIn(BaseModel):
    seller_community_id: int
    buyer_community_id: int | None = None
    window_start: datetime
    window_end: datetime


class PricingConfigIn(BaseModel):
    name: str = Field(default="Custom", max_length=80)
    peak_hours: list[int] = Field(default=[18, 19, 20, 21, 22])
    offpeak_hours: list[int] = Field(default=[0, 1, 2, 3, 4, 5])
    peak_multiplier: float = Field(default=1.15, gt=0, le=3)
    offpeak_multiplier: float = Field(default=0.9, gt=0, le=3)
    solar_hours_multiplier: float = Field(default=0.95, gt=0, le=3)
    supply_demand_sensitivity: float = Field(default=0.25, ge=0, le=1)
    battery_adjustment: float = Field(default=0.03, ge=0, le=0.5)
    floor_price_per_kwh: float = Field(default=2.5, gt=0)
    cap_price_per_kwh: float = Field(default=12.0, gt=0)

    @model_validator(mode="after")
    def check(self):
        if self.cap_price_per_kwh <= self.floor_price_per_kwh:
            raise ValueError("Cap must exceed floor")
        for h in self.peak_hours + self.offpeak_hours:
            if not 0 <= h <= 23:
                raise ValueError("Hours must be 0–23")
        return self


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    community_id: int | None = None


class AdminUserUpdate(BaseModel):
    is_active: bool | None = None
    is_platform_admin: bool | None = None
