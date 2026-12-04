"""Concrete adapters for smart meters, inverters, batteries, weather, payments, LLM.

Simulated adapters say so. Live adapters make a real request in
``test_connection`` and report the actual outcome.
"""
from __future__ import annotations

import socket
from datetime import UTC, datetime, timedelta

import httpx

from integrations.base import Adapter, ConnectionResult
from integrations.simulator import SimulatedCommunity, generate
from integrations.timegrid import floor_to_grid

TIMEOUT = 8.0


def _http_get(url: str, headers: dict | None = None, params: dict | None = None) -> httpx.Response:
    with httpx.Client(timeout=TIMEOUT) as c:
        return c.get(url, headers=headers or {}, params=params)


# --------------------------------------------------------------------------- smart meters
class SimulatedMeterAdapter(Adapter):
    key = "smart_meter_simulated"
    name = "Simulated smart meters"
    provider = "Gridly4 simulator"
    category = "smart_meter"
    simulated = True
    docs = "Generates labelled demo readings. No physical meter is involved."

    def test_connection(self) -> ConnectionResult:
        sim = SimulatedCommunity(0, "residential", 10, 20)
        ts, c, g = next(generate(sim, floor_to_grid(datetime.now(UTC)), 1))
        return ConnectionResult(True, "Simulator produced a reading (simulated data).", True,
                                {"ts": ts.isoformat(), "consumption_kwh": c, "generation_kwh": g})


class CsvImportAdapter(Adapter):
    key = "smart_meter_csv"
    name = "CSV energy data import"
    provider = "File upload"
    category = "smart_meter"
    docs = ("Upload a CSV with columns: timestamp (ISO 8601), consumption_kwh, generation_kwh. "
            "Hourly or finer; finer data is summed to hourly. Imported rows are stored with source='csv_import'.")

    def test_connection(self) -> ConnectionResult:
        return ConnectionResult(True, "CSV import is available; no external connection is required.")


class RestMeterAdapter(Adapter):
    key = "smart_meter_rest"
    name = "REST smart-meter API"
    provider = "Generic REST (configurable)"
    category = "smart_meter"
    required_env = ("SMART_METER_REST_URL", "SMART_METER_REST_TOKEN")
    docs = ("Set SMART_METER_REST_URL to an endpoint returning JSON readings and SMART_METER_REST_TOKEN to a "
            "bearer token. Test connection performs a GET and requires HTTP 200 with a JSON body.")

    def test_connection(self) -> ConnectionResult:
        if self.missing_credentials():
            return ConnectionResult(False, "Missing credentials: " + ", ".join(self.missing_credentials()))
        try:
            r = _http_get(self.env["SMART_METER_REST_URL"],
                          headers={"Authorization": f"Bearer {self.env['SMART_METER_REST_TOKEN']}"})
            if r.status_code != 200:
                return ConnectionResult(False, f"HTTP {r.status_code} from meter API")
            body = r.json()
            return ConnectionResult(True, "Meter API responded with JSON.", sample={"keys": list(body)[:10] if isinstance(body, dict) else f"list[{len(body)}]"})
        except Exception as e:  # noqa: BLE001
            return ConnectionResult(False, f"{type(e).__name__}: {e}")


