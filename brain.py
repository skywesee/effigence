"""Effigence brain — Flask decision server + live dashboard.

Loads the trained model and knowledge base, predicts kWh/CO2/cost for each
incoming sensor reading, runs a rule-based decision engine (driven by the
knowledge base's ``room_preferences`` and ``tip_templates``), logs every
prediction, and serves a lightweight Chart.js dashboard.

Paths are resolved relative to this file, so it runs from any directory.
"""
import calendar
import csv
import datetime
import json
import os
import pickle
import sys
import threading

import pandas as pd
from flask import Flask, jsonify, request, render_template

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "effigence_model.pkl")
KB_PATH = os.path.join(BASE_DIR, "knowledge_base.json")
LOG_PATH = os.path.join(BASE_DIR, "predictions_log.csv")

LOG_FIELDS = [
    "timestamp", "device_id", "household", "room", "label", "estimated_kwh",
    "co2_kg", "cost_rupees", "eco_score", "message",
]
_log_lock = threading.Lock()

# Latest per-device power draw (watts), for the breakdown & device screens.
# Keyed by device_id -> {category: watts} / {appliance: watts}. In memory only.
_breakdown_by_device = {}
_appliance_by_device = {}
_appliance_meta = {}  # appliance name -> {category, essential} (from the switch)
_breakdown_lock = threading.Lock()

# Latest sensor context per room (temp / humidity / brightness / occupancy) and a
# rolling feed of what the RL agent just learned — powers the Comfort screen.
import collections  # noqa: E402
_room_context = {}
_recent_learning = collections.deque(maxlen=40)
_context_lock = threading.Lock()

# category -> (display label, chart series token) for the "Where it goes" chart
CATEGORY_META = {
    "heating":  ("Heating",  "var(--chart-4)"),
    "cooling":  ("Cooling",  "var(--chart-2)"),
    "lighting": ("Lights",   "var(--chart-3)"),
    "neutral":  ("Appliances", "var(--chart-6)"),
}

# --------------------------------------------------------------------------- #
# Startup: load model + knowledge base with clear errors instead of tracebacks
# --------------------------------------------------------------------------- #
def load_model(path=MODEL_PATH):
    if not os.path.exists(path):
        sys.exit(
            "[effigence] model file not found: {}\n"
            "            train it first with:  python train_model.py".format(path)
        )
    try:
        with open(path, "rb") as f:
            bundle = pickle.load(f)
        # touch the required keys so a corrupt/foreign pickle fails here, clearly
        return bundle["model"], bundle["features"]
    except Exception as exc:  # noqa: BLE001 - we want a friendly message for any failure
        sys.exit("[effigence] could not load model {}: {}".format(path, exc))


def load_kb(path=KB_PATH):
    if not os.path.exists(path):
        sys.exit("[effigence] knowledge base not found: {}".format(path))
    try:
        with open(path) as f:
            return json.load(f)
    except Exception as exc:  # noqa: BLE001
        sys.exit("[effigence] could not parse knowledge base {}: {}".format(path, exc))


MODEL, FEATURES = load_model()
KB = load_kb()

C = KB["constants"]
PEAK_HOURS = KB["peak_hours"]
APPLIANCES = KB["appliances"]
ROOM_PREFERENCES = KB.get("room_preferences", {})
TIP_TEMPLATES = KB.get("tip_templates", {})
ECO_LABELS = KB.get("eco_score_labels", {})

# learning layer: occupancy patterns (learning.py) + the reinforcement-learning
# controller (rl_agent.py) that chooses each appliance's on/off and learns your
# comfort from overrides.
import learning  # noqa: E402
import rl_agent  # noqa: E402
_LEARN = KB.get("learning", {})
OVERRIDE_THRESHOLD = _LEARN.get("override_threshold", 3)
OVERRIDE_WINDOW_MIN = _LEARN.get("override_window_minutes", 30)
PATTERN_MIN_SAMPLES = _LEARN.get("pattern_min_samples", 5)

# room_preferences uses friendly keys ("lights"/"heater"); map them to categories
PREF_KEY_TO_CATEGORY = {"lights": "lighting", "heater": "heating", "cooler": "cooling"}

DEFAULT_APPLIANCE = {"category": "neutral", "essential": False, "watts": 0}


def eco_label(score):
    """Human label for an eco-score, from knowledge_base.json's eco_score_labels."""
    for t in sorted((int(k) for k in ECO_LABELS), reverse=True):
        if score >= t:
            return ECO_LABELS[str(t)]
    return "Unrated"

# --------------------------------------------------------------------------- #
# Device registry + settings for ONE home (persisted to device_registry.json).
# This home has several devices/rooms — it is not a multi-property platform.
# --------------------------------------------------------------------------- #
REGISTRY_PATH = os.path.join(BASE_DIR, "device_registry.json")
_registry_lock = threading.Lock()

DEFAULT_REGISTRY = {
    "settings": {
        "home_name": "My home",
        "tariff": None,  # None -> use the knowledge-base tariff
        "notify": {"tips": True, "milestones": True},
        "room_prefs": {},  # per-room overrides: {room name: {comfort_temp, auto_off}}
    },
    "rooms": [
        {"id": "room_living", "name": "Living room"},
        {"id": "room_bedroom", "name": "Bedroom"},
        {"id": "room_kitchen", "name": "Kitchen"},
    ],
    "devices": [
        {"id": "dev_living_heater", "name": "Heater", "room_id": "room_living",
         "category": "heating", "watts": 2000, "quantity": 1, "essential": False},
        {"id": "dev_living_lights", "name": "LED lights", "room_id": "room_living",
         "category": "lighting", "watts": 10, "quantity": 4, "essential": False},
        {"id": "dev_living_tv", "name": "TV", "room_id": "room_living",
         "category": "neutral", "watts": 120, "quantity": 1, "essential": False},
        {"id": "dev_living_router", "name": "Wi-Fi router", "room_id": "room_living",
         "category": "neutral", "watts": 10, "quantity": 1, "essential": True},
        {"id": "dev_bed_blanket", "name": "Electric blanket", "room_id": "room_bedroom",
         "category": "heating", "watts": 250, "quantity": 1, "essential": False},
        {"id": "dev_bed_lights", "name": "LED lights", "room_id": "room_bedroom",
         "category": "lighting", "watts": 10, "quantity": 2, "essential": False},
        {"id": "dev_kit_fridge", "name": "Refrigerator", "room_id": "room_kitchen",
         "category": "neutral", "watts": 180, "quantity": 1, "essential": True},
        {"id": "dev_kit_lights", "name": "LED lights", "room_id": "room_kitchen",
         "category": "lighting", "watts": 10, "quantity": 2, "essential": False},
        {"id": "dev_kit_washer", "name": "Washing machine", "room_id": "room_kitchen",
         "category": "neutral", "watts": 600, "quantity": 1, "essential": False},
    ],
}

