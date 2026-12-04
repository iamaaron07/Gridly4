from __future__ import annotations

from datetime import datetime

from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ai_engine.pricing import PricingConfig, suggest_price
from integrations.timegrid import LOCAL_TZ
from app.models import Battery, Community, EnergyRequirement, MarketplaceOffer, PricingConfiguration


def get_config(db: Session, community_id: int | None) -> PricingConfiguration:
    cfg = None
    if community_id is not None:
        cfg = db.execute(select(PricingConfiguration).where(PricingConfiguration.community_id == community_id,
                                                            PricingConfiguration.is_active.is_(True))).scalar_one_or_none()
    if cfg is None:
        cfg = db.execute(select(PricingConfiguration).where(PricingConfiguration.community_id.is_(None))).scalar_one_or_none()
    if cfg is None:
        cfg = PricingConfiguration(name="Built-in default", peak_hours=[18, 19, 20, 21, 22],
                                   offpeak_hours=[0, 1, 2, 3, 4, 5], peak_multiplier=1.15, offpeak_multiplier=0.9,
                                   solar_hours_multiplier=0.95, supply_demand_sensitivity=0.25,
                                   battery_adjustment=0.03, floor_price_per_kwh=2.5, cap_price_per_kwh=12.0)
    return cfg


def to_engine(cfg: PricingConfiguration) -> PricingConfig:
    return PricingConfig(list(cfg.peak_hours), list(cfg.offpeak_hours), cfg.peak_multiplier, cfg.offpeak_multiplier,
                         cfg.solar_hours_multiplier, cfg.supply_demand_sensitivity, cfg.battery_adjustment,
                         cfg.floor_price_per_kwh, cfg.cap_price_per_kwh)


def suggest(db: Session, seller: Community, window_start: datetime, window_end: datetime,
            buyer: Community | None = None) -> dict:
    supply = db.execute(select(func.coalesce(func.sum(MarketplaceOffer.remaining_kwh), 0)).where(
        MarketplaceOffer.status == "open", MarketplaceOffer.window_start < window_end,
        MarketplaceOffer.window_end > window_start)).scalar_one()
    demand = db.execute(select(func.coalesce(func.sum(EnergyRequirement.remaining_kwh), 0)).where(
        EnergyRequirement.status == "open", EnergyRequirement.window_start < window_end,
        EnergyRequirement.window_end > window_start)).scalar_one()
    has_bat = db.execute(select(func.count(Battery.id)).where(Battery.community_id == seller.id)).scalar_one() > 0
    cfg = get_config(db, seller.id)
    retail = buyer.retail_tariff_per_kwh if buyer else seller.retail_tariff_per_kwh
    # use local hour (IST) of window start
    hour = window_start.astimezone(ZoneInfo(LOCAL_TZ)).hour
    res = suggest_price(hour=hour, export_tariff=seller.export_tariff_per_kwh, retail_tariff=retail,
                        open_supply_kwh=float(supply), open_demand_kwh=float(demand), seller_has_battery=has_bat,
                        cfg=to_engine(cfg))
    res["config_name"] = cfg.name
    res["inputs"] = {"seller": seller.name, "buyer": buyer.name if buyer else None,
                     "window_start": window_start.isoformat(), "window_end": window_end.isoformat(),
                     "local_hour": hour, "open_supply_kwh": float(supply), "open_demand_kwh": float(demand)}
    return res