class MqttMeterAdapter(Adapter):
    key = "smart_meter_mqtt"
    name = "MQTT IoT meters"
    provider = "MQTT broker (configurable)"
    category = "smart_meter"
    required_env = ("MQTT_BROKER_HOST", "MQTT_TOPIC")
    docs = ("Set MQTT_BROKER_HOST, MQTT_BROKER_PORT and MQTT_TOPIC. Test connection opens a TCP connection to the "
            "broker and, if paho-mqtt is installed, performs an MQTT CONNECT handshake. Expected payload per message: "
            '{"meter":"<serial>","ts":"<iso>","kwh":<float>}.')

    def test_connection(self) -> ConnectionResult:
        if self.missing_credentials():
            return ConnectionResult(False, "Missing configuration: " + ", ".join(self.missing_credentials()))
        host, port = self.env["MQTT_BROKER_HOST"], int(self.env.get("MQTT_BROKER_PORT") or 1883)
        try:
            import paho.mqtt.client as mqtt  # type: ignore
        except ImportError:
            mqtt = None
        try:
            if mqtt is None:
                with socket.create_connection((host, port), timeout=TIMEOUT):
                    pass
                return ConnectionResult(False, "TCP reachable, but paho-mqtt is not installed so the MQTT handshake "
                                               "was not verified. pip install paho-mqtt.")
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
            rc = client.connect(host, port, keepalive=10)
            client.disconnect()
            return ConnectionResult(rc == 0, f"MQTT CONNECT returned rc={rc}")
        except Exception as e:  # noqa: BLE001
            return ConnectionResult(False, f"{type(e).__name__}: {e}")


# --------------------------------------------------------------------------- inverters / batteries
class SimulatedInverterAdapter(Adapter):
    key = "inverter_simulated"
    name = "Simulated solar inverters"
    provider = "Gridly4 simulator"
    category = "inverter"
    simulated = True
    docs = "Solar generation for demo communities is produced by a clear-sky model with simulated cloudiness."

    def test_connection(self) -> ConnectionResult:
        return ConnectionResult(True, "Simulated inverter model available (simulated data).", True)


class RestInverterAdapter(Adapter):
    key = "inverter_rest"
    name = "REST inverter monitoring API"
    provider = "Generic REST (configurable)"
    category = "inverter"
    required_env = ("INVERTER_REST_URL", "INVERTER_REST_TOKEN")
    docs = ("Point INVERTER_REST_URL at your inverter vendor's monitoring endpoint (e.g. a plant 'current power' "
            "endpoint) and set INVERTER_REST_TOKEN. Vendor-specific response mapping is required before readings "
            "are ingested.")

    def test_connection(self) -> ConnectionResult:
        if self.missing_credentials():
            return ConnectionResult(False, "Missing credentials: " + ", ".join(self.missing_credentials()))
        try:
            r = _http_get(self.env["INVERTER_REST_URL"], headers={"Authorization": f"Bearer {self.env['INVERTER_REST_TOKEN']}"})
            return ConnectionResult(r.status_code == 200, f"HTTP {r.status_code} from inverter API")
        except Exception as e:  # noqa: BLE001
            return ConnectionResult(False, f"{type(e).__name__}: {e}")


class SimulatedBatteryAdapter(Adapter):
    key = "battery_simulated"
    name = "Simulated battery model"
    provider = "Gridly4 simulator"
    category = "battery"
    simulated = True
    docs = ("Battery state of charge is computed by a self-consumption dispatch model. Gridly4 does not send "
            "commands to any physical battery; schedules are recommendations only.")

    def test_connection(self) -> ConnectionResult:
        return ConnectionResult(True, "Battery model available (simulated, no hardware control).", True)


# --------------------------------------------------------------------------- weather
class OpenMeteoWeatherAdapter(Adapter):
    key = "weather_open_meteo"
    name = "Open-Meteo weather forecast"
    provider = "Open-Meteo (no API key)"
    category = "weather"
    required_env = ("WEATHER_PROVIDER",)
    docs = ("Set WEATHER_PROVIDER=open-meteo to enable. Test connection requests a real forecast for New Delhi. "
            "Weather is displayed only after a successful response; it is not yet used as a forecasting feature.")

    def test_connection(self) -> ConnectionResult:
        if self.env.get("WEATHER_PROVIDER", "").lower() != "open-meteo":
            return ConnectionResult(False, "WEATHER_PROVIDER is not set to 'open-meteo'.")
        try:
            r = _http_get("https://api.open-meteo.com/v1/forecast",
                          params={"latitude": 28.61, "longitude": 77.21, "hourly": "temperature_2m,cloud_cover",
                                  "forecast_days": 1})
            if r.status_code != 200:
                return ConnectionResult(False, f"HTTP {r.status_code} from Open-Meteo")
            data = r.json()
            return ConnectionResult(True, "Open-Meteo returned a forecast.",
                                    sample={"first_hour": data["hourly"]["time"][0],
                                            "temperature_2m": data["hourly"]["temperature_2m"][0]})
        except Exception as e:  # noqa: BLE001
            return ConnectionResult(False, f"{type(e).__name__}: {e}")

    def fetch(self, lat: float, lon: float) -> dict:
        r = _http_get("https://api.open-meteo.com/v1/forecast",
                      params={"latitude": lat, "longitude": lon,
                              "hourly": "temperature_2m,cloud_cover,shortwave_radiation", "forecast_days": 2})
        r.raise_for_status()
        return r.json()


