"""The platform's canonical hourly grid.

Energy is bucketed by *local* clock hour so that a reading for 18:00–19:00 IST
is one record. With IST (UTC+05:30) the buckets therefore start at :30 UTC.
LOCAL_TZ can be changed for deployments elsewhere; the offset is derived from it.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

LOCAL_TZ = "Asia/Kolkata"


def grid_offset_minutes(tz: str = LOCAL_TZ) -> int:
    off = datetime(2026, 1, 1, tzinfo=ZoneInfo(tz)).utcoffset()
    return int(off.total_seconds() // 60) % 60


def floor_to_grid(dt: datetime, tz: str = LOCAL_TZ) -> datetime:
    """Floor a timezone-aware datetime to the start of its local-hour bucket (returned in the input tz)."""
    off = grid_offset_minutes(tz)
    shifted = dt - timedelta(minutes=off)
    return shifted.replace(minute=0, second=0, microsecond=0) + timedelta(minutes=off)
