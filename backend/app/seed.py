"""Seed reference data and (optionally) clearly-labelled demo data.

Usage (from backend/):
    python -m app.seed              # roles, defaults, integrations, demo data if DEMO_MODE=true
    python -m app.seed --reset      # wipe ALL tables first (development only!)
    python -m app.seed --no-demo    # reference data only

Demo communities are fictional, named with a "(Demo)" suffix, flagged is_demo,
and all their energy readings are stored with source='simulated'. Demo users
use reserved example.com addresses.
"""
from __future__ import annotations

import argparse
import logging
import time
from datetime import UTC, datetime, timedelta

from zoneinfo import ZoneInfo

from sqlalchemy import select, text

import app  # noqa: F401
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, get_engine
from app.core.security import hash_password
from app.models import (
    Battery,
    Community,
    CommunityMembership,
    EmissionFactor,
    EnergyMeter,
    EnergyRequirement,
    MarketplaceOffer,
    PricingConfiguration,
    Role,
    SolarSystem,
    User,
    Building,
)
from app.services import integrations as integ
from app.services import trade_lifecycle as tl
from ai_engine.forecasting import summarise_net
from app.services import battery as battery_svc
from app.services.energy_data import hourly_frame
from app.services.forecasting import latest_forecast, run_forecast
from app.services.simulation import generate_for_community
from integrations.timegrid import LOCAL_TZ

log = logging.getLogger("gridly4.seed")
DEMO_PASSWORD = "Demo@1234"

ROLES = [
    ("platform_admin", "Full platform administration", 100),
    ("community_admin", "Manages a community, members, settings and trading", 40),
    ("energy_manager", "Publishes offers/requirements and manages trades", 30),
    ("member", "Views community data and runs forecasts", 20),
    ("viewer", "Read-only access to community data", 10),
]

DEMO_COMMUNITIES = [
    # name, type, city, region, lat, lon, zone, units, solar_kw, battery_kwh, retail, export
    ("Sunrise Residency (Demo)", "residential", "Pune", "Maharashtra", 18.5590, 73.7868, "PUNE-WEST", 240, 260, 200, 8.5, 3.2),
    ("Greenfield Institute Campus (Demo)", "campus", "Pune", "Maharashtra", 18.5204, 73.8567, "PUNE-CENTRAL", 30, 1100, 500, 9.0, 3.0),
    ("Lakeside Business Park (Demo)", "commercial", "Pune", "Maharashtra", 18.5793, 73.7389, "PUNE-WEST", 12, 120, None, 10.5, 3.0),
    ("Riverbend Apartments (Demo)", "residential", "Pune", "Maharashtra", 18.5089, 73.9260, "PUNE-EAST", 400, 110, None, 8.5, 3.2),
    ("Hilltop Solar Society (Demo)", "residential", "Lonavala", "Maharashtra", 18.7546, 73.4062, "PUNE-RURAL", 150, 340, 150, 8.0, 3.0),
    ("Metro Tech Hub (Demo)", "commercial", "Bengaluru", "Karnataka", 12.9716, 77.5946, "BLR-SOUTH", 10, 450, None, 11.0, 3.5),
]


def reset(engine) -> None:
    with engine.begin() as conn:
        names = ", ".join(t.name for t in reversed(Base.metadata.sorted_tables))
        conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))


def seed_reference(db) -> None:
    for name, desc, level in ROLES:
        if db.execute(select(Role).where(Role.name == name)).scalar_one_or_none() is None:
            db.add(Role(name=name, description=desc, level=level))
    if db.execute(select(EmissionFactor).where(EmissionFactor.is_default.is_(True))).scalar_one_or_none() is None:
        s = get_settings()
        db.add(EmissionFactor(region="default", kg_co2_per_kwh=s.default_emission_factor_kg_per_kwh,
                              source=s.default_emission_factor_source, is_default=True))
    if db.execute(select(PricingConfiguration).where(PricingConfiguration.community_id.is_(None))).scalar_one_or_none() is None:
        db.add(PricingConfiguration(name="Platform default", community_id=None))
    db.flush()
    integ.sync_registry(db)
    db.commit()


def _role(db, name):
    return db.execute(select(Role.id).where(Role.name == name)).scalar_one()


def _user(db, email, name, platform_admin=False):
    u = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if u:
        return u
    u = User(email=email, full_name=name, password_hash=hash_password(DEMO_PASSWORD), is_demo=True,
             platform_role_id=_role(db, "platform_admin") if platform_admin else None)
    db.add(u)
    db.flush()
    return u