APPLIANCE_CATEGORIES = ["heating", "cooling", "lighting", "neutral"]


def _clone(obj):
    return json.loads(json.dumps(obj))


def _slug(text):
    keep = "".join(c if c.isalnum() else "_" for c in str(text).lower()).strip("_")
    return keep or "item"


def _save_registry(reg):
    tmp = REGISTRY_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(reg, f, indent=2)
    os.replace(tmp, REGISTRY_PATH)


def _migrate(reg):
    """Older files stored each room as a 'device' with an appliances[] list;
    convert those to the rooms + devices shape."""
    devs = reg.get("devices", [])
    if devs and "room_id" not in devs[0]:
        rooms, new_devs = [], []
        for od in devs:
            rid = od.get("id", "room_" + _slug(od.get("name", "room")))
            rooms.append({"id": rid, "name": od.get("name", "Room")})
            for ap in od.get("appliances", []):
                info = APPLIANCES.get(ap, {})
                new_devs.append({
                    "id": "dev_" + _slug(od.get("name", "")) + "_" + _slug(ap),
                    "name": ap.replace("_", " ").title(), "room_id": rid,
                    "category": info.get("category", "neutral"),
                    "watts": info.get("watts", 100), "quantity": 1,
                    "essential": bool(info.get("essential", False))})
        reg["rooms"], reg["devices"] = rooms, new_devs
    return reg


def _load_registry():
    if not os.path.exists(REGISTRY_PATH):
        _save_registry(DEFAULT_REGISTRY)
        return _clone(DEFAULT_REGISTRY)
    try:
        with open(REGISTRY_PATH) as f:
            reg = json.load(f)
    except Exception:  # noqa: BLE001 - fall back to defaults on a corrupt file
        reg = _clone(DEFAULT_REGISTRY)
    reg.setdefault("rooms", [])
    reg.setdefault("devices", [])
    reg = _migrate(reg)
    s = reg.setdefault("settings", _clone(DEFAULT_REGISTRY["settings"]))
    s.setdefault("home_name", "My home")
    s.setdefault("tariff", None)
    s.setdefault("notify", {"tips": True, "milestones": True})
    s.setdefault("room_prefs", {})
    return reg


_REG = _load_registry()
_BASE_ROOM_PREFS = _clone(ROOM_PREFERENCES)


def _rebuild_room_prefs():
    """Merge saved per-room overrides (keyed by room name) onto the KB prefs."""
    global ROOM_PREFERENCES
    prefs = _clone(_BASE_ROOM_PREFS)
    for room, ov in _REG["settings"].get("room_prefs", {}).items():
        room_prefs = prefs.setdefault(room, {})
        if ov.get("comfort_temp") is not None:
            room_prefs["_override"] = {"temp_c": ov["comfort_temp"]}
        if "auto_off" in ov:
            room_prefs["empty"] = {"lights": "off", "heater": "off"} if ov["auto_off"] else {}
    ROOM_PREFERENCES = prefs


_rebuild_room_prefs()


def current_tariff():
    t = _REG["settings"].get("tariff")
    return float(t) if t else C["tariff_rupees_per_kwh"]


def registry_settings():
    return _clone(_REG["settings"])


def registry_rooms():
    return _clone(_REG["rooms"])


def registry_devices():
    return _clone(_REG["devices"])


def _unique_id(prefix, existing):
    base, did, n = prefix, prefix, 2
    while did in existing:
        did = "{}_{}".format(base, n); n += 1
    return did


def add_room(name):
    with _registry_lock:
        rid = _unique_id("room_" + _slug(name), {r["id"] for r in _REG["rooms"]})
        room = {"id": rid, "name": (name or "New room").strip()}
        _REG["rooms"].append(room)
        _save_registry(_REG)
    return room


def update_room(rid, fields):
    with _registry_lock:
        for r in _REG["rooms"]:
            if r["id"] == rid:
                if fields.get("name"):
                    r["name"] = fields["name"].strip()
                _save_registry(_REG)
                return _clone(r)
    return None


def delete_room(rid):
    with _registry_lock:
        before = len(_REG["rooms"])
        _REG["rooms"] = [r for r in _REG["rooms"] if r["id"] != rid]
        _REG["devices"] = [d for d in _REG["devices"] if d.get("room_id") != rid]
        removed = len(_REG["rooms"]) < before
        if removed:
            _save_registry(_REG)
    return removed


def add_device(name, room_id, category, watts, quantity, essential):
    with _registry_lock:
        did = _unique_id("dev_" + _slug(name), {d["id"] for d in _REG["devices"]})
        dev = {
            "id": did, "name": (name or "New device").strip(), "room_id": room_id,
            "category": category if category in APPLIANCE_CATEGORIES else "neutral",
            "watts": max(0, int(watts or 0)), "quantity": max(1, int(quantity or 1)),
            "essential": bool(essential),
        }
        _REG["devices"].append(dev)
        _save_registry(_REG)
    return dev


def update_device(did, fields):
    with _registry_lock:
        for d in _REG["devices"]:
            if d["id"] == did:
                if fields.get("name"):
                    d["name"] = fields["name"].strip()
                if fields.get("room_id"):
                    d["room_id"] = fields["room_id"]
                if fields.get("category") in APPLIANCE_CATEGORIES:
                    d["category"] = fields["category"]
                if "watts" in fields:
                    d["watts"] = max(0, int(fields["watts"] or 0))
                if "quantity" in fields:
                    d["quantity"] = max(1, int(fields["quantity"] or 1))
                if "essential" in fields:
                    d["essential"] = bool(fields["essential"])
                _save_registry(_REG)
                return _clone(d)
    return None


