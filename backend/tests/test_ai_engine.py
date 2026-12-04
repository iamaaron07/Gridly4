from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from ai_engine import battery, forecasting, matching, pricing
from integrations.simulator import SimulatedCommunity, generate

T0 = datetime(2026, 12, 3, 5, 30, tzinfo=UTC)


def prof(id_, zone="Z1", lat=18.5, lon=73.8, history=(0, 0, 0), prefs=None):
    return matching.CommunityProfile(id_, f"C{id_}", zone, lat, lon, 8.5, 3.0, prefs or {},
                                     history[0], history[1], history[2])


def offer(c, kwh=500, price=6.0, s=T0, e=T0 + timedelta(hours=5), renewable=True, minp=None):
    return matching.OfferIn(1, c, kwh, price, minp, s, e, renewable)


def req(c, kwh=500, maxp=7.0, s=T0, e=T0 + timedelta(hours=5), renew=False):
    return matching.RequirementIn(2, c, kwh, maxp, s, e, renew)


class TestMatching:
    def test_perfect_match_scores_high_and_explains_every_factor(self):
        m = matching.score_pair(offer(prof(1)), req(prof(2)))
        assert m.eligible
        assert {f.factor for f in m.factors} == set(matching.WEIGHTS)
        assert sum(f.contribution for f in m.factors) == pytest.approx(m.score, abs=0.2)
        assert m.score >= 85
        assert m.buyer_benefit == pytest.approx(500 * (8.5 - 6.0))
        assert m.seller_benefit == pytest.approx(500 * (6.0 - 3.0))

    def test_no_time_overlap_is_ineligible(self):
        m = matching.score_pair(offer(prof(1), s=T0 + timedelta(hours=10), e=T0 + timedelta(hours=12)), req(prof(2)))
        assert not m.eligible and m.score == 0
        assert any("overlap" in x for x in m.limitations)

    def test_price_above_budget_blocks_but_within_tolerance_is_negotiable(self):
        assert not matching.score_pair(offer(prof(1), price=9.0), req(prof(2), maxp=7.0)).eligible
        m = matching.score_pair(offer(prof(1), price=7.2), req(prof(2), maxp=7.0))
        assert m.eligible and any("negotiation" in x for x in m.limitations)

    def test_distance_limit_and_zone_restriction(self):
        far = prof(1, zone="BLR", lat=12.97, lon=77.59)
        assert not matching.score_pair(offer(far), req(prof(2))).eligible
        zone_only = prof(2, zone="Z2", prefs={"same_grid_zone_only": True})
        assert not matching.score_pair(offer(prof(1, zone="Z1")), req(zone_only)).eligible

    def test_renewable_requirement(self):
        assert not matching.score_pair(offer(prof(1), renewable=False), req(prof(2), renew=True)).eligible

    def test_partial_fill_reduces_quantity_score(self):
        m = matching.score_pair(offer(prof(1), kwh=250), req(prof(2), kwh=500))
        q = next(f for f in m.factors if f.factor == "quantity")
        assert q.score == pytest.approx(0.5) and m.matched_kwh == 250

    def test_reliability_uses_verified_history(self):
        good = matching.score_pair(offer(prof(1, history=(1000, 1000, 5))), req(prof(2)))
        unknown = matching.score_pair(offer(prof(1)), req(prof(2)))
        assert good.score > unknown.score

    def test_ranking_is_deterministic_and_excludes_same_community(self):
        c1, c2 = prof(1), prof(2)
        r1 = matching.rank_matches([offer(c1)], [req(c2), req(c1)])
        r2 = matching.rank_matches([offer(c1)], [req(c2), req(c1)])
        assert [m.to_dict() for m in r1] == [m.to_dict() for m in r2]
        assert all(m.seller_id != m.buyer_id for m in r1)


CFG = pricing.PricingConfig([18, 19, 20], [0, 1, 2], 1.2, 0.9, 0.95, 0.25, 0.03, 2.5, 12.0)


