"""Tests for the Effigence brain: prediction, decision rules, and the API."""
import pytest

import brain


# --------------------------------------------------------------------------- #
# predict_kwh
# --------------------------------------------------------------------------- #
def test_predict_kwh_returns_nonnegative_float():
    kwh = brain.predict_kwh(temp_c=3, occupancy=1.0, supply=0.8, base_load=9.0)
    assert isinstance(kwh, float)
    assert kwh >= 0.0


def test_predict_kwh_cold_day_uses_more_than_mild_day():
    """A freezing day should predict more energy than a mild one, all else equal."""
    cold = brain.predict_kwh(temp_c=0, occupancy=1.0, supply=0.8, base_load=9.0)
    mild = brain.predict_kwh(temp_c=22, occupancy=1.0, supply=0.98, base_load=9.0)
    assert cold > mild


# --------------------------------------------------------------------------- #
# decide -- three main branches
# --------------------------------------------------------------------------- #
def test_decide_empty_room_switches_off_nonessential(monkeypatch):
    monkeypatch.setattr(brain, "PEAK_HOURS", [])  # isolate from the peak rule
    reading = {
        "room": "kitchen", "occupancy": False, "ambient_light": 10,
        "switches": [{"name": "led_bulb", "power_w": 10, "state": "on"}],
    }
    actions = brain.decide(reading)
    assert len(actions) == 1
    assert actions[0]["switch"] == "led_bulb"
    assert actions[0]["command"] == "off"
    assert actions[0]["reason"] == "room empty"


def test_decide_empty_room_leaves_essential_on(monkeypatch):
    monkeypatch.setattr(brain, "PEAK_HOURS", [])
    reading = {
        "room": "kitchen", "occupancy": False,
        "switches": [{"name": "refrigerator", "power_w": 180, "state": "on"}],
    }
    assert brain.decide(reading) == []


def test_decide_peak_hour_reduces_heating(monkeypatch):
    monkeypatch.setattr(brain, "PEAK_HOURS", list(range(24)))  # always peak
    reading = {
        "room": "kitchen", "occupancy": True, "temperature_c": 2,
        "switches": [{"name": "heater", "power_w": 2000, "state": "on"}],
    }
    actions = brain.decide(reading)
    assert len(actions) == 1
    assert actions[0]["command"] == "reduce"
    assert actions[0]["reason"] == "peak hour"


def test_decide_daylight_switches_lights_off(monkeypatch):
    monkeypatch.setattr(brain, "PEAK_HOURS", [])
    reading = {
        "room": "kitchen", "occupancy": True, "ambient_light": 80,
        "switches": [{"name": "led_bulb", "power_w": 10, "state": "on"}],
    }
    actions = brain.decide(reading)
    assert len(actions) == 1
    assert actions[0]["command"] == "off"
    assert actions[0]["reason"] == "enough daylight"


def test_decide_room_preferences_drive_empty_rule(monkeypatch):
    """living_room's 'empty' pref names lights+heater, so a tv stays untouched."""
    monkeypatch.setattr(brain, "PEAK_HOURS", [])
    reading = {
        "room": "living_room", "occupancy": False,
        "switches": [
            {"name": "heater", "power_w": 2000, "state": "on"},
            {"name": "tv", "power_w": 120, "state": "on"},
        ],
    }
    actions = brain.decide(reading)
    switched = {a["switch"] for a in actions}
    assert "heater" in switched
    assert "tv" not in switched  # not named in the room's empty preference


def test_message_uses_tip_template(monkeypatch):
    monkeypatch.setattr(brain, "PEAK_HOURS", [])
    reading = {
        "room": "kitchen", "occupancy": False,
        "switches": [{"name": "led_bulb", "power_w": 10, "state": "on"}],
    }
    resp = brain.build_response(reading)
    assert "switching off led_bulb" in resp["message"]


def test_unknown_appliance_defaults_gracefully(monkeypatch):
    monkeypatch.setattr(brain, "PEAK_HOURS", [])
    reading = {
        "room": "kitchen", "occupancy": True, "ambient_light": 80,
        "switches": [{"name": "mystery_gadget", "power_w": 500, "state": "on"}],
    }
    # unknown -> neutral/non-essential: no crash, no action triggered
    assert brain.decide(reading) == []


# --------------------------------------------------------------------------- #
# /reading -- end to end via the Flask test client
# --------------------------------------------------------------------------- #
@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(brain, "log_prediction", lambda *a, **k: None)  # no file writes
    brain.app.config["TESTING"] = True
    return brain.app.test_client()


def test_reading_endpoint_ok(client):
    payload = {
        "device_id": "sb01", "room": "living_room", "temperature_c": 3,
        "occupancy": False, "ambient_light": 20,
        "switches": [{"name": "heater", "power_w": 1980, "state": "on"}],
    }
    r = client.post("/reading", json=payload)
    assert r.status_code == 200
    body = r.get_json()
    for key in ("estimated_kwh", "co2_kg", "cost_rupees", "eco_score", "actions", "message"):
        assert key in body
    assert isinstance(body["actions"], list)


def test_reading_endpoint_rejects_malformed_json(client):
    r = client.post("/reading", data="not json", content_type="application/json")
    assert r.status_code == 400
    assert "error" in r.get_json()


def test_load_model_missing_file_exits():
    with pytest.raises(SystemExit):
        brain.load_model("/nonexistent/effigence_model.pkl")