def delete_device(did):
    with _registry_lock:
        before = len(_REG["devices"])
        _REG["devices"] = [d for d in _REG["devices"] if d["id"] != did]
        removed = len(_REG["devices"]) < before
        if removed:
            _save_registry(_REG)
    return removed


def update_settings(patch):
    with _registry_lock:
        s = _REG["settings"]
        if "home_name" in patch:
            s["home_name"] = (patch["home_name"] or "My home").strip()
        if "tariff" in patch:
            try:
                s["tariff"] = float(patch["tariff"]) if patch["tariff"] not in (None, "") else None
            except (TypeError, ValueError):
                pass
        if "notify" in patch and isinstance(patch["notify"], dict):
            s["notify"].update({k: bool(v) for k, v in patch["notify"].items()})
        if "room_prefs" in patch and isinstance(patch["room_prefs"], dict):
            if patch.get("replace_prefs"):
                s["room_prefs"] = patch["room_prefs"]  # full reset
            else:
                # merge per room, so the Comfort and Settings screens (which each
                # edit different keys of the same room) don't overwrite each other.
                rp = s.setdefault("room_prefs", {})
                for room, vals in patch["room_prefs"].items():
                    if isinstance(vals, dict):
                        rp.setdefault(room, {}).update(vals)
        _save_registry(_REG)
    _rebuild_room_prefs()
    return registry_settings()


# --------------------------------------------------------------------------- #
# Prediction
# --------------------------------------------------------------------------- #
def predict_kwh(temp_c, occupancy, supply, base_load, daylight_hrs=12):
    hdd = max(0.0, C["hdd_base_c"] - temp_c)
    cdd = max(0.0, temp_c - C["cdd_base_c"])
    daylight_loss = max(0.0, C["daylight_ref_hrs"] - daylight_hrs)
    row = pd.DataFrame([{
        "base_load_kwh": base_load, "hdd": hdd, "cdd": cdd,
        "daylight_loss": daylight_loss, "supply_factor": supply,
        "occupancy": occupancy,
    }])[FEATURES]
    pred = float(MODEL.predict(row)[0])
    return max(pred, 0.0)


def to_carbon_cost(kwh):
    co2 = kwh * C["emission_factor_kg_per_kwh"]
    cost = kwh * current_tariff()
    trees = co2 / C["kg_co2_per_tree_month"]
    return round(co2, 2), round(cost, 2), round(trees, 2)


# --------------------------------------------------------------------------- #
# Decision engine (driven by room_preferences + tip_templates)
# --------------------------------------------------------------------------- #
def _appliance(name):
    """Look up an appliance, defaulting unknown names to neutral/non-essential."""
    return APPLIANCES.get(name, DEFAULT_APPLIANCE)


def _comfort_temp(prefs):
    """Highest preferred comfort temp across a room's occupied states, if any."""
    temps = [
        state["temp_c"]
        for key, state in prefs.items()
        if isinstance(state, dict) and "temp_c" in state
    ]
    return max(temps) if temps else None


def _empty_off_categories(prefs):
    """Categories a room's 'empty' preference explicitly wants switched off."""
    empty = prefs.get("empty", {})
    return {
        PREF_KEY_TO_CATEGORY[k]
        for k, v in empty.items()
        if k in PREF_KEY_TO_CATEGORY and v == "off"
    }


def _tip(key, **kw):
    """Render a tip_templates message, falling back gracefully if missing."""
    template = TIP_TEMPLATES.get(key)
    if not template:
        return None
    try:
        return template.format(**kw)
    except (KeyError, IndexError):
        return template


def _gate_actions(category, ctx):
    """Which actions are sane to even consider in an occupied room (safety
    envelope). The RL agent only ever chooses among these — it can never heat a
    hot room or cool a cold one."""
    t = ctx["temp"]
    if category == "heating":
        return ["off", "on"] if t < 24 else ["off"]
    if category == "cooling":
        return ["off", "on"] if t > 20 else ["off"]
    if category == "lighting":
        return ["off", "on"]
    return ["off"]


def _reason_for(category, action, occupied, explored):
    if not occupied:
        return "room empty"
    if explored:
        return "learning (trying an option)"
    label = {"heating": "heater", "cooling": "cooling", "lighting": "light"}.get(category, category)
    return "learned: {} {}".format(label, action)


def decide(reading, device_id="unknown"):
    """Decide the target state of every controllable appliance.

    A reinforcement-learning agent (``rl_agent``) chooses on/off for each
    heating / cooling / lighting load within a fixed safety envelope, then learns
    from whether the user accepts or undoes the command. Essential loads (fridge,
    router) and custom 'appliance' devices are never controlled.
    """
    commands = []
    hour = datetime.datetime.now().hour
    room = reading.get("room", "?")
    occupied = reading.get("occupancy", True)
    is_weekend = datetime.datetime.now().weekday() >= 5
    ctx = {
        "room": room, "temp": reading.get("temperature_c", 18),
        "occupied": bool(occupied), "ambient": reading.get("ambient_light", 0),
        "humidity": reading.get("humidity"), "hour": hour, "weekend": is_weekend,
    }

    for sw in reading.get("switches", []):
        name = sw["name"]
        state = sw.get("state", "off")
        info = _appliance(name)
        # a switch may carry its own category / essential (custom devices); fall
        # back to the knowledge base when it doesn't.
        category = sw.get("category") or info.get("category", "neutral")
        essential = sw["essential"] if "essential" in sw else info.get("essential", False)

        if essential or category not in ("heating", "cooling", "lighting"):
            continue  # only discretionary comfort loads are agent-controlled

        # SAFETY ENVELOPE: empty room -> only OFF is allowed (nothing to explore).
        allowed = ["off"] if not occupied else _gate_actions(category, ctx)

        nominal_watts = info.get("watts") or sw.get("power_w", 0)
        action, explored = rl_agent.choose_action(
            category, ctx, allowed, nominal_watts, device_id, name)

        if action != state:  # only command a change
            commands.append({
                "switch": name, "command": action,
                "reason": _reason_for(category, action, occupied, explored),
                "category": category,
                "watts": sw.get("power_w", 0) or nominal_watts,
            })

    return commands


