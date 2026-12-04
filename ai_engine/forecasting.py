"""Hourly demand / solar forecasting with transparent model selection.

Approach
--------
1. Build calendar features and *seasonal lag* features (lag 168h and 336h).
   Because the shortest lag is one week, every feature is known for any
   forecast hour up to 168h ahead, so forecasts are produced directly without
   recursive error accumulation. Maximum horizon is therefore 168h.
2. Hold out the most recent ``holdout_hours`` of history as a test set.
3. Evaluate candidate models on that hold-out:
     * ``seasonal_naive_daily``   y(t) = y(t-24)  (baseline; uses true lag in test)
     * ``seasonal_naive_weekly``  y(t) = y(t-168) (baseline)
     * ``random_forest``          sklearn RandomForestRegressor
     * ``gradient_boosting``      sklearn GradientBoostingRegressor
   Note: daily-naive in evaluation uses the actual value 24h earlier; for a
   multi-day forecast it is applied by repeating the last observed day, which
   is reported honestly in ``notes``.
4. Select the candidate with the lowest MAE, refit on all data, forecast.
5. Prediction interval = point forecast + empirical 10th/90th percentile of
   the selected model's hold-out residuals (an ~80% empirical interval).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor

MODEL_VERSION = "1.0.0"
MAX_HORIZON_HOURS = 168
MIN_HISTORY_HOURS = 336 + 168 + 24  # two weeks of lags + one test week + margin

FEATURES = ["hour", "dow", "is_weekend", "doy_sin", "doy_cos", "lag_168", "lag_336"]


@dataclass
class CandidateScore:
    model: str
    mae: float
    rmse: float
    mape: float | None
    kind: str  # "baseline" | "ml"


@dataclass
class ForecastOutput:
    target: str
    model_name: str
    model_version: str
    model_kind: str
    horizon_hours: int
    points: list[dict]
    evaluation: dict
    candidates: list[CandidateScore]
    holdout: list[dict]  # actual vs predicted on the hold-out week
    notes: list[str] = field(default_factory=list)


class InsufficientHistory(ValueError):
    pass


def _features(index: pd.DatetimeIndex, series: pd.Series) -> pd.DataFrame:
    df = pd.DataFrame(index=index)
    df["hour"] = index.hour
    df["dow"] = index.dayofweek
    df["is_weekend"] = (index.dayofweek >= 5).astype(int)
    doy = index.dayofyear
    df["doy_sin"] = np.sin(2 * np.pi * doy / 365.25)
    df["doy_cos"] = np.cos(2 * np.pi * doy / 365.25)
    df["lag_168"] = series.reindex(index - pd.Timedelta(hours=168)).to_numpy()
    df["lag_336"] = series.reindex(index - pd.Timedelta(hours=336)).to_numpy()
    return df


def _metrics(actual: np.ndarray, pred: np.ndarray) -> tuple[float, float, float | None]:
    err = pred - actual
    mae = float(np.mean(np.abs(err)))
    rmse = float(np.sqrt(np.mean(err**2)))
    # MAPE only over hours with meaningful actuals (avoids division blow-up at night for solar)
    thresh = max(np.percentile(np.abs(actual), 25), 1e-6)
    mask = np.abs(actual) > thresh
    mape = float(np.mean(np.abs(err[mask] / actual[mask])) * 100) if mask.sum() >= 10 else None
    return mae, rmse, mape


def _make_model(name: str, seed: int = 42):
    if name == "random_forest":
        return RandomForestRegressor(n_estimators=120, max_depth=12, min_samples_leaf=3, random_state=seed, n_jobs=-1)
    if name == "gradient_boosting":
        return GradientBoostingRegressor(n_estimators=200, max_depth=4, learning_rate=0.05, random_state=seed)
    raise ValueError(name)


def prepare_series(df: pd.DataFrame) -> pd.Series:
    """df with columns ts (tz-aware) and value -> hourly regular series (gaps interpolated, max 6h)."""
    s = df.set_index("ts")["value"].astype(float).sort_index()
    s = s[~s.index.duplicated(keep="last")]
    full = pd.date_range(s.index.min(), s.index.max(), freq="h")
    s = s.reindex(full).interpolate(limit=6).dropna()
    return s


def forecast(
    history: pd.Series,
    target: str,
    horizon_hours: int = 48,
    holdout_hours: int = 168,
    non_negative: bool = True,
    seed: int = 42,
) -> ForecastOutput:
    if horizon_hours < 1 or horizon_hours > MAX_HORIZON_HOURS:
        raise ValueError(f"horizon_hours must be between 1 and {MAX_HORIZON_HOURS}")
    history = history.asfreq("h").interpolate(limit=6)
    if history.isna().any():
        history = history.dropna()
    if len(history) < MIN_HISTORY_HOURS:
        raise InsufficientHistory(
            f"Need at least {MIN_HISTORY_HOURS} hourly points, got {len(history)}"
        )

    feats = _features(history.index, history).dropna()
    y = history.reindex(feats.index)
    split = feats.index[-holdout_hours]
    X_tr, y_tr = feats[feats.index < split], y[y.index < split]
    X_te, y_te = feats[feats.index >= split], y[y.index >= split]
    actual = y_te.to_numpy()

    preds: dict[str, np.ndarray] = {}
    preds["seasonal_naive_daily"] = history.reindex(X_te.index - pd.Timedelta(hours=24)).to_numpy()
    preds["seasonal_naive_weekly"] = X_te["lag_168"].to_numpy()
    for name in ("random_forest", "gradient_boosting"):
        m = _make_model(name, seed)
        m.fit(X_tr[FEATURES], y_tr)
        preds[name] = m.predict(X_te[FEATURES])

    candidates: list[CandidateScore] = []
    for name, p in preds.items():
        if non_negative:
            p = np.clip(p, 0, None)
            preds[name] = p
        mae, rmse, mape = _metrics(actual, p)
        kind = "baseline" if name.startswith("seasonal_naive") else "ml"
        candidates.append(CandidateScore(name, round(mae, 4), round(rmse, 4), None if mape is None else round(mape, 2), kind))

    # Daily-naive in evaluation peeks at the value exactly 24h before, which is only
    # available for 24h-ahead forecasts. For horizons > 24 it's not a fair comparison,
    # so exclude it from selection when horizon > 24.
    eligible = [c for c in candidates if not (c.model == "seasonal_naive_daily" and horizon_hours > 24)]
    best = min(eligible, key=lambda c: c.mae)
    residuals = actual - preds[best.model]
    lo_q, hi_q = np.percentile(residuals, [10, 90])

    notes: list[str] = []
    origin = history.index[-1]
    future_idx = pd.date_range(origin + timedelta(hours=1), periods=horizon_hours, freq="h")
    if best.kind == "ml":
        model = _make_model(best.model, seed)
        model.fit(feats[FEATURES], y)
        fut = _features(future_idx, history)
        point = model.predict(fut[FEATURES])
    elif best.model == "seasonal_naive_weekly":
        point = history.reindex(future_idx - pd.Timedelta(hours=168)).to_numpy()
    else:  # daily naive: repeat last observed 24h
        last_day = history.iloc[-24:].to_numpy()
        point = np.array([last_day[i % 24] for i in range(horizon_hours)])
        notes.append("Daily seasonal-naive forecast repeats the last observed 24 hours.")

    if non_negative:
        point = np.clip(point, 0, None)
    lower = point + lo_q
    upper = point + hi_q
    if non_negative:
        lower = np.clip(lower, 0, None)
        upper = np.clip(upper, 0, None)
    if target == "solar":
        # Hours that produced (near) zero in every recorded day are night hours.
        hourly_max = history.groupby(history.index.hour).max()
        night = {h for h, v in hourly_max.items() if v <= 1e-6}
        for i, ts in enumerate(future_idx):
            if ts.hour in night:
                point[i] = lower[i] = upper[i] = 0.0

    points = [
        {"ts": ts.isoformat(), "value": round(float(v), 3), "lower": round(float(lo), 3), "upper": round(float(hi), 3)}
        for ts, v, lo, hi in zip(future_idx, point, lower, upper, strict=True)
    ]
    holdout = [
        {"ts": ts.isoformat(), "actual": round(float(a), 3), "predicted": round(float(p), 3)}
        for ts, a, p in zip(X_te.index, actual, preds[best.model], strict=True)
    ]
    evaluation = {
        "mae": best.mae,
        "rmse": best.rmse,
        "mape": best.mape,
        "n_train": int(len(X_tr)),
        "n_test": int(len(X_te)),
        "test_start": X_te.index[0].isoformat(),
        "test_end": X_te.index[-1].isoformat(),
        "interval": "empirical 10th–90th percentile of hold-out residuals (~80%)",
    }
    return ForecastOutput(
        target=target,
        model_name=best.model,
        model_version=MODEL_VERSION,
        model_kind=best.kind,
        horizon_hours=horizon_hours,
        points=points,
        evaluation=evaluation,
        candidates=candidates,
        holdout=holdout,
        notes=notes,
    )


def summarise_net(demand_points: list[dict], solar_points: list[dict]) -> dict:
    """Combine demand and solar forecasts into surplus/deficit, peaks and battery need."""
    d = {p["ts"]: p["value"] for p in demand_points}
    s = {p["ts"]: p["value"] for p in solar_points}
    rows = []
    for ts in d:
        if ts in s:
            net = s[ts] - d[ts]
            rows.append({"ts": ts, "demand": d[ts], "solar": s[ts], "net": round(net, 3)})
    if not rows:
        return {"rows": [], "surplus_kwh": 0, "deficit_kwh": 0, "peak_hours": [], "battery_need_kwh": 0}
    surplus = sum(r["net"] for r in rows if r["net"] > 0)
    deficit = -sum(r["net"] for r in rows if r["net"] < 0)
    peak = sorted(rows, key=lambda r: r["demand"], reverse=True)[:3]
    # Energy needed to cover deficits that occur after a surplus block within each day
    by_day: dict[str, list[dict]] = {}
    for r in rows:
        by_day.setdefault(r["ts"][:10], []).append(r)
    battery_need = 0.0
    for day_rows in by_day.values():
        seen_surplus = False
        for r in day_rows:
            if r["net"] > 0:
                seen_surplus = True
            elif seen_surplus:
                battery_need += -r["net"]
    return {
        "rows": rows,
        "surplus_kwh": round(surplus, 2),
        "deficit_kwh": round(deficit, 2),
        "peak_hours": [{"ts": p["ts"], "demand": p["demand"]} for p in peak],
        "battery_need_kwh": round(battery_need, 2),
    }
