"""Application settings loaded from environment variables (.env supported)."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "Gridly4"
    environment: str = "development"
    database_url: str = "postgresql+psycopg://gridly:gridly@localhost:5432/gridly4"

    jwt_secret: str = "dev-only-insecure-secret-change-me-in-dotenv-0000"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60 * 12

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    rate_limit_auth: str = "20/minute"

    # Demo mode: seeds clearly-labelled simulated communities and readings.
    demo_mode: bool = True

    # Blockchain: simulated | local | sepolia
    blockchain_mode: str = "simulated"
    blockchain_rpc_url: str = ""
    blockchain_private_key: str = ""
    blockchain_contract_address: str = ""
    blockchain_chain_id: int = 0
    blockchain_explorer_url: str = ""
    blockchain_receipt_timeout_seconds: int = 25

    # Optional LLM for the assistant (deterministic insights work without it)
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-5-5"

    # Optional external providers
    weather_provider: str = ""  # e.g. "open-meteo"
    stripe_secret_key: str = ""
    smart_meter_rest_url: str = ""
    smart_meter_rest_token: str = ""
    mqtt_broker_host: str = ""
    mqtt_broker_port: int = 1883
    mqtt_topic: str = ""
    inverter_rest_url: str = ""
    inverter_rest_token: str = ""

    # Carbon defaults (configurable per community in the UI)
    default_emission_factor_kg_per_kwh: float = 0.71
    default_emission_factor_source: str = (
        "Default assumption for a coal-heavy grid; replace with your regulator's "
        "published grid emission factor."
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