def format_command_message(cmd, room):
    """Human message for one command, from tip_templates where one fits."""
    reason = cmd["reason"]
    device = cmd["switch"]
    action = cmd["command"]
    kwh = round(cmd.get("watts", 0) / 1000.0, 2)
    if reason == "room empty":
        return _tip("room_empty", device=device, kwh=kwh) or \
            "{} switched off — room empty.".format(device)
    if reason.startswith("learned:"):
        return "{} switched {} — learned from your habits.".format(device, action)
    if reason.startswith("learning"):
        return "{} switched {} — trying this to learn what you prefer.".format(device, action)
    return "{} {} ({})".format(device, action, reason)


def build_response(reading, device_id=None):
    device_id = device_id or reading.get("device_id", "unknown")
    room = reading.get("room", "unknown")
    hour = datetime.datetime.now().hour
    occupied = reading.get("occupancy", True)
    is_weekend = datetime.datetime.now().weekday() >= 5
    peak = hour in PEAK_HOURS
    ctx = {
        "room": room, "temp": reading.get("temperature_c", 18),
        "occupied": bool(occupied), "ambient": reading.get("ambient_light", 0),
        "humidity": reading.get("humidity"), "hour": hour, "weekend": is_weekend,
    }

    total_w = sum(s.get("power_w", 0) for s in reading.get("switches", []))
    base_load = total_w / 1000.0
    kwh_est = predict_kwh(
        temp_c=reading.get("temperature_c", 18),
        occupancy=1.0 if occupied else 0.0,
        supply=reading.get("supply_factor", 0.95),
        base_load=base_load,
        daylight_hrs=reading.get("daylight_hrs", 12),
    )
    co2, cost, trees = to_carbon_cost(kwh_est)

    # 1) LEARN: grade the commands we issued last time against what the user did.
    learned = rl_agent.settle(device_id, ctx, reading.get("switches", []), peak, OVERRIDE_WINDOW_MIN)
    learning.update_room_pattern(room, hour, occupied)
    # 2) DECIDE: choose new commands (also records them for next-round grading).
    commands = decide(reading, device_id)

    # 'waste' = loads we had to switch off/cut (turning something ON for comfort
    # is never waste), so eco-score reflects how much the room was over-consuming.
    waste = sum(1 for c in commands if c["command"] in ("off", "reduce"))
    eco_score = max(0, 100 - waste * 12)

    if not commands:
        msg = _tip("good_job", kwh=round(kwh_est, 2), trees=trees) or "All good."
    else:
        msg = " ".join(format_command_message(c, room) for c in commands)

    typical = learning.typical_occupancy(room, hour, PATTERN_MIN_SAMPLES)
    if not occupied and typical is not None and typical < 0.2:
        msg += " " + (_tip("pattern_insight", room=room, pct=int(typical * 100))
                      or "{} is usually quiet around now too.".format(room))

    return {
        "device_id": device_id,
        "room": room,
        "commands": commands,
        "estimated_kwh": round(kwh_est, 2),
        "co2_kg": co2,
        "cost_rupees": cost,
        "trees_month": trees,
        "eco_score": eco_score,
        "eco_label": eco_label(eco_score),
        "message": msg,
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "learned_this_step": learned,
        "agent_view": {
            cat: rl_agent.explain(cat, ctx) for cat in ("heating", "cooling", "lighting")
        },
        "estimate_scope": (
            "Full-day estimate under current conditions - recalculated fresh on "
            "every reading, not a running total."
        ),
    }


# --------------------------------------------------------------------------- #
# Logging
# --------------------------------------------------------------------------- #
def _label(reading, response):
    """A human label for each device. In this single home the friendly room /
    device name is the label; the training households only matter to the model."""
    household = reading.get("household")
    room = response["room"]
    if household:
        return "{} {}".format(household, room)
    if room and room != "unknown":
        return room
    return response["device_id"]


def log_prediction(reading, response, path=LOG_PATH):
    row = {
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "device_id": response["device_id"],
        "household": reading.get("household", ""),
        "room": response["room"],
        "label": _label(reading, response),
        "estimated_kwh": response["estimated_kwh"],
        "co2_kg": response["co2_kg"],
        "cost_rupees": response["cost_rupees"],
        "eco_score": response["eco_score"],
        "message": response["message"],
    }
    with _log_lock:
        new_file = not os.path.exists(path)
        with open(path, "a", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=LOG_FIELDS)
            if new_file:
                writer.writeheader()
            writer.writerow(row)


def read_log(path=LOG_PATH):
    if not os.path.exists(path):
        return pd.DataFrame(columns=LOG_FIELDS)
    # empty cells (e.g. the vestigial 'household' column) read back as NaN, which
    # jsonify emits as invalid JSON — blank them so the API stays valid JSON.
    return pd.read_csv(path).fillna("")


# --------------------------------------------------------------------------- #
# Month-end projection (each logged row is a full-day estimate at its timestamp)
# --------------------------------------------------------------------------- #
def _daily_estimates(room=None):
    df = read_log()
    if df.empty:
        return pd.Series(dtype=float)
    if room:
        df = df[df["room"] == room]
    if df.empty:
        return pd.Series(dtype=float)
    df["date"] = pd.to_datetime(df["timestamp"]).dt.date
    return df.groupby("date")["estimated_kwh"].mean().sort_index()