# --------------------------------------------------------------------------- payments
class SimulatedSettlementAdapter(Adapter):
    key = "payment_simulated"
    name = "Simulated settlement"
    provider = "Gridly4 simulator"
    category = "payment"
    simulated = True
    docs = "Marks settlement as simulated. No money moves. Records are labelled 'simulated' everywhere."

    def test_connection(self) -> ConnectionResult:
        return ConnectionResult(True, "Simulated settlement available (no money moves).", True)


class StripeAdapter(Adapter):
    key = "payment_stripe"
    name = "Stripe payments"
    provider = "Stripe"
    category = "payment"
    required_env = ("STRIPE_SECRET_KEY",)
    docs = ("Set STRIPE_SECRET_KEY (use a test-mode key sk_test_… for development). Test connection calls "
            "GET /v1/balance. Payment initiation for trades is NOT implemented yet; settlement remains simulated.")

    def test_connection(self) -> ConnectionResult:
        if self.missing_credentials():
            return ConnectionResult(False, "Missing credentials: STRIPE_SECRET_KEY")
        try:
            r = _http_get("https://api.stripe.com/v1/balance",
                          headers={"Authorization": f"Bearer {self.env['STRIPE_SECRET_KEY']}"})
            if r.status_code == 200:
                return ConnectionResult(True, "Stripe authenticated (balance endpoint returned 200).",
                                        sample={"livemode": r.json().get("livemode")})
            return ConnectionResult(False, f"HTTP {r.status_code} from Stripe")
        except Exception as e:  # noqa: BLE001
            return ConnectionResult(False, f"{type(e).__name__}: {e}")


# --------------------------------------------------------------------------- LLM
class AnthropicLLMAdapter(Adapter):
    key = "llm_anthropic"
    name = "Anthropic Claude (assistant phrasing)"
    provider = "Anthropic"
    category = "llm"
    required_env = ("ANTHROPIC_API_KEY",)
    docs = ("Optional. When ANTHROPIC_API_KEY is set and the connection test passes, the assistant asks the model to "
            "phrase answers using only the data Gridly4 computed. Without it the assistant returns deterministic, "
            "data-backed answers.")

    def test_connection(self) -> ConnectionResult:
        if self.missing_credentials():
            return ConnectionResult(False, "Missing credentials: ANTHROPIC_API_KEY")
        try:
            with httpx.Client(timeout=TIMEOUT) as c:
                r = c.get("https://api.anthropic.com/v1/models",
                          headers={"x-api-key": self.env["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"})
            return ConnectionResult(r.status_code == 200, f"HTTP {r.status_code} from Anthropic API")
        except Exception as e:  # noqa: BLE001
            return ConnectionResult(False, f"{type(e).__name__}: {e}")


ALL_ADAPTERS: list[type[Adapter]] = [
    SimulatedMeterAdapter, CsvImportAdapter, RestMeterAdapter, MqttMeterAdapter,
    SimulatedInverterAdapter, RestInverterAdapter, SimulatedBatteryAdapter,
    OpenMeteoWeatherAdapter, SimulatedSettlementAdapter, StripeAdapter, AnthropicLLMAdapter,
]


def recent_hours(hours: int) -> tuple[datetime, int]:
    end = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    return end - timedelta(hours=hours), hours