def seed_demo(db) -> None:
    if db.execute(select(Community).where(Community.is_demo.is_(True))).first():
        log.info("Demo communities already exist; skipping demo seed.")
        return
    t0 = time.time()
    admin = _user(db, "admin@demo.example.com", "Demo Platform Admin", platform_admin=True)
    viewer = _user(db, "viewer@demo.example.com", "Demo Read-only Viewer")
    communities: list[Community] = []
    managers: list[User] = []
    for i, (name, ctype, city, region, lat, lon, zone, units, solar, bat, retail, export) in enumerate(DEMO_COMMUNITIES):
        slug = name.split()[0].lower()
        c = Community(code=f"DEMO-{i + 1:02d}", name=name, community_type=ctype, city=city, region=region,
                      latitude=lat, longitude=lon, grid_zone=zone, num_units=units, solar_capacity_kw=solar,
                      retail_tariff_per_kwh=retail, export_tariff_per_kwh=export, currency="INR", is_demo=True,
                      description=f"Fictional demonstration {ctype} community. All energy data is simulated.",
                      preferences={"max_distance_km": 200} | ({"renewable_only": True} if ctype == "campus" else {}),
                      created_by_id=admin.id)
        db.add(c)
        db.flush()
        mgr = _user(db, f"manager.{slug}@demo.example.com", f"Demo Manager – {name.replace(' (Demo)', '')}")
        db.add(CommunityMembership(user_id=mgr.id, community_id=c.id, role_id=_role(db, "community_admin")))
        db.add(SolarSystem(community_id=c.id, name="Rooftop PV array", capacity_kw=solar, data_source="simulated",
                           integration_key="inverter_simulated"))
        db.add(EnergyMeter(community_id=c.id, serial=f"SIM-{c.code}-NET", meter_type="net", data_source="simulated",
                           integration_key="smart_meter_simulated"))
        for b in range(min(3, max(1, units // 100))):
            db.add(Building(community_id=c.id, name=f"Block {chr(65 + b)}", building_type=ctype, units=max(1, units // 3)))
        if bat:
            db.add(Battery(community_id=c.id, name="Community battery (simulated)", capacity_kwh=bat,
                           max_charge_kw=bat / 2, max_discharge_kw=bat / 2, round_trip_efficiency=0.9,
                           min_soc_pct=10, data_source="simulated"))
        db.flush()
        generate_for_community(db, c, days=120)
        communities.append(c)
        managers.append(mgr)
    sunrise, campus, lakeside, riverbend, hilltop, metro = communities
    member = _user(db, "member.sunrise@demo.example.com", "Demo Resident – Sunrise")
    db.add(CommunityMembership(user_id=member.id, community_id=sunrise.id, role_id=_role(db, "member")))
    for c in (sunrise, lakeside):
        db.add(CommunityMembership(user_id=viewer.id, community_id=c.id, role_id=_role(db, "viewer")))
    db.commit()
    log.info("Demo communities and %d days of simulated readings created in %.1fs", 120, time.time() - t0)

    local_midnight = datetime.now(ZoneInfo(LOCAL_TZ)).replace(hour=0, minute=0, second=0, microsecond=0)
    day = lambda d, h: (local_midnight + timedelta(days=d, hours=h)).astimezone(UTC)  # noqa: E731
    now_utc = datetime.now(UTC)
    _ts = lambda iso: datetime.fromisoformat(iso)  # noqa: E731

    def offer(c, kwh, price, s, e, minp=None, renewable=True, status="open"):
        o = MarketplaceOffer(community_id=c.id, created_by_id=managers[communities.index(c)].id, energy_kwh=kwh,
                             remaining_kwh=kwh, price_per_kwh=price, min_price_per_kwh=minp, window_start=s, window_end=e,
                             renewable=renewable, status=status, is_demo=True, notes="Demo offer")
        db.add(o)
        db.flush()
        return o

    def req(c, kwh, maxp, s, e, renewable_only=False):
        r = EnergyRequirement(community_id=c.id, created_by_id=managers[communities.index(c)].id, energy_kwh=kwh,
                              remaining_kwh=kwh, max_price_per_kwh=maxp, window_start=s, window_end=e,
                              renewable_only=renewable_only, status="open", is_demo=True, notes="Demo requirement")
        db.add(r)
        db.flush()
        return r

    # Every demo listing and trade is sized from the community's own (simulated) data, so the
    # marketplace never advertises surplus or need that the community's data does not show.
    def actual_net(c, s, e) -> float:
        df = hourly_frame(db, c.id, s, e)
        return float(df["net"].sum()) if not df.empty else 0.0

    def forecast_net(c, s, e) -> tuple[float, float]:
        d, g = latest_forecast(db, c.id, "demand"), latest_forecast(db, c.id, "solar")
        net = summarise_net([p for p in d.points if s <= _ts(p["ts"]) < e], [p for p in g.points if s <= _ts(p["ts"]) < e])
        return net["surplus_kwh"], net["deficit_kwh"]

    # ---- historical trades (delivery in the past, inside the simulated data range) ----
    from app.models import Trade
    hist = [
        (campus, lakeside, 6.2, -20, "settled"), (hilltop, riverbend, 5.8, -14, "settled"),
        (sunrise, lakeside, 6.0, -9, "settled"), (campus, riverbend, 6.1, -6, "verified"),
        (hilltop, lakeside, 6.4, -4, "cancelled"), (sunrise, riverbend, 5.9, -2, "awaiting_verification"),
        (campus, lakeside, 6.3, -1, "accepted"),
    ]
    for seller, buyer, price, d, final in hist:
        s, e = day(d, 11), day(d, 15)
        kwh = round(min(actual_net(seller, s, e), -actual_net(buyer, s, e)) * 0.7, 0)
        if kwh < 20:
            log.info("Skipping historical demo trade %s→%s on day %d: insufficient simulated surplus", seller.name, buyer.name, d)
            continue
        o = offer(seller, kwh, price, s, e, minp=price - 0.5)
        r = req(buyer, kwh, price + 1.0, s, e)
        sm, bm = managers[communities.index(seller)], managers[communities.index(buyer)]
        p = tl.create_proposal(db, sm, o.id, r.id, None, kwh, price, s, e, "Demo historical trade")
        db.flush()
        tl.decide_proposal(db, bm, p, True)
        db.flush()
        t = db.execute(select(Trade).where(Trade.proposal_id == p.id)).scalar_one()
        if final == "cancelled":
            tl.cancel_trade(db, sm, t, "Demo: buyer's demand dropped")
        elif final != "accepted":
            tl.start_verification(db, sm, t)
            if final in ("verified", "settled"):
                tl.verify(db, bm, t)
            if final == "settled":
                tl.initiate_settlement(db, sm, t)
                tl.complete_settlement(db, sm, t)
        for row in (o, r):
            if row.status == "open":
                row.status = "closed"
        db.commit()

    # ---- forecasts (72 h so tomorrow and the day after are covered) ----
    for c in communities:
        for target in ("demand", "solar"):
            run_forecast(db, c, target, 72)
        db.commit()

    # ---- open marketplace, sized from forecasts ----
    plan = [
        ("offer", campus, 1, 10, 16, 6.0, 5.4, True), ("offer", hilltop, 1, 10, 15, 5.7, 5.2, True),
        ("offer", sunrise, 1, 11, 15, 6.2, None, True), ("offer", campus, 2, 10, 16, 6.4, 5.8, True),
        ("offer", metro, 1, 10, 16, 6.8, None, True),
        ("req", lakeside, 1, 11, 16, 7.0, None, False), ("req", riverbend, 1, 10, 14, 6.5, None, False),
        ("req", lakeside, 1, 18, 21, 7.8, None, False), ("req", riverbend, 2, 11, 15, 6.6, None, True),
    ]
    for kind, c, dd, h0, h1, price, minp, flag in plan:
        s, e = day(dd, h0), day(dd, h1)
        surplus, deficit = forecast_net(c, s, e)
        qty = round((surplus if kind == "offer" else deficit) * 0.8, 0)
        if qty < 20:
            log.info("No demo %s for %s on day +%d: forecast shows too little %s", kind, c.name, dd,
                     "surplus" if kind == "offer" else "deficit")
            continue
        if kind == "offer":
            offer(c, qty, price, s, e, minp=minp, renewable=flag)
        else:
            req(c, qty, price, s, e, renewable_only=flag)
    # Evening battery offer: Sunrise sells part of its currently usable (simulated) battery energy
    bat = battery_svc.overview(db, sunrise, now_utc - timedelta(days=1), now_utc)["batteries"]
    if bat and (bat[0]["estimated_available_kwh"] or 0) > 20:
        offer(sunrise, round(bat[0]["estimated_available_kwh"] * 0.6, 0), 7.5, day(1, 18), day(1, 21), renewable=False)
    db.commit()
    # A pending proposal awaiting the buyer's decision (if a compatible pair exists)
    from app.services.matching import matches_for_community
    pending = [m for m in matches_for_community(db, riverbend.id) if m.buyer_id == riverbend.id]
    if pending:
        m = pending[0]
        seller_mgr = managers[[c.id for c in communities].index(m.seller_id)]
        tl.create_proposal(db, seller_mgr, m.offer_id, m.requirement_id, None, round(m.matched_kwh * 0.8, 0),
                           m.proposed_price_per_kwh, None, None, "Demo: proposal awaiting Riverbend's decision")
        db.commit()
    log.info("Demo seed complete in %.1fs", time.time() - t0)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="TRUNCATE all tables first (development only)")
    ap.add_argument("--no-demo", action="store_true")
    args = ap.parse_args()
    engine = get_engine()
    if args.reset:
        if get_settings().environment == "production":
            raise SystemExit("Refusing to reset in production")
        reset(engine)
    db = SessionLocal()
    try:
        seed_reference(db)
        if get_settings().demo_mode and not args.no_demo:
            seed_demo(db)
    finally:
        db.close()


if __name__ == "__main__":
    main()