def compute_projection(room=None):
    daily = _daily_estimates(room)
    now = datetime.datetime.now()
    days_in_month = calendar.monthrange(now.year, now.month)[1]

    month_daily = daily[[d.year == now.year and d.month == now.month for d in daily.index]] \
        if len(daily) else daily
    if month_daily.empty:
        return {"month": now.strftime("%B %Y"), "days_in_month": days_in_month,
                "days_elapsed": 0, "status": "not enough data yet this month"}

    days_elapsed = len(month_daily)
    days_remaining = max(0, days_in_month - days_elapsed)
    kwh_so_far = round(float(month_daily.sum()), 2)
    plain_projection = round(float(month_daily.mean()) * days_in_month, 2)
    recent = daily.tail(7)
    recent_projection = round(kwh_so_far + float(recent.mean()) * days_remaining, 2)

    def money(kwh):
        co2, cost, trees = to_carbon_cost(kwh)
        return {"kwh": round(kwh, 2), "co2_kg": co2, "cost_rupees": cost, "tree_months": trees}

    return {
        "month": now.strftime("%B %Y"), "days_elapsed": days_elapsed,
        "days_in_month": days_in_month, "days_remaining": days_remaining,
        "month_to_date": money(kwh_so_far),
        "projection_plain_average": money(plain_projection),
        "projection_recent_trend": money(recent_projection),
        "recent_days": len(recent),
    }


# --------------------------------------------------------------------------- #
# Flask app
# --------------------------------------------------------------------------- #
app = Flask(__name__)
app.config["TEMPLATES_AUTO_RELOAD"] = True  # pick up template edits without a restart


@app.route("/reading", methods=["POST"])
def reading():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "invalid JSON body; expected a sensor reading object"}), 400
    try:
        response = build_response(data)
    except Exception as exc:  # noqa: BLE001 - never crash the loop on one bad reading
        return jsonify({"error": "could not process reading: {}".format(exc)}), 400

    log_prediction(data, response)
    update_breakdown(data)
    _record_context(data, response)
    print("[{:%H:%M:%S}] {:12s} -> {} (eco {})".format(
        datetime.datetime.now(), data.get("room", "?"), response["message"],
        response["eco_score"]))
    return jsonify(response)


def _record_context(reading, response):
    """Remember each room's latest sensor context + any learning it produced."""
    room = reading.get("room", "?")
    now = datetime.datetime.now().isoformat(timespec="seconds")
    with _context_lock:
        _room_context[room] = {
            "temp": reading.get("temperature_c"),
            "humidity": reading.get("humidity"),
            "ambient": reading.get("ambient_light"),
            "occupied": bool(reading.get("occupancy", True)),
            "updated": now,
        }
        for ev in response.get("learned_this_step", []) or []:
            _recent_learning.appendleft({**ev, "room": room, "time": now})


def update_breakdown(reading):
    """Record the latest per-category and per-appliance power draw for a device."""
    device_id = reading.get("device_id", "unknown")
    cats, apps = {}, {}
    for sw in reading.get("switches", []):
        if sw.get("state") != "on":
            continue
        name = sw["name"]
        watts = float(sw.get("power_w", 0) or 0)
        category = sw.get("category") or _appliance(name).get("category", "neutral")
        if category not in CATEGORY_META:
            category = "neutral"
        cats[category] = cats.get(category, 0.0) + watts
        apps[name] = apps.get(name, 0.0) + watts
        # remember each appliance's real category/essential (from the switch) so
        # custom device names still get the right type, not a KB-name guess.
        _appliance_meta[name] = {
            "category": category,
            "essential": sw["essential"] if "essential" in sw else _appliance(name).get("essential", False),
        }
    with _breakdown_lock:
        _breakdown_by_device[device_id] = cats
        _appliance_by_device[device_id] = apps


# --------------------------------------------------------------------------- #
# Aggregates shared across the six screens (all traced to real predictions)
# --------------------------------------------------------------------------- #
def _fleet_summary():
    """Latest reading per place, summed into headline figures."""
    df = read_log()
    if df.empty:
        return {"places": 0, "kwh": 0.0, "co2": 0.0, "cost": 0.0, "eco": 0, "trees": 0.0}
    latest = df.groupby("label", as_index=False).last()
    co2 = float(latest["co2_kg"].sum())
    return {
        "places": int(len(latest)),
        "kwh": round(float(latest["estimated_kwh"].sum()), 2),
        "co2": round(co2, 2),
        "cost": round(float(latest["cost_rupees"].sum()), 2),
        "eco": int(round(float(latest["eco_score"].mean()))),
        "trees": round(co2 / C["kg_co2_per_tree_month"], 2),
    }


def _appliances_sorted():
    """Fleet-wide per-appliance power (watts), biggest first."""
    with _breakdown_lock:
        totals = {}
        for apps in _appliance_by_device.values():
            for name, w in apps.items():
                totals[name] = totals.get(name, 0.0) + w
    out = []
    for name, w in totals.items():
        if w <= 0:
            continue
        meta = _appliance_meta.get(name) or _appliance(name)
        out.append({
            "name": name, "label": name.replace("_", " ").title(),
            "category": meta.get("category", "neutral"), "watts": round(w, 1),
            "essential": bool(meta.get("essential", False)),
        })
    out.sort(key=lambda d: d["watts"], reverse=True)
    return out


def _appliance_tip(name, category, watts, essential):
    """A per-appliance suggestion built from real numbers + tip_templates."""
    kwh = watts / 1000.0
    rupees = round(kwh * current_tariff(), 1)
    co2 = round(kwh * C["emission_factor_kg_per_kwh"], 2)
    if essential:
        return "Essential — about {} kWh each hour. Keep it running.".format(round(kwh, 2))
    if category == "heating":
        return _tip("heating_peak", rupees=rupees) or \
            "Avoid peak hours — about ₹{} an hour to run.".format(rupees)
    if category == "lighting":
        return "Turn off in daylight — saves about {} kWh an hour.".format(round(kwh, 2))
    if category == "cooling":
        return "Use a timer — about {} kg CO₂ for every hour on.".format(co2)
    return "About {} kWh an hour. Switch it off when you're done.".format(round(kwh, 2))


ASSISTANT_PROMPTS = [
    {"id": "summary", "q": "How am I doing right now?"},
    {"id": "biggest", "q": "What's using the most power?"},
    {"id": "peak", "q": "Am I in a peak-price hour?"},
    {"id": "carbon", "q": "What's my carbon footprint?"},
    {"id": "save", "q": "How can I save more?"},
]


