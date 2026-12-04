"""Parse and validate uploaded energy CSV files."""
from __future__ import annotations

import io
from dataclasses import dataclass, field

import pandas as pd

from integrations.timegrid import grid_offset_minutes

REQUIRED = {"timestamp"}
VALUE_COLS = {"consumption_kwh", "generation_kwh"}
MAX_ROWS = 200_000


@dataclass
class CsvParseResult:
    hourly: pd.DataFrame  # index ts (UTC), columns consumption_kwh?, generation_kwh?
    raw_rows: int
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def parse_energy_csv(content: bytes, default_tz: str = "Asia/Kolkata") -> CsvParseResult:
    errors: list[str] = []
    warnings: list[str] = []
    try:
        df = pd.read_csv(io.BytesIO(content))
    except Exception as e:  # noqa: BLE001
        return CsvParseResult(pd.DataFrame(), 0, [f"Could not read CSV: {e}"])
    df.columns = [c.strip().lower() for c in df.columns]
    if not REQUIRED.issubset(df.columns):
        errors.append("Missing required column 'timestamp'.")
    present = VALUE_COLS & set(df.columns)
    if not present:
        errors.append("Need at least one of: consumption_kwh, generation_kwh.")
    if len(df) > MAX_ROWS:
        errors.append(f"Too many rows ({len(df)} > {MAX_ROWS}).")
    if errors:
        return CsvParseResult(pd.DataFrame(), len(df), errors)

    ts = pd.to_datetime(df["timestamp"], errors="coerce", utc=False)
    bad = ts.isna().sum()
    if bad:
        warnings.append(f"{bad} row(s) with unparseable timestamps were skipped.")
    df = df.loc[ts.notna()].copy()
    ts = ts[ts.notna()]
    if getattr(ts.dt, "tz", None) is None:
        ts = ts.dt.tz_localize(default_tz)
        warnings.append(f"Timestamps had no timezone; interpreted as {default_tz}.")
    df["ts"] = ts.dt.tz_convert("UTC")
    for col in present:
        df[col] = pd.to_numeric(df[col], errors="coerce")
        neg = (df[col] < 0).sum()
        if neg:
            warnings.append(f"{neg} negative {col} value(s) were skipped.")
            df.loc[df[col] < 0, col] = None
    hourly = df.set_index("ts")[sorted(present)].resample("h", offset=f"{grid_offset_minutes()}min").sum(min_count=1).dropna(how="all")
    if hourly.empty:
        errors.append("No valid rows after parsing.")
    return CsvParseResult(hourly, len(df), errors, warnings)
