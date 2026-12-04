from __future__ import annotations

from datetime import timedelta

import pandas as pd
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ai_engine import forecasting as fe
from app.models import Community, Forecast, ForecastEvaluation
from app.services.energy_data import data_sources, hourly_frame, latest_ts

TRAIN_DAYS = 90


def run_forecast(db: Session, community: Community, target: str, horizon_hours: int) -> tuple[Forecast, ForecastEvaluation, dict]:
    end = latest_ts(db, community.id)
    if end is None:
        raise HTTPException(422, "No energy data for this community yet. Import a CSV or generate demo data.")
    end = end + timedelta(hours=1)
    df = hourly_frame(db, community.id, end - timedelta(days=TRAIN_DAYS), end)
    col = "consumption" if target == "demand" else "generation"
    series = df[col].astype(float)
    series.index = pd.DatetimeIndex(series.index)
    try:
        out = fe.forecast(series, target, horizon_hours)
    except fe.InsufficientHistory as e:
        raise HTTPException(422, str(e)) from e
    sources = data_sources(df)
    basis = "simulated" if sources == ["simulated"] else ("mixed" if "simulated" in sources else "historical")
    ev = ForecastEvaluation(
        community_id=community.id, target=target, model_name=out.model_name, model_version=out.model_version,
        mae=out.evaluation["mae"], rmse=out.evaluation["rmse"], mape=out.evaluation["mape"],
        n_train=out.evaluation["n_train"], n_test=out.evaluation["n_test"],
        test_start=pd.Timestamp(out.evaluation["test_start"]).to_pydatetime(),
        test_end=pd.Timestamp(out.evaluation["test_end"]).to_pydatetime(),
        candidates=[c.__dict__ for c in out.candidates], selected=True,
    )
    db.add(ev)
    db.flush()
    fc = Forecast(
        community_id=community.id, target=target, model_name=out.model_name, model_version=out.model_version,
        horizon_hours=horizon_hours, start_ts=pd.Timestamp(out.points[0]["ts"]).to_pydatetime(),
        data_basis=basis, points=out.points, evaluation_id=ev.id,
    )
    db.add(fc)
    db.flush()
    extra = {"holdout": out.holdout, "notes": out.notes, "model_kind": out.model_kind,
             "interval": out.evaluation["interval"], "data_sources": sources}
    return fc, ev, extra


def latest_forecast(db: Session, community_id: int, target: str) -> Forecast | None:
    return db.execute(
        select(Forecast).where(Forecast.community_id == community_id, Forecast.target == target)
        .order_by(Forecast.created_at.desc(), Forecast.id.desc()).limit(1)
    ).scalar_one_or_none()


def serialize(fc: Forecast, ev: ForecastEvaluation | None, extra: dict | None = None) -> dict:
    return {
        "id": fc.id, "community_id": fc.community_id, "target": fc.target, "model_name": fc.model_name,
        "model_version": fc.model_version, "horizon_hours": fc.horizon_hours, "generated_at": fc.created_at.isoformat(),
        "start_ts": fc.start_ts.isoformat(), "data_basis": fc.data_basis, "points": fc.points,
        "evaluation": None if ev is None else {
            "mae": ev.mae, "rmse": ev.rmse, "mape": ev.mape, "n_train": ev.n_train, "n_test": ev.n_test,
            "test_start": ev.test_start.isoformat(), "test_end": ev.test_end.isoformat(), "candidates": ev.candidates,
        },
        **(extra or {}),
    }