def _assistant_reply(intent):
    """Template-driven assistant (v1) — every reply uses real, live numbers."""
    s = _fleet_summary()
    if s["places"] == 0:
        return ("I don't have any readings yet. Start the simulator (or a device) "
                "and I'll have real numbers for you in a moment.")
    peak_lo, peak_hi = min(PEAK_HOURS), max(PEAK_HOURS) + 1

    if intent == "biggest":
        apps = _appliances_sorted()
        if not apps:
            return "Nothing is switched on across your places right now."
        a = apps[0]
        kw = round(a["watts"] / 1000.0, 2)
        return ("Right now your {} is the biggest draw, at about {} kW. That's roughly "
                "{} kg CO₂ and ₹{} for every hour it stays on.").format(
                    a["label"], kw, round(kw * C["emission_factor_kg_per_kwh"], 2),
                    round(kw * current_tariff(), 1))

    if intent == "peak":
        if datetime.datetime.now().hour in PEAK_HOURS:
            heating = [a for a in _appliances_sorted() if a["category"] == "heating"]
            if heating:
                rupees = round(heating[0]["watts"] / 1000.0 * current_tariff(), 1)
                tip = _tip("heating_peak", rupees=rupees)
                return (tip or "Your {} is running in a peak-price hour.".format(heating[0]["label"])) + \
                    " Peak is {}:00–{}:00.".format(peak_lo, peak_hi)
            return ("Yes — it's a peak-price hour right now ({}:00–{}:00). Heavy "
                    "appliances cost more until it passes.").format(peak_lo, peak_hi)
        return ("No — you're outside peak pricing right now. Peak is {}:00–{}:00, "
                "so it's a good time for heavy loads.").format(peak_lo, peak_hi)

    if intent == "carbon":
        return ("This cycle your places have given off about {} kg CO₂ — roughly "
                "{} tree-months of carbon to absorb. Smaller is better!").format(s["co2"], s["trees"])

    if intent == "save":
        df = read_log()
        tips = []
        if not df.empty:
            for m in df.tail(40)["message"].tolist()[::-1]:
                if isinstance(m, str) and not m.startswith("Nice") and m not in tips:
                    tips.append(m)
                if len(tips) >= 2:
                    break
        if tips:
            return "Here's what would help most right now: " + "  ".join("• " + t for t in tips)
        return ("You're already running efficiently — nothing wasteful is on right now. "
                "Your eco-score is {}/100.").format(s["eco"])

    return ("Your {} places are drawing about {} units right now — roughly {} kg CO₂ "
            "and ₹{} so far. Your eco-score is {}/100.").format(
                s["places"], s["kwh"], s["co2"], int(s["cost"]), s["eco"])


# --------------------------------------------------------------------------- #
# JSON API (every figure traces back to a real /reading prediction)
# --------------------------------------------------------------------------- #
@app.route("/api/latest")
def api_latest():
    """Most recent logged reading per switchboard (household/room)."""
    df = read_log()
    if df.empty:
        return jsonify([])
    latest = df.groupby("label", as_index=False).last()
    return jsonify(latest.to_dict(orient="records"))


@app.route("/api/series")
def api_series():
    """kWh time-series per switchboard plus a combined total, for the charts."""
    df = read_log()
    if df.empty:
        return jsonify({"labels": [], "rooms": {}, "combined": []})
    df = df.tail(400)
    labels = sorted(df["timestamp"].unique())
    rooms = {}
    for label, g in df.groupby("label"):
        by_ts = g.groupby("timestamp")["estimated_kwh"].sum()
        rooms[label] = [round(float(by_ts.get(ts, 0)), 2) for ts in labels]
    combined = [round(sum(rooms[r][i] for r in rooms), 2) for i in range(len(labels))]
    return jsonify({"labels": labels, "rooms": rooms, "combined": combined})


@app.route("/api/feed")
def api_feed():
    """Most recent action/message rows for the live feed."""
    df = read_log()
    if df.empty:
        return jsonify([])
    rows = df.tail(20).iloc[::-1]
    return jsonify(rows[["timestamp", "label", "message", "eco_score"]].to_dict(orient="records"))


@app.route("/api/breakdown")
def api_breakdown():
    """Fleet-wide 'where it goes' — power by appliance category (watts)."""
    with _breakdown_lock:
        totals = {}
        for cats in _breakdown_by_device.values():
            for category, watts in cats.items():
                totals[category] = totals.get(category, 0.0) + watts
    out = [
        {"label": CATEGORY_META[c][0], "color": CATEGORY_META[c][1], "value": round(w, 1)}
        for c, w in totals.items() if w > 0
    ]
    out.sort(key=lambda d: d["value"], reverse=True)
    return jsonify(out)


@app.route("/api/appliances")
def api_appliances():
    """Per-appliance usage + a plain-language tip for the Device Details screen."""
    out = []
    for a in _appliances_sorted():
        kwh = a["watts"] / 1000.0
        meta = CATEGORY_META.get(a["category"], CATEGORY_META["neutral"])
        row = dict(a)
        row["kwh_hr"] = round(kwh, 3)
        row["co2_hr"] = round(kwh * C["emission_factor_kg_per_kwh"], 3)
        row["cost_hr"] = round(kwh * current_tariff(), 2)
        row["color"] = meta[1]
        row["cat_label"] = meta[0]
        row["tip"] = _appliance_tip(a["name"], a["category"], a["watts"], a["essential"])
        out.append(row)
    return jsonify(out)


@app.route("/api/summary")
def api_summary():
    """Headline figures + the constants screens need to explain them."""
    s = _fleet_summary()
    s["peak_now"] = datetime.datetime.now().hour in PEAK_HOURS
    s["peak_lo"] = min(PEAK_HOURS)
    s["peak_hi"] = max(PEAK_HOURS) + 1
    s["emission_factor"] = C["emission_factor_kg_per_kwh"]
    s["tariff"] = current_tariff()
    s["kg_per_tree_month"] = C["kg_co2_per_tree_month"]
    s["eco_label"] = eco_label(s["eco"]) if s["places"] else "Unrated"
    return jsonify(s)