class TestPricing:
    def test_formula_reproducible_from_steps(self):
        r = pricing.suggest_price(hour=19, export_tariff=3, retail_tariff=9, open_supply_kwh=1000,
                                  open_demand_kwh=1500, seller_has_battery=True, cfg=CFG)
        prod = np.prod([s["value"] for s in r["steps"]])
        assert r["raw_price"] == pytest.approx(prod, rel=1e-3)
        assert r["steps"][0]["value"] == 6.0
        assert "not a regulated tariff" in r["disclaimer"]

    def test_clamped_to_bounds(self):
        cfg = pricing.PricingConfig([], [], 1, 1, 1, 0, 0, 2.5, 4.0)
        r = pricing.suggest_price(hour=12, export_tariff=3, retail_tariff=9, open_supply_kwh=0,
                                  open_demand_kwh=0, seller_has_battery=False, cfg=cfg)
        assert r["suggested_price_per_kwh"] == 4.0 and r["clamp"]

    def test_supply_demand_factor_bounded(self):
        r = pricing.suggest_price(hour=12, export_tariff=3, retail_tariff=9, open_supply_kwh=1,
                                  open_demand_kwh=1000, seller_has_battery=False, cfg=CFG)
        sd = next(s for s in r["steps"] if s["step"] == "supply_demand")
        assert sd["value"] == 1.25


class TestBattery:
    SPEC = battery.BatterySpec(100, 50, 50, 0.81, 10)

    def test_dispatch_respects_limits(self):
        out = battery.simulate_dispatch([80, 80, -200, -200, -200], self.SPEC, start_soc_pct=10)
        assert all(0 <= o["soc_pct"] <= 100 for o in out)
        assert all(o["charge_kwh"] <= 50 and o["discharge_kwh"] <= 50 for o in out)
        assert out[-1]["soc_pct"] >= 10 - 1e-6  # never below min SoC

    def test_round_trip_losses(self):
        out = battery.simulate_dispatch([50, -100], self.SPEC, start_soc_pct=10)
        # 50 in * 0.9 = 45 stored; discharge 45 * 0.9 = 40.5 delivered
        assert out[1]["discharge_kwh"] == pytest.approx(40.5, rel=1e-3)

    def test_schedule_prioritises_peak_and_respects_capacity(self):
        rows = [{"ts": f"2026-12-03T{h:02d}:30:00+05:30", "demand": 10, "solar": 0, "net": n}
                for h, n in [(11, 60), (12, 70), (19, -40), (20, -40), (23, -40)]]
        s = battery.suggest_schedule(rows, self.SPEC, 10, [19, 20])
        assert s["energy_to_store_kwh"] <= 90 + 1e-6
        hours = [int(w["ts"][11:13]) for w in s["discharge_windows"]]
        assert 19 in hours and 20 in hours
        assert s["should_store_surplus"]


def _series(days=60, kind=1):
    rows = list(generate(SimulatedCommunity(7, "residential", 200, 150, 18.5), datetime(2026, 9, 1, tzinfo=UTC), 24 * days))
    return pd.Series([r[kind] for r in rows], index=pd.DatetimeIndex([r[0] for r in rows]))


class TestForecasting:
    def test_demand_forecast_outputs_and_metrics(self):
        out = forecasting.forecast(_series(), "demand", 48)
        assert len(out.points) == 48
        assert out.model_name in {"seasonal_naive_weekly", "random_forest", "gradient_boosting"}
        assert out.evaluation["n_test"] == 168 and out.evaluation["mae"] > 0
        assert all(p["lower"] <= p["value"] + 1e-9 or p["lower"] == 0 for p in out.points)
        best = min((c for c in out.candidates if c.model != "seasonal_naive_daily"), key=lambda c: c.mae)
        assert best.model == out.model_name

    def test_ml_model_beats_or_matches_weekly_baseline_on_holdout(self):
        out = forecasting.forecast(_series(), "demand", 48)
        mae = {c.model: c.mae for c in out.candidates}
        assert min(mae["random_forest"], mae["gradient_boosting"]) <= mae["seasonal_naive_weekly"] * 1.05

    def test_solar_zero_at_night(self):
        out = forecasting.forecast(_series(kind=2), "solar", 24)
        night = [p for p in out.points if pd.Timestamp(p["ts"]).tz_convert("Asia/Kolkata").hour in (0, 1, 2, 3)]
        assert night and all(p["value"] == 0 for p in night)

    def test_insufficient_history(self):
        with pytest.raises(forecasting.InsufficientHistory):
            forecasting.forecast(_series(days=10), "demand", 24)

    def test_horizon_bounds(self):
        with pytest.raises(ValueError):
            forecasting.forecast(_series(), "demand", 200)

    def test_summarise_net(self):
        d = [{"ts": f"t{i}", "value": 10} for i in range(4)]
        s = [{"ts": f"t{i}", "value": v} for i, v in enumerate([0, 20, 5, 0])]
        r = forecasting.summarise_net(d, s)
        assert r["surplus_kwh"] == 10 and r["deficit_kwh"] == 25
