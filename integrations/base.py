from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime


@dataclass
class ConnectionResult:
    ok: bool
    message: str
    is_simulated: bool = False
    sample: dict | None = None
    tested_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass
class Reading:
    ts: datetime
    value_kwh: float
    meter_ref: str
    source: str  # simulated | csv_import | live


class Adapter(ABC):
    """Base adapter. Subclasses declare required environment variables."""

    key: str = ""
    name: str = ""
    provider: str = ""
    category: str = ""
    simulated: bool = False
    required_env: tuple[str, ...] = ()
    docs: str = ""

    def __init__(self, env: dict[str, str]):
        self.env = env

    def missing_credentials(self) -> list[str]:
        return [k for k in self.required_env if not self.env.get(k)]

    def is_configured(self) -> bool:
        return self.simulated or not self.missing_credentials()

    @abstractmethod
    def test_connection(self) -> ConnectionResult: ...
