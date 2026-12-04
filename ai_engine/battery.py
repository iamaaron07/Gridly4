"""Battery behaviour simulation and charge/discharge schedule suggestions.

Rule-based (greedy) logic – not ML and not hardware control:

* ``simulate_dispatch`` – self-consumption strategy over an hourly net series:
  charge from surplus, discharge into deficit, within power/energy limits
  and minimum state of charge; charging losses use sqrt(round-trip efficiency)
  on each leg.
* ``suggest_schedule`` – from a forecast, recommend charging during forecast
  surplus hours and discharging during the highest-demand deficit hours
  (peak tariff hours prioritised), sized to the energy that can actually be stored.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

ENGINE = "greedy-battery@1.0.0"


@dataclass
class BatterySpec:
    capacity_kwh: float
    max_charge_kw: float
    max_discharge_kw: float
    round_trip_efficiency: float
    min_soc_pct: float


def simulate_dispatch(net_kwh: list[float], spec: BatterySpec, start_soc_pct: float = 50.0) -> list[dict]:
    """net_kwh[i] = generation − consumption for hour i (positive = surplus)."""
    leg = math.sqrt(spec.round_trip_efficiency)
    min_e = spec.capacity_kwh * spec.min_soc_pct / 100
    energy = spec.capacity_kwh * start_soc_pct / 100
    out = []
    for net in net_kwh:
        charge = discharge = 0.0
        if net > 0:
            room = (spec.capacity_kwh - energy) / leg
            charge = min(net, spec.max_charge_kw, max(room, 0))
            energy += charge * leg
        elif net < 0:
            avail = (energy - min_e) * leg
            discharge = min(-net, spec.max_discharge_kw, max(avail, 0))
            energy -= discharge / leg
        energy = min(spec.capacity_kwh, max(0.0, energy))
        out.append({"charge_kwh": round(charge, 3), "discharge_kwh": round(discharge, 3),
                    "soc_pct": round(energy / spec.capacity_kwh * 100, 2)})
    return out


def suggest_schedule(rows: list[dict], spec: BatterySpec, current_soc_pct: float, peak_hours: list[int]) -> dict:
    """rows: [{ts, demand, solar, net}] hourly forecast."""
    leg = math.sqrt(spec.round_trip_efficiency)
    usable_now = max(0.0, (current_soc_pct - spec.min_soc_pct) / 100 * spec.capacity_kwh)
    headroom = max(0.0, (100 - current_soc_pct) / 100 * spec.capacity_kwh)

    surplus_hours = sorted([r for r in rows if r["net"] > 0], key=lambda r: r["net"], reverse=True)
    charge_plan, stored = [], 0.0
    for r in surplus_hours:
        if stored >= headroom:
            break
        kwh = min(r["net"], spec.max_charge_kw, (headroom - stored) / leg)
        if kwh <= 0.01:
            continue
        charge_plan.append({"ts": r["ts"], "kwh": round(kwh, 2),
                            "reason": f"Forecast surplus of {r['net']:.1f} kWh"})
        stored += kwh * leg

    available = (usable_now + stored) * leg
    def prio(r):
        hour = int(r["ts"][11:13])
        return (hour in peak_hours, -r["net"])
    deficit_hours = sorted([r for r in rows if r["net"] < 0], key=prio, reverse=True)
    discharge_plan, used = [], 0.0
    for r in deficit_hours:
        if used >= available:
            break
        kwh = min(-r["net"], spec.max_discharge_kw, available - used)
        if kwh <= 0.01:
            continue
        hour = int(r["ts"][11:13])
        discharge_plan.append({"ts": r["ts"], "kwh": round(kwh, 2),
                               "reason": ("Peak-tariff hour; " if hour in peak_hours else "")
                               + f"forecast deficit of {-r['net']:.1f} kWh"})
        used += kwh
    charge_plan.sort(key=lambda x: x["ts"])
    discharge_plan.sort(key=lambda x: x["ts"])
    total_deficit = -sum(r["net"] for r in rows if r["net"] < 0)
    return {
        "engine": ENGINE,
        "charge_windows": charge_plan,
        "discharge_windows": discharge_plan,
        "energy_to_store_kwh": round(stored, 2),
        "energy_to_discharge_kwh": round(used, 2),
        "deficit_covered_pct": round(used / total_deficit * 100, 1) if total_deficit > 0 else None,
        "should_store_surplus": stored > 0.5 and len(discharge_plan) > 0,
        "explanation": (
            "Greedy rule: charge in the largest forecast surplus hours until the battery is full, "
            "then discharge into deficit hours, prioritising configured peak-tariff hours."
        ),
    }
