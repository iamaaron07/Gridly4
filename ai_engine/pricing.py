"""Transparent dynamic price suggestion (rule-based, not a market tariff).

price = base × time_of_day × supply_demand × battery, clamped to [floor, cap]

* base           – midpoint between the seller's export tariff and the
                   buyer-side retail tariff (the "fair split" of the spread)
* time_of_day    – configured peak / off-peak / solar-hours multiplier
* supply_demand  – 1 + sensitivity × (demand/supply − 1), bounded to [0.75, 1.25]
                   using open marketplace volumes overlapping the window
* battery        – small discount when the seller has stored energy (it can
                   firm the delivery), configurable
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

ENGINE = "rule-based-pricing@1.0.0"


@dataclass
class PricingConfig:
    peak_hours: list[int]
    offpeak_hours: list[int]
    peak_multiplier: float
    offpeak_multiplier: float
    solar_hours_multiplier: float
    supply_demand_sensitivity: float
    battery_adjustment: float
    floor: float
    cap: float


SOLAR_HOURS = set(range(10, 16))


def suggest_price(
    *,
    hour: int,
    export_tariff: float,
    retail_tariff: float,
    open_supply_kwh: float,
    open_demand_kwh: float,
    seller_has_battery: bool,
    cfg: PricingConfig,
) -> dict:
    steps = []
    base = (export_tariff + retail_tariff) / 2
    steps.append({"step": "base", "value": round(base, 4),
                  "explanation": f"Midpoint of export tariff {export_tariff:.2f} and retail tariff {retail_tariff:.2f}."})

    if hour in cfg.peak_hours:
        tod, label = cfg.peak_multiplier, "peak"
    elif hour in cfg.offpeak_hours:
        tod, label = cfg.offpeak_multiplier, "off-peak"
    elif hour in SOLAR_HOURS:
        tod, label = cfg.solar_hours_multiplier, "solar-hours"
    else:
        tod, label = 1.0, "standard"
    steps.append({"step": "time_of_day", "value": tod, "explanation": f"Hour {hour:02d}:00 is {label}."})

    if open_supply_kwh > 0 and open_demand_kwh > 0:
        ratio = open_demand_kwh / open_supply_kwh
        sd = 1 + cfg.supply_demand_sensitivity * (ratio - 1)
        sd = min(1.25, max(0.75, sd))
        sd_expl = (f"Open demand {open_demand_kwh:.0f} kWh vs supply {open_supply_kwh:.0f} kWh "
                   f"(ratio {ratio:.2f}) with sensitivity {cfg.supply_demand_sensitivity}.")
    else:
        sd = 1.0
        sd_expl = "Not enough open marketplace volume in this window; neutral factor."
    steps.append({"step": "supply_demand", "value": round(sd, 4), "explanation": sd_expl})

    bat = 1 - cfg.battery_adjustment if seller_has_battery else 1.0
    steps.append({"step": "battery", "value": round(bat, 4),
                  "explanation": "Seller has battery storage to firm delivery." if seller_has_battery else "No battery adjustment."})

    raw = base * tod * sd * bat
    price = min(cfg.cap, max(cfg.floor, raw))
    clamp_note = None
    if price != raw:
        clamp_note = f"Clamped from {raw:.2f} to configured bounds [{cfg.floor:.2f}, {cfg.cap:.2f}]."
    return {
        "suggested_price_per_kwh": round(price, 2),
        "raw_price": round(raw, 4),
        "steps": steps,
        "clamp": clamp_note,
        "formula": "base × time_of_day × supply_demand × battery, clamped to [floor, cap]",
        "engine": ENGINE,
        "disclaimer": "Suggested reference price computed by Gridly4. It is not a regulated tariff or a market-cleared price.",
        "config": asdict(cfg),
    }
