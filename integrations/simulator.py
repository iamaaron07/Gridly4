"""Deterministic demo-data simulator.

Generates hourly community consumption and solar generation that look
plausible for the community type. Every value produced here is SIMULATED and
is stored with ``source='simulated'``. Seeded per community so results are
reproducible.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np

# Typical per-unit average hourly load (kWh) and hour-of-day shape per community type
_PROFILES = {
    "residential": {"per_unit": 0.55, "shape": [0.45, 0.4, 0.38, 0.37, 0.4, 0.55, 0.85, 1.05, 0.95, 0.8, 0.72, 0.7,
                                                0.72, 0.7, 0.68, 0.72, 0.85, 1.05, 1.35, 1.55, 1.5, 1.3, 0.95, 0.65],
                    "weekend_factor": 1.08},
    "campus": {"per_unit": 9.0, "shape": [0.35, 0.33, 0.32, 0.32, 0.33, 0.4, 0.55, 0.8, 1.15, 1.4, 1.5, 1.55,
                                          1.5, 1.5, 1.5, 1.45, 1.3, 1.05, 0.85, 0.75, 0.65, 0.55, 0.45, 0.4],
               "weekend_factor": 0.6},
    "commercial": {"per_unit": 14.0, "shape": [0.3, 0.28, 0.28, 0.28, 0.3, 0.35, 0.5, 0.8, 1.2, 1.5, 1.6, 1.65,
                                               1.6, 1.62, 1.65, 1.6, 1.5, 1.3, 1.0, 0.7, 0.5, 0.4, 0.35, 0.32],
                   "weekend_factor": 0.55},
    "industrial": {"per_unit": 40.0, "shape": [0.8, 0.8, 0.8, 0.8, 0.82, 0.9, 1.05, 1.15, 1.2, 1.2, 1.2, 1.2,
                                               1.15, 1.2, 1.2, 1.2, 1.15, 1.05, 0.95, 0.9, 0.88, 0.85, 0.82, 0.8],
                   "weekend_factor": 0.8},
    "mixed": {"per_unit": 3.0, "shape": [0.4, 0.38, 0.36, 0.36, 0.38, 0.5, 0.75, 1.0, 1.1, 1.15, 1.2, 1.2,
                                         1.15, 1.15, 1.15, 1.15, 1.1, 1.15, 1.3, 1.35, 1.2, 1.0, 0.75, 0.5],
              "weekend_factor": 0.9},
}


@dataclass
class SimulatedCommunity:
    community_id: int
    community_type: str
    num_units: int
    solar_capacity_kw: float
    latitude: float = 20.0


def _solar_shape(hour: float, doy: int, lat: float) -> float:
    """Clear-sky fraction of capacity for a given (local) hour."""
    decl = 23.45 * math.sin(math.radians(360 / 365 * (284 + doy)))
    day_len = 24 / math.pi * math.acos(
        max(-1.0, min(1.0, -math.tan(math.radians(lat)) * math.tan(math.radians(decl))))
    )
    sunrise, sunset = 12 - day_len / 2, 12 + day_len / 2
    if hour <= sunrise or hour >= sunset:
        return 0.0
    x = (hour - sunrise) / (sunset - sunrise)
    return max(0.0, math.sin(math.pi * x)) ** 1.3 * 0.82  # derate: inverter/temperature losses


def generate(sim: SimulatedCommunity, start: datetime, hours: int, utc_offset_hours: float = 5.5):
    """Yield (ts_utc, consumption_kwh, generation_kwh) for consecutive hours from ``start`` (UTC)."""
    rng = np.random.default_rng(1000 + sim.community_id)
    prof = _PROFILES.get(sim.community_type, _PROFILES["mixed"])
    base = prof["per_unit"] * sim.num_units
    cloud = 0.85  # AR(1) daily cloudiness
    last_day = None
    for i in range(hours):
        ts = start + timedelta(hours=i)
        local = ts + timedelta(hours=utc_offset_hours)
        if local.date() != last_day:
            cloud = float(np.clip(0.6 * cloud + 0.4 * rng.uniform(0.35, 1.0), 0.15, 1.0))
            day_noise = rng.normal(1.0, 0.05)
            last_day = local.date()
        doy = local.timetuple().tm_yday
        season = 1 + 0.12 * math.cos(2 * math.pi * (doy - 140) / 365)  # summer cooling peak ~May
        weekend = prof["weekend_factor"] if local.weekday() >= 5 else 1.0
        load = base * prof["shape"][local.hour] * season * weekend * day_noise * rng.normal(1.0, 0.06)
        hour_mid = local.hour + 0.5
        gen = sim.solar_capacity_kw * _solar_shape(hour_mid, doy, sim.latitude) * cloud * rng.normal(1.0, 0.04)
        yield ts, round(max(load, 0.0), 3), round(max(gen, 0.0), 3)