@app.route("/api/assistant")
def api_assistant():
    """Template-driven assistant reply for a chosen intent (v1, not an LLM)."""
    intent = request.args.get("intent", "summary")
    if intent not in {p["id"] for p in ASSISTANT_PROMPTS}:
        intent = "summary"
    return jsonify({"intent": intent, "reply": _assistant_reply(intent), "prompts": ASSISTANT_PROMPTS})


# --------------------------------------------------------------------------- #
# Device registry + settings API (backs the Add/Edit/Remove + Settings flows)
# --------------------------------------------------------------------------- #
def _home_state():
    """Rooms (with their latest live reading) + the devices inside each."""
    df = read_log()
    latest = {}
    if not df.empty:
        g = df.groupby("label", as_index=False).last()
        latest = {r["label"]: r for r in g.to_dict(orient="records")}
    devices = registry_devices()
    name_by_room = {rm["id"]: rm["name"] for rm in registry_rooms()}
    out_rooms = []
    for rm in registry_rooms():
        devs = [d for d in devices if d.get("room_id") == rm["id"]]
        st = {"id": rm["id"], "name": rm["name"], "device_count": len(devs)}
        r = latest.get(rm["name"])
        if r is not None:
            st.update({"waiting": False, "kwh": round(float(r["estimated_kwh"]), 2),
                       "eco": int(r["eco_score"]), "co2": round(float(r["co2_kg"]), 2),
                       "cost": round(float(r["cost_rupees"]), 2),
                       "updated": r["timestamp"], "message": r["message"]})
        else:
            st["waiting"] = True
        out_rooms.append(st)
    for d in devices:
        d["room_name"] = name_by_room.get(d.get("room_id"), "")
        d["cat_label"] = CATEGORY_META.get(d.get("category", "neutral"), ("Appliances", ""))[0]
    return {"rooms": out_rooms, "devices": devices}


@app.route("/api/home")
def api_home():
    return jsonify(_home_state())


@app.route("/api/rooms", methods=["GET", "POST"])
def api_rooms():
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        name = (data.get("name") or "").strip()
        if not name:
            return jsonify({"error": "Please give the room a name."}), 400
        return jsonify(add_room(name)), 201
    return jsonify(registry_rooms())


@app.route("/api/rooms/<rid>", methods=["PUT", "PATCH", "DELETE"])
def api_room(rid):
    if request.method == "DELETE":
        return (jsonify({"ok": True}) if delete_room(rid)
                else (jsonify({"error": "That room is already gone."}), 404))
    room = update_room(rid, request.get_json(silent=True) or {})
    return jsonify(room) if room else (jsonify({"error": "Couldn't find that room."}), 404)


@app.route("/api/devices", methods=["GET", "POST"])
def api_devices():
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        name = (data.get("name") or "").strip()
        if not name:
            return jsonify({"error": "Please give your device a name."}), 400
        if not data.get("room_id"):
            return jsonify({"error": "Please choose which room it's in."}), 400
        dev = add_device(name, data["room_id"], data.get("category", "neutral"),
                         data.get("watts", 0), data.get("quantity", 1), data.get("essential", False))
        return jsonify(dev), 201
    return jsonify(registry_devices())


@app.route("/api/devices/<did>", methods=["PUT", "PATCH", "DELETE"])
def api_device(did):
    if request.method == "DELETE":
        return (jsonify({"ok": True}) if delete_device(did)
                else (jsonify({"error": "That device is already gone."}), 404))
    dev = update_device(did, request.get_json(silent=True) or {})
    return jsonify(dev) if dev else (jsonify({"error": "Couldn't find that device."}), 404)


@app.route("/api/settings", methods=["GET", "PUT", "PATCH"])
def api_settings():
    if request.method in ("PUT", "PATCH"):
        return jsonify(update_settings(request.get_json(silent=True) or {}))
    s = registry_settings()
    s["tariff_effective"] = current_tariff()
    s["kb_tariff"] = C["tariff_rupees_per_kwh"]
    s["rooms"] = [rm["name"] for rm in registry_rooms()]
    # per-room comfort defaults from the knowledge base (matched by slug)
    defaults = {}
    for rm in registry_rooms():
        base = _BASE_ROOM_PREFS.get(_slug(rm["name"]), _BASE_ROOM_PREFS.get("default", {}))
        temps = [v["temp_c"] for v in base.values() if isinstance(v, dict) and "temp_c" in v]
        defaults[rm["name"]] = max(temps) if temps else 21
    s["room_defaults"] = defaults
    return jsonify(s)


@app.route("/api/catalog")
def api_catalog():
    """Common appliances from the knowledge base, to prefill the device form."""
    cat = [{"name": n, "label": n.replace("_", " ").title(),
            "category": info.get("category", "neutral"), "watts": info.get("watts", 0),
            "essential": bool(info.get("essential", False))}
           for n, info in APPLIANCES.items()]
    cat.sort(key=lambda a: a["label"])
    return jsonify(cat)


def _comfort_block(room_name):
    """The room's comfort thresholds — knowledge-base defaults, overridden by
    anything the user has edited in the app (settings.room_prefs)."""
    base = _BASE_ROOM_PREFS.get(_slug(room_name), _BASE_ROOM_PREFS.get("default", {})).get("comfort", {})
    out = {
        "heat_below_c": base.get("heat_below_c", 18),
        "cool_above_c": base.get("cool_above_c", 26),
        "light_below": base.get("light_below", 40),
    }
    ov = _REG["settings"].get("room_prefs", {}).get(room_name, {})
    for k in out:
        if ov.get(k) is not None:
            out[k] = ov[k]
    return out


