"""Test fixtures. Tests run against a real PostgreSQL database (TEST_DATABASE_URL),
migrated with Alembic, and truncated between tests."""
import os
import pathlib
import sys

os.environ.setdefault("TEST_DATABASE_URL", "postgresql+psycopg://gridly:gridly@localhost:5432/gridly4_test")
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
os.environ["ENVIRONMENT"] = "test"
os.environ["BLOCKCHAIN_MODE"] = os.environ.get("TEST_BLOCKCHAIN_MODE", "simulated")
os.environ["DEMO_MODE"] = "false"
for k in ("ANTHROPIC_API_KEY", "STRIPE_SECRET_KEY", "WEATHER_PROVIDER", "SMART_METER_REST_URL", "MQTT_BROKER_HOST"):
    os.environ[k] = ""

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app  # noqa: E402,F401
from app.core.config import get_settings  # noqa: E402

get_settings.cache_clear()
from app.core.database import SessionLocal, get_engine  # noqa: E402
from app.seed import reset, seed_reference  # noqa: E402

BACKEND = pathlib.Path(__file__).resolve().parents[1]


def alembic_cfg() -> Config:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    return cfg


@pytest.fixture(scope="session", autouse=True)
def migrated():
    engine = get_engine(os.environ["DATABASE_URL"])
    command.downgrade(alembic_cfg(), "base")
    command.upgrade(alembic_cfg(), "head")
    yield engine


@pytest.fixture(autouse=True)
def clean(migrated):
    reset(migrated)
    db = SessionLocal()
    seed_reference(db)
    db.close()
    yield


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture
def client():
    from app.main import app as fastapi_app

    return TestClient(fastapi_app)


def register(client, email, name="Test User", password="Passw0rd!x"):
    r = client.post("/api/auth/register", json={"email": email, "full_name": name, "password": password})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}, r.json()["user"]


COMMUNITY = {
    "community_type": "residential", "city": "Pune", "region": "Maharashtra", "latitude": 18.55, "longitude": 73.8,
    "grid_zone": "PUNE-WEST", "num_units": 120, "solar_capacity_kw": 150, "retail_tariff_per_kwh": 8.5,
    "export_tariff_per_kwh": 3.0,
}


def make_community(client, headers, name, demo=True, **over):
    body = {**COMMUNITY, "name": name, "generate_demo_data": demo, **over}
    r = client.post("/api/communities", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()