@app.route("/api/agent")
def api_agent():
    """Per-room comfort picture: latest sensor context, the target comfort band,
    what the RL agent has learned, and what it would do right now — plus a feed of
    recent learning. Powers the Comfort screen and the dashboard comfort table."""
    now = datetime.datetime.now()
    with _context_lock:
        ctx_by_room = dict(_room_context)
        recent = list(_recent_learning)[:20]
    devices = registry_devices()
    rooms_out = []
    for rm in registry_rooms():
        room = rm["name"]
        stored = ctx_by_room.get(room, {})
        temp = stored.get("temp")
        cb = _comfort_block(room)
        ectx = {
            "room": room, "temp": temp if temp is not None else 18,
            "occupied": stored.get("occupied", True), "ambient": stored.get("ambient", 30),
            "humidity": stored.get("humidity"), "hour": now.hour, "weekend": now.weekday() >= 5,
        }
        agent = {c: rl_agent.explain(c, ectx) for c in ("heating", "cooling", "lighting")}
        state = "unknown"
        if temp is not None:
            state = "cold" if temp < cb["heat_below_c"] else \
                    "warm" if temp > cb["cool_above_c"] else "comfortable"
        devs = [{
            "name": d["name"], "category": d.get("category", "neutral"),
            "cat_label": CATEGORY_META.get(d.get("category", "neutral"), ("Appliances", ""))[0],
            "watts": d.get("watts", 0) * max(1, d.get("quantity", 1)),
            "essential": bool(d.get("essential", False)),
        } for d in devices if d.get("room_id") == rm["id"]]
        rooms_out.append({
            "room": room, "context": stored, "state": state,
            "comfort": dict(cb,
                            learned_heat_c=rl_agent.learned_comfort_temperature(room, "heating"),
                            learned_cool_c=rl_agent.learned_comfort_temperature(room, "cooling")),
            "agent": agent, "devices": devs,
        })
    return jsonify({"rooms": rooms_out, "recent": recent})


# --------------------------------------------------------------------------- #
# Screens (server-rendered; data hydrated client-side from the API above)
# --------------------------------------------------------------------------- #
@app.route("/")
@app.route("/dashboard")
def home():
    return render_template("home.html", active="home", title="Home", crumb=None)


@app.route("/energy")
def energy():
    return render_template("energy.html", active="energy", title="Energy", crumb=None)


@app.route("/carbon")
def carbon():
    return render_template("carbon.html", active="carbon", title="Carbon", crumb=None)


@app.route("/devices")
def devices():
    return render_template("devices.html", active="devices", title="Your devices", crumb=None)


@app.route("/assistant")
def assistant():
    return render_template("assistant.html", active="assistant", title="Assistant", crumb=None)


@app.route("/rewards")
def rewards():
    return render_template("rewards.html", active="rewards", title="Rewards", crumb=None)


@app.route("/settings")
def settings():
    return render_template("settings.html", active="settings", title="Settings", crumb=None)


@app.route("/forecast")
def forecast():
    return render_template("forecast.html", active="forecast", title="Forecast", crumb=None)


@app.route("/comfort")
def comfort_screen():
    return render_template("comfort.html", active="comfort", title="Comfort", crumb=None)


@app.route("/projection")
def projection():
    """Month-end outlook JSON (flat average vs recent-trend), optionally per room."""
    return jsonify(compute_projection(request.args.get("room")))


@app.route("/history")
def history():
    df = read_log()
    rooms = sorted(r for r in df["room"].astype(str).unique() if r and r != "unknown") if not df.empty else []
    sel_room = request.args.get("room", "")
    if sel_room:
        df = df[df["room"] == sel_room]
    try:
        sel_n = int(request.args.get("n", 50))
    except (TypeError, ValueError):
        sel_n = 50
    sel_n = max(10, min(200, sel_n))
    df = df.tail(sel_n).iloc[::-1]
    return render_template("history.html", active="history", title="Check-up history",
                           crumb="Reports", rows=df.to_dict(orient="records"), fields=LOG_FIELDS,
                           rooms=rooms, sel_room=sel_room, sel_n=sel_n)


@app.route("/healthz")
def healthz():
    return "Effigence brain is running. POST sensor JSON to /reading, or open /"


def selftest():
    samples = [
        {"device_id": "sb01", "room": "living_room", "temperature_c": 3, "occupancy": False,
         "ambient_light": 20, "switches": [{"name": "heater", "power_w": 1980, "state": "on"},
                                            {"name": "led_bulb", "power_w": 40, "state": "on"}]},
        {"device_id": "sb01", "room": "living_room", "temperature_c": 3, "occupancy": True,
         "ambient_light": 20, "switches": [{"name": "heater", "power_w": 1980, "state": "on"}]},
        {"device_id": "sb01", "room": "bedroom", "temperature_c": 22, "occupancy": True,
         "ambient_light": 80, "switches": [{"name": "led_bulb", "power_w": 40, "state": "on"},
                                           {"name": "refrigerator", "power_w": 180, "state": "on"}]},
    ]
    for s in samples:
        r = build_response(s)
        print(s["room"], s["temperature_c"], s["occupancy"])
        print(json.dumps(r, indent=2))


# --------------------------------------------------------------------------- #
# Demo mode (DEMO_MODE=1): on cloud deploys the brain feeds itself readings so
# the app is alive with real predictions — no hardware or simulator process.
# Runs a winter day, so the decision engine has real waste to catch.
# --------------------------------------------------------------------------- #
def _demo_loop():
    import time
    import simulate_devices as sim
    profile = sim.month_profile(pd.read_csv(os.path.join(BASE_DIR, "effigence_household_daily.csv")))
    while True:
        try:
            now = datetime.datetime.now().replace(month=1, day=min(datetime.datetime.now().day, 28))
            for room in registry_rooms():
                devs = [d for d in registry_devices() if d.get("room_id") == room["id"]]
                reading = sim.make_reading(room, devs, now, profile)
                response = build_response(reading)
                log_prediction(reading, response)
                update_breakdown(reading)
            # keep the log a demo-friendly size on long-running instances
            df = read_log()
            if len(df) > 4000:
                with _log_lock:
                    df.tail(3000).to_csv(LOG_PATH, index=False)
        except Exception:  # noqa: BLE001 - a demo hiccup must never kill the app
            pass
        time.sleep(20)


if os.environ.get("DEMO_MODE") == "1":
    threading.Thread(target=_demo_loop, daemon=True).start()


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        app.run(host="0.0.0.0", port=5000)
