"""
Effigence dashboard API.

Serves the React/shadcn dashboard (web/dist) and the JSON it runs on, from its
own port so brain.py keeps 5000 for the ESP32 boards.

Data sources
  database.db          read-only  - raw sensor samples written by brain.py
  dashboard_history.db read-write - 5-minute energy rollups (see analytics.py)
  brain.py /health     HTTP       - live state with no table (the smart switch)
  dashboard_registry.json         - rooms, devices, settings (tariff etc.)

Energy and cost are CUMULATIVE: measured power is integrated over time into
rollup buckets, and cost is that energy times the tariff from settings.
"""

import datetime
import json
import math
import os
import sqlite3
import threading
import time
import urllib.request

from flask import Blueprint, jsonify, request, send_from_directory

import analytics

BRAIN_URL = os.environ.get("EFFIGENCE_BRAIN_URL", "http://127.0.0.1:5000")
DASHBOARD_PORT = int(os.environ.get("EFFIGENCE_DASHBOARD_PORT", "5001"))
# A hosted copy with no boards attached generates its own readings. Surface that
# everywhere, so a demo can never be read as somebody's real home.
DEMO_MODE = os.environ.get("DEMO_MODE", "").strip() in ("1", "true", "yes", "on")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("EFFIGENCE_DB") or os.path.join(BASE_DIR, "database.db")
if not os.path.isabs(DB_PATH):
    DB_PATH = os.path.join(BASE_DIR, DB_PATH)
REGISTRY_PATH = os.path.join(BASE_DIR, "dashboard_registry.json")
DIST_DIR = os.path.join(BASE_DIR, "web", "dist")

SUPPLY_VOLTAGE = 230.0
NOISE_FLOOR_W = 8.0            # noise with a stable zero is a few watts
EMISSION_FACTOR = 0.73          # kg CO2 per kWh
TARIFF_RS = 6.0                 # default rupees per kWh
KG_PER_TREE_MONTH = 21.0
PEAK_HOURS = [18, 19, 20, 21]

ROOM_LABEL = "Living room"
ROOM_ID = "room_living"
# The smart switch has no meter on it, so any wattage here would be a guess.
# Set to 0 so every power figure on the dashboard is MEASURED only; the
# light's ON/OFF state is still real and still shown. Put a number here if you
# ever want to estimate it again.
SWITCH_LIGHT_WATTS = 0.0
ROLLUP_EVERY_S = 10


# --------------------------------------------------------------------------- #
# db helpers
# --------------------------------------------------------------------------- #
def _db():
    con = sqlite3.connect("file:%s?mode=ro" % DB_PATH, uri=True, timeout=3)
    con.row_factory = sqlite3.Row
    return con


def _q(sql, args=()):
    try:
        with _db() as con:
            return [dict(r) for r in con.execute(sql, args).fetchall()]
    except Exception:
        return []


def _clean(x, default=0.0):
    try:
        v = float(x)
        return default if (math.isnan(v) or math.isinf(v)) else v
    except (TypeError, ValueError):
        return default


# --------------------------------------------------------------------------- #
# registry
# --------------------------------------------------------------------------- #
DEFAULT_REGISTRY = {
    "settings": {"home_name": "My home", "tariff": None,
                 "notify": {"tips": True, "milestones": True}, "room_prefs": {}},
    "rooms": [{"id": ROOM_ID, "name": ROOM_LABEL}],
    "devices": [
        {"id": "dev_socket", "name": "Smart socket", "room_id": ROOM_ID,
         "category": "neutral", "watts": 0, "quantity": 1, "essential": False},
        {"id": "dev_light", "name": "Smart light", "room_id": ROOM_ID,
         "category": "lighting", "watts": SWITCH_LIGHT_WATTS, "quantity": 1, "essential": False},
        {"id": "dev_sensor", "name": "Room sensor", "room_id": ROOM_ID,
         "category": "neutral", "watts": 1, "quantity": 1, "essential": True},
    ],
}
_reg_lock = threading.Lock()


def load_registry():
    try:
        with open(REGISTRY_PATH) as f:
            reg = json.load(f)
        for k, v in DEFAULT_REGISTRY.items():
            reg.setdefault(k, v)
        reg["settings"].setdefault("tariff", None)
        return reg
    except Exception:
        save_registry(DEFAULT_REGISTRY)
        return json.loads(json.dumps(DEFAULT_REGISTRY))


def save_registry(reg):
    with _reg_lock:
        tmp = REGISTRY_PATH + ".tmp"
        with open(tmp, "w") as f:
            json.dump(reg, f, indent=2)
        os.replace(tmp, REGISTRY_PATH)


def current_tariff():
    t = load_registry()["settings"].get("tariff")
    try:
        v = float(t)
        return v if v > 0 else TARIFF_RS
    except (TypeError, ValueError):
        return TARIFF_RS


def money(kwh):
    return round(kwh * current_tariff(), 2)


def carbon(kwh):
    return round(kwh * EMISSION_FACTOR, 3)


# --------------------------------------------------------------------------- #
# live state
# --------------------------------------------------------------------------- #
_health_cache = {"data": {}, "at": 0.0}
_local_brain = None          # set when brain runs in THIS process (cloud deploy)


def set_local_brain(fn):
    """Read brain's state directly instead of over HTTP.

    When both halves run in one process (a single Render web service) an HTTP
    call to ourselves would tie up the one worker we have, so prefer this.
    """
    global _local_brain
    _local_brain = fn


def brain_health():
    if _local_brain is not None:
        try:
            return _local_brain()
        except Exception:
            return {}
    now = time.time()
    if now - _health_cache["at"] < 2.0:
        return _health_cache["data"]
    data = {}
    try:
        with urllib.request.urlopen(BRAIN_URL + "/health", timeout=1.5) as r:
            data = json.loads(r.read().decode())
    except Exception:
        data = {}
    _health_cache.update({"data": data, "at": now})
    return data


_offset_cache = {"v": None, "at": 0.0}


def live_offset():
    """The sensor's zero point, taken over a LONG trailing window.

    Reading it off the newest 5-minute bucket was the bug behind "shows a
    reading for a while, then 0 W": a load running for most of a bucket became
    that bucket's own baseline and got subtracted away. Over 6 hours, a load has
    to run for hours to move the 1st percentile, while a real downward re-zero
    still lands within minutes.
    """
    now = time.time()
    if _offset_cache["v"] is not None and now - _offset_cache["at"] < 20:
        return _offset_cache["v"]
    since = (datetime.datetime.now() - datetime.timedelta(seconds=analytics.BASELINE_WINDOW_S)
             ).strftime("%Y-%m-%d %H:%M:%S")
    off = 0.0
    try:
        with _db() as c:
            n = c.execute("SELECT COUNT(*) n FROM smart_socket WHERE timestamp >= ?",
                          (since,)).fetchone()["n"]
            if n:
                k = int(n * analytics.BASELINE_PCT)
                r = c.execute("SELECT current FROM smart_socket WHERE timestamp >= ? "
                              "ORDER BY current LIMIT 1 OFFSET ?", (since, k)).fetchone()
                off = _clean(r["current"]) if r else 0.0
    except Exception:
        off = 0.0
    off = round(off, 4)
    _offset_cache.update({"v": off, "at": now})
    return off


def snapshot():
    """What the home is doing right now."""
    r = _q("SELECT * FROM room_sensor ORDER BY id DESC LIMIT 1")
    room = r[0] if r else {}
    s_ = _q("SELECT * FROM smart_socket ORDER BY id DESC LIMIT 1")
    sock = s_[0] if s_ else {}
    h = brain_health()

    relay_on = str(sock.get("relay", "OFF")).upper() == "ON"
    off = live_offset()
    socket_w = 0.0
    if relay_on:
        socket_w = max(0.0, _clean(sock.get("current")) - off) * SUPPLY_VOLTAGE
        if socket_w < NOISE_FLOOR_W:
            socket_w = 0.0

    light_on = str(h.get("smart_switch", "OFF")).upper() == "ON"
    pr = _q("SELECT predicted_kwh, decision FROM predictions ORDER BY id DESC LIMIT 1")

    return {
        "timestamp": (r[0]["timestamp"] if r else
                      datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        "temperature": _clean(room.get("temperature")),
        "humidity": _clean(room.get("humidity")),
        "light": int(_clean(room.get("light"))),
        "motion": int(_clean(room.get("motion"))),
        "relay": "ON" if relay_on else "OFF",
        "raw_current": round(_clean(sock.get("current")), 3),
        "acs_offset_a": off,
        "socket_w": round(socket_w, 1),
        "light_w": SWITCH_LIGHT_WATTS if light_on else 0.0,
        "watts": round(socket_w + (SWITCH_LIGHT_WATTS if light_on else 0.0), 1),
        "light_on": light_on,
        "model_daily_kwh": round(_clean(h.get("prediction") if h.get("prediction") is not None
                                        else (pr[0]["predicted_kwh"] if pr else 0)), 3),
        "decision": (pr[0]["decision"] if pr else ""),
        "brain_online": bool(h),
        "model": h.get("model"),
    }


def eco_breakdown(snap):
    """The score and WHY. A number with no reasons behind it can't be acted on."""
    occupied = snap["motion"] == 1
    peak = datetime.datetime.now().hour in PEAK_HOURS
    checks = [
        {"id": "empty_draw", "label": "Nothing drawing in an empty room",
         "cost": 30, "failed": (not occupied and snap["socket_w"] > NOISE_FLOOR_W),
         "detail": ("about %dW with nobody in" % round(snap["socket_w"]))
                   if (not occupied and snap["socket_w"] > NOISE_FLOOR_W)
                   else ("room is occupied" if occupied else "nothing drawing")},
        {"id": "empty_light", "label": "Light off when the room is empty",
         "cost": 20, "failed": (not occupied and snap["light_on"]),
         "detail": "the light is on with nobody in" if (not occupied and snap["light_on"])
                   else ("room is occupied" if occupied else "light is off")},
        {"id": "peak_heavy", "label": "Light load during peak tariff",
         "cost": 12, "failed": (peak and snap["watts"] > 500),
         "detail": ("%dW during peak hours" % round(snap["watts"])) if (peak and snap["watts"] > 500)
                   else ("off-peak right now" if not peak else "load is light")},
    ]
    score = max(0, min(100, 100 - sum(c["cost"] for c in checks if c["failed"])))
    return score, checks


def eco_score(snap):
    return eco_breakdown(snap)[0]


def status_message(snap):
    occupied = snap["motion"] == 1
    bits = []
    if not occupied and snap["socket_w"] > NOISE_FLOOR_W:
        bits.append("Room looks empty but about %dW is still drawing." % round(snap["socket_w"]))
    if not occupied and snap["light_on"]:
        bits.append("The light is on in an empty room.")
    if occupied and snap["light_on"] and snap["light"] > 2500:
        bits.append("Plenty of daylight — the light may not be needed.")
    if snap["temperature"] and snap["temperature"] < 16:
        bits.append("It's %.1f°C in here — chilly." % snap["temperature"])
    if not bits:
        bits.append("Everything looks fine right now.")
    return " ".join(bits)


# --------------------------------------------------------------------------- #
# background rollup
# --------------------------------------------------------------------------- #
_roll = {"last": 0.0, "running": False, "error": None}


def _rollup_loop():
    analytics.init()
    try:
        analytics.rebuild(full=True)
    except Exception as e:
        _roll["error"] = str(e)
    while True:
        try:
            analytics.rebuild()
            _roll["last"] = time.time()
            _roll["error"] = None
        except Exception as e:
            _roll["error"] = str(e)
        time.sleep(ROLLUP_EVERY_S)


def start_rollup():
    if _roll["running"]:
        return
    _roll["running"] = True
    threading.Thread(target=_rollup_loop, daemon=True, name="rollup").start()


# --------------------------------------------------------------------------- #
# API
# --------------------------------------------------------------------------- #
bp = Blueprint("dashboard", __name__)
PERIODS = ("today", "24h", "week", "month", "all")


def _period():
    p = request.args.get("period", "today")
    return p if p in PERIODS else "today"


@bp.route("/api/overview")
def api_overview():
    """Everything the main screen needs: live state + CUMULATIVE totals."""
    period = _period()
    snap = snapshot()
    t = today_total() if period == "today" else analytics.totals(period)
    hours = (t["seconds"] or 0) / 3600.0

    measured_kwh = t["kwh"]
    # whole-home estimate: the model's daily figure prorated over measured time
    modelled_kwh = round(snap["model_daily_kwh"] * (hours / 24.0), 4) if hours else 0.0

    return jsonify({
        "period": period,
        "live": snap,
        "eco": eco_score(snap),
        "message": status_message(snap),
        "measured": {
            "kwh": measured_kwh, "cost": money(measured_kwh), "co2": carbon(measured_kwh),
            "trees": round(carbon(measured_kwh) / KG_PER_TREE_MONTH, 4),
            "peak_w": t["peak_w"], "hours": round(hours, 2), "buckets": t["buckets"],
        },
        "modelled": {
            "daily_kwh": snap["model_daily_kwh"],
            "kwh": modelled_kwh, "cost": money(modelled_kwh), "co2": carbon(modelled_kwh),
        },
        "tariff": current_tariff(),
        "emission_factor": EMISSION_FACTOR,
        "peak_now": datetime.datetime.now().hour in PEAK_HOURS,
        "peak_lo": min(PEAK_HOURS), "peak_hi": max(PEAK_HOURS) + 1,
        "prediction": prediction_block(),
        "demo": DEMO_MODE,
        "coverage": analytics.coverage(),
        "rollup_error": _roll["error"],
    })


@bp.route("/api/series")
def api_series():
    gran = request.args.get("granularity", "auto")
    rows = analytics.series(_period(), gran)
    tariff = current_tariff()
    for r in rows:
        r["cost"] = round(r["kwh"] * tariff, 4)
        r["co2"] = round(r["kwh"] * EMISSION_FACTOR, 5)
    # running cumulative, so the UI can show "used so far"
    run = 0.0
    for r in rows:
        run += r["kwh"]
        r["cum_kwh"] = round(run, 5)
        r["cum_cost"] = round(run * tariff, 3)
    return jsonify({"period": _period(), "granularity": gran, "points": rows})


@bp.route("/api/hour-profile")
def api_hour_profile():
    return jsonify({"period": _period(), "hours": analytics.hour_profile(_period())})


@bp.route("/api/history")
def api_history():
    """The rollup table itself — the real, auditable history."""
    limit = min(int(request.args.get("limit", 100)), 1000)
    offset = int(request.args.get("offset", 0))
    tariff = current_tariff()
    with analytics._hist() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT * FROM energy_bucket ORDER BY bucket DESC LIMIT ? OFFSET ?",
            (limit, offset))]
        total = c.execute("SELECT COUNT(*) n FROM energy_bucket").fetchone()["n"]
    for r in rows:
        r["cost"] = round((r["kwh"] or 0) * tariff, 4)
        r["co2"] = round((r["kwh"] or 0) * EMISSION_FACTOR, 5)
    return jsonify({"rows": rows, "total": total, "limit": limit, "offset": offset})


@bp.route("/api/events")
def api_events():
    """Occupancy / decision changes, newest first."""
    rows = _q("SELECT timestamp, predicted_kwh, decision FROM predictions ORDER BY id DESC LIMIT 1200")
    out, last = [], None
    for r in rows:
        d = r["decision"] or ""
        if d == last:
            continue
        last = d
        occupied = "No Occupancy" not in d
        out.append({
            "timestamp": r["timestamp"], "room": ROOM_LABEL, "decision": d,
            "occupied": occupied,
            "message": ("Someone's in the room — keeping things on." if occupied
                        else "Room looks empty — trimming what isn't needed."),
            "kwh": r["predicted_kwh"],
        })
        if len(out) >= 40:
            break
    return jsonify(out)


@bp.route("/api/devices-usage")
def api_devices_usage():
    snap = snapshot()
    tariff = current_tariff()
    items = [
        {"id": "dev_socket", "name": "Smart socket", "category": "Appliances",
         "watts": snap["socket_w"], "metered": True,
         "note": ("Nothing drawing through it right now." if snap["socket_w"] <= 0
                  else "Drawing about %dW." % round(snap["socket_w"]))},
        {"id": "dev_light", "name": "Smart light", "category": "Lights",
         "watts": snap["light_w"], "metered": False,
         "note": ("On. No meter on this circuit, so it adds nothing to measured power."
                  if snap["light_on"] else "Off.")},
    ]
    for i in items:
        i["cost_hr"] = round(i["watts"] / 1000.0 * tariff, 3)
        i["co2_hr"] = round(i["watts"] / 1000.0 * EMISSION_FACTOR, 4)
    items.sort(key=lambda d: d["watts"], reverse=True)
    return jsonify(items)


@bp.route("/api/status")
def api_status():
    snap = snapshot()
    return jsonify({**snap, "eco": eco_score(snap), "demo": DEMO_MODE, "brain_url": BRAIN_URL,
                    "rollup_last": _roll["last"], "rollup_error": _roll["error"]})


@bp.route("/api/settings", methods=["GET", "PUT", "PATCH"])
def api_settings():
    reg = load_registry()
    if request.method in ("PUT", "PATCH"):
        patch = request.get_json(silent=True) or {}
        s = reg["settings"]
        if "home_name" in patch:
            s["home_name"] = (str(patch["home_name"])[:40] or "My home")
        if "tariff" in patch:
            raw = patch["tariff"]
            if raw in ("", None):
                s["tariff"] = None                     # fall back to the default
            else:
                try:
                    v = float(raw)
                    s["tariff"] = v if v > 0 else None
                except (TypeError, ValueError):
                    return jsonify({"error": "Price per unit must be a number."}), 400
        if "notify" in patch and isinstance(patch["notify"], dict):
            s["notify"].update(patch["notify"])
        if "room_prefs" in patch and isinstance(patch["room_prefs"], dict):
            if patch.get("replace_prefs"):
                s["room_prefs"] = patch["room_prefs"]
            else:
                for room, prefs in patch["room_prefs"].items():
                    s["room_prefs"].setdefault(room, {}).update(prefs)
        save_registry(reg)
        reg = load_registry()
    s = dict(reg["settings"])
    s["tariff_effective"] = current_tariff()
    s["default_tariff"] = TARIFF_RS
    s["rooms"] = [r["name"] for r in reg["rooms"]]
    return jsonify(s)


@bp.route("/api/home")
def api_home():
    """Rooms with their devices, and what each is drawing right now."""
    snap = snapshot()
    reg = load_registry()
    name_by_room = {r["id"]: r["name"] for r in reg["rooms"]}
    devices = []
    for d in reg["devices"]:
        d = dict(d)
        d["room_name"] = name_by_room.get(d.get("room_id"), "Unassigned")
        # the two real boards report live; anything the user adds is nominal
        if d["id"] == "dev_socket":
            d["live_w"] = snap["socket_w"]; d["metered"] = True
        elif d["id"] == "dev_light":
            d["live_w"] = snap["light_w"]; d["metered"] = False
            d["state"] = "ON" if snap["light_on"] else "OFF"
        else:
            d["live_w"] = None; d["metered"] = False
        devices.append(d)
    rooms = [{
        "id": r["id"], "name": r["name"],
        "devices": [d for d in devices if d.get("room_id") == r["id"]],
    } for r in reg["rooms"]]
    orphans = [d for d in devices if d.get("room_id") not in name_by_room]
    return jsonify({"rooms": rooms, "devices": devices, "unassigned": orphans})


@bp.route("/api/rooms", methods=["GET", "POST"])
def api_rooms():
    reg = load_registry()
    if request.method == "POST":
        name = ((request.get_json(silent=True) or {}).get("name") or "").strip()
        if not name:
            return jsonify({"error": "Give the room a name."}), 400
        if any(r["name"].lower() == name.lower() for r in reg["rooms"]):
            return jsonify({"error": "You already have a room called that."}), 400
        room = {"id": "room_%d" % int(time.time() * 1000), "name": name}
        reg["rooms"].append(room)
        save_registry(reg)
        return jsonify(room), 201
    return jsonify(reg["rooms"])


@bp.route("/api/rooms/<rid>", methods=["PUT", "PATCH", "DELETE"])
def api_room(rid):
    reg = load_registry()
    room = next((r for r in reg["rooms"] if r["id"] == rid), None)
    if not room:
        return jsonify({"error": "No such room."}), 404
    if request.method == "DELETE":
        n = len([d for d in reg["devices"] if d.get("room_id") == rid])
        reg["rooms"] = [r for r in reg["rooms"] if r["id"] != rid]
        reg["devices"] = [d for d in reg["devices"] if d.get("room_id") != rid]
        save_registry(reg)
        return jsonify({"ok": True, "devices_removed": n})
    name = ((request.get_json(silent=True) or {}).get("name") or "").strip()
    if not name:
        return jsonify({"error": "Give the room a name."}), 400
    room["name"] = name
    save_registry(reg)
    return jsonify(room)


@bp.route("/api/catalog")
def api_catalog():
    """Common appliances from the knowledge base, to prefill the add form."""
    try:
        with open(os.path.join(BASE_DIR, "knowledge_base.json")) as f:
            apps = json.load(f).get("appliances", {})
    except Exception:
        apps = {}
    cat = [{"name": n, "label": n.replace("_", " ").title(),
            "category": i.get("category", "neutral"), "watts": i.get("watts", 0),
            "essential": bool(i.get("essential", False))} for n, i in apps.items()]
    cat.sort(key=lambda a: a["label"])
    return jsonify(cat)


@bp.route("/api/devices", methods=["GET", "POST"])
def api_devices():
    reg = load_registry()
    if request.method == "POST":
        d = request.get_json(silent=True) or {}
        name = (d.get("name") or "").strip()
        if not name:
            return jsonify({"error": "Please give your device a name."}), 400
        rooms = {r["id"] for r in reg["rooms"]}
        room_id = d.get("room_id") or (reg["rooms"][0]["id"] if reg["rooms"] else ROOM_ID)
        if room_id not in rooms:
            return jsonify({"error": "Pick a room that exists."}), 400
        try:
            w = max(0.0, float(d.get("watts") or 0))
            q = max(1, int(d.get("quantity") or 1))
        except (TypeError, ValueError):
            return jsonify({"error": "Watts and quantity must be numbers."}), 400
        dev = {"id": "dev_%d" % int(time.time() * 1000), "name": name,
               "room_id": room_id, "category": d.get("category", "neutral"),
               "watts": w, "quantity": q, "essential": bool(d.get("essential"))}
        reg["devices"].append(dev)
        save_registry(reg)
        return jsonify(dev), 201
    return jsonify(reg["devices"])


@bp.route("/api/devices/<did>", methods=["PUT", "PATCH", "DELETE"])
def api_device(did):
    reg = load_registry()
    dev = next((d for d in reg["devices"] if d["id"] == did), None)
    if not dev:
        return jsonify({"error": "Couldn't find that device."}), 404
    if request.method == "DELETE":
        reg["devices"] = [d for d in reg["devices"] if d["id"] != did]
        save_registry(reg)
        return jsonify({"ok": True})
    dev.update({k: v for k, v in (request.get_json(silent=True) or {}).items()
                if k in ("name", "room_id", "category", "watts", "quantity", "essential")})
    save_registry(reg)
    return jsonify(dev)


@bp.route("/api/rebuild", methods=["POST"])
def api_rebuild():
    """Force a full re-integration of history (after changing calibration)."""
    n = analytics.rebuild(full=True)
    return jsonify({"ok": True, "buckets": n, "coverage": analytics.coverage()})


@bp.route("/api/recent")
def api_recent():
    """Raw 1 Hz samples for the live view.

    The 5-minute rollups are far too coarse to look alive, so this returns the
    individual sensor samples (offset-corrected) for the last few minutes.
    """
    secs = max(30, min(int(request.args.get("seconds", 300)), 3600))
    since = (datetime.datetime.now() - datetime.timedelta(seconds=secs)
             ).strftime("%Y-%m-%d %H:%M:%S")
    off = live_offset()

    sock = _q("SELECT timestamp, current, relay FROM smart_socket "
              "WHERE timestamp >= ? ORDER BY timestamp", (since,))
    room = _q("SELECT timestamp, temperature, humidity, light, motion FROM room_sensor "
              "WHERE timestamp >= ? ORDER BY timestamp", (since,))

    # room sensor reports ~every 5 s, the socket every 1 s: carry the room
    # reading forward so each point has a full set of values
    r_i, cur_room = 0, {}
    points = []
    for s_ in sock:
        ts = s_["timestamp"]
        while r_i < len(room) and room[r_i]["timestamp"] <= ts:
            cur_room = room[r_i]; r_i += 1
        on = str(s_["relay"] or "").upper() == "ON"
        w = 0.0
        if on:
            w = max(0.0, _clean(s_["current"]) - off) * SUPPLY_VOLTAGE
            if w < NOISE_FLOOR_W:
                w = 0.0
        points.append({
            "t": ts, "clock": ts[11:19],
            "watts": round(w, 1),
            "raw_a": round(_clean(s_["current"]), 3),
            "relay": "ON" if on else "OFF",
            "temp": _clean(cur_room.get("temperature")) or None,
            "humidity": _clean(cur_room.get("humidity")) or None,
            "light": int(_clean(cur_room.get("light"))) if cur_room else None,
            "motion": int(_clean(cur_room.get("motion"))) if cur_room else None,
        })

    return jsonify({
        "seconds": secs, "points": points, "offset_a": off,
        "sample_rate_hz": round(len(points) / secs, 2) if secs else 0,
    })


@bp.route("/api/eco")
def api_eco():
    """Eco score with its reasons, how it has trended, and real milestones."""
    snap = snapshot()
    score, checks = eco_breakdown(snap)
    cfg_peak = list(PEAK_HOURS)

    # score each past bucket with the rules we can actually evaluate from what
    # was stored. The light's state isn't logged historically, so that check is
    # simply absent from the history rather than guessed at.
    with analytics._hist() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT bucket, avg_w, max_w, occupied_frac FROM energy_bucket ORDER BY bucket")]
        agg = c.execute("SELECT COUNT(*) n, COALESCE(SUM(kwh),0) kwh, COALESCE(SUM(seconds),0) s, "
                        "MIN(bucket) first FROM energy_bucket").fetchone()

    by_day = {}
    waste = 0
    for r in rows:
        hour = int(r["bucket"][11:13])
        sc = 100
        empty = (r["occupied_frac"] or 0) < 0.3
        if empty and (r["avg_w"] or 0) > NOISE_FLOOR_W:
            sc -= 30; waste += 1
        if hour in cfg_peak and (r["max_w"] or 0) > 500:
            sc -= 12
        d = r["bucket"][:10]
        by_day.setdefault(d, []).append(max(0, sc))

    history = [{"day": d, "label": d[5:], "score": round(sum(v) / len(v)), "intervals": len(v)}
               for d, v in sorted(by_day.items())]

    total_kwh = round(agg["kwh"], 5)
    hours = round((agg["s"] or 0) / 3600.0, 2)
    intervals = agg["n"]
    days = len(by_day)
    clean = intervals - waste

    def ms(mid, label, note, value, target):
        return {"id": mid, "label": label, "note": note,
                "value": round(value, 3), "target": target,
                "progress": min(100, round(value / target * 100)) if target else 0,
                "earned": value >= target}

    milestones = [
        ms("first", "First reading", "Your boards reported in", min(intervals, 1), 1),
        ms("hour", "An hour watched", "60 minutes of measured power", hours, 1),
        ms("day", "A full day", "24 hours of measured power", hours, 24),
        ms("intervals", "A hundred intervals", "100 five-minute windows recorded", intervals, 100),
        ms("tidy", "Fifty tidy intervals", "Intervals with nothing wasted", clean, 50),
        ms("week", "A week of history", "7 days with data", days, 7),
    ]

    return jsonify({
        "score": score,
        "checks": checks,
        "band": ("Excellent" if score >= 90 else "Good" if score >= 75
                 else "Fair" if score >= 50 else "Needs attention"),
        "history": history,
        "stats": {"total_kwh": total_kwh, "hours": hours, "intervals": intervals,
                  "days": days, "clean_intervals": clean, "waste_intervals": waste,
                  "clean_pct": round(clean / intervals * 100) if intervals else 0,
                  "first_seen": agg["first"]},
        "milestones": milestones,
        "earned": sum(1 for m in milestones if m["earned"]),
        "peak_hours": [min(cfg_peak), max(cfg_peak) + 1],
        "history_note": "Past scores use the checks we can evaluate from stored data; "
                        "the light's state isn't logged historically.",
    })


ASSISTANT_PROMPTS = [
    {"id": "summary", "q": "How am I doing?"},
    {"id": "cost", "q": "What's this costing me?"},
    {"id": "room", "q": "What's the room like?"},
    {"id": "save", "q": "How can I save?"},
    {"id": "forecast", "q": "What will today use?"},
    {"id": "devices", "q": "What's switched on?"},
    {"id": "comfort", "q": "Is it comfortable?"},
    {"id": "history", "q": "How much have I used in total?"},
]

# keyword -> intent, checked in order, so the most specific intents come first.
# "save money" must reach `save` before `cost` sees "money", and "what will
# today use" must reach `forecast` before `history` sees "today".
_ROUTES = [
    (("save", "saving", "reduce", "lower", "cut down", "waste", "wasting",
      "tip", "advice", "improve", "better"), "save"),
    (("forecast", "predict", "expect", "will use", "will today", "will it use",
      "going to use", "estimate", "rest of the day"), "forecast"),
    (("cost", "cheap", "expensive", "money", "rupee", "bill", "price",
      "tariff", "spend", "spent"), "cost"),
    (("comfort", "comfortable", "cold", "hot", "warm", "chilly", "humid", "stuffy"), "comfort"),
    (("device", "socket", "plug", "switch", "lamp", "appliance",
      "switched on", "turned on", "what's on", "whats on"), "devices"),
    (("temperature", "humidity", "light", "room", "sensor", "dark", "bright"), "room"),
    (("total", "so far", "history", "all time", "altogether", "today",
      "week", "yesterday"), "history"),
    (("eco", "score", "doing", "how am i", "rating", "grade"), "summary"),
]


def _assistant_reply(intent, snap):
    tariff = current_tariff()
    t = today_total()
    score, checks = eco_breakdown(snap)
    cfg = load_comfort()
    failed = [c for c in checks if c["failed"]]

    if intent == "cost":
        return ("You've spent about ₹%.2f today on %.4f kWh, priced at ₹%.2f a unit. "
                "Right now you're drawing %dW, which is roughly ₹%.2f an hour if it stays there."
                % (t["kwh"] * tariff, t["kwh"], tariff, round(snap["socket_w"]),
                   snap["socket_w"] / 1000 * tariff))
    if intent == "forecast":
        d = snap["model_daily_kwh"]
        return ("The %s model expects about %.2f kWh for the whole home today — roughly ₹%.2f "
                "and %.2f kg of CO₂. That covers the un-metered rest of the house, not just the socket."
                % (snap["model"] or "RandomForest", d, d * tariff, d * EMISSION_FACTOR))
    if intent == "room":
        return ("It's %.1f°C with %.0f%% humidity. The light sensor reads %d, which is %s, and %s."
                % (snap["temperature"], snap["humidity"], snap["light"],
                   "dark" if snap["light"] < cfg["light_on_threshold"] else "bright",
                   "someone's in the room" if snap["motion"] else "the room looks empty"))
    if intent == "comfort":
        state, note = comfort_state(snap, cfg)
        extra = (" Humidity is above your %d%% limit." % cfg["humidity_max"]
                 if snap["humidity"] > cfg["humidity_max"] else "")
        return ("%s — it's %.1f°C and your comfort band is %.1f to %.1f°C.%s"
                % (note, snap["temperature"], cfg["temp_min_c"], cfg["temp_max_c"], extra))
    if intent == "devices":
        return ("The socket is drawing %dW and its relay is %s. The smart light is %s — it has no "
                "meter, so it adds nothing to measured power."
                % (round(snap["socket_w"]), snap["relay"],
                   "on" if snap["light_on"] else "off"))
    if intent == "history":
        cov = analytics.coverage()
        return ("Since %s I've measured %.4f kWh across %d five-minute intervals — about ₹%.2f in total. "
                "Today alone is %.4f kWh."
                % ((cov["first"] or "the boards started")[:16], cov["kwh_all_time"],
                   cov["buckets"], cov["kwh_all_time"] * tariff, t["kwh"]))
    if intent == "save":
        if failed:
            return ("Two things stand out: " if len(failed) > 1 else "One thing stands out: ") + \
                   "; ".join("%s (%s)" % (c["label"].lower(), c["detail"]) for c in failed) + \
                   ". Fixing that would take your eco score back to 100."
        return ("Nothing is being wasted right now — your eco score is %d out of 100. The biggest "
                "lever left is avoiding heavy use between %d:00 and %d:00, when the tariff peaks."
                % (score, min(PEAK_HOURS), max(PEAK_HOURS) + 1))
    # summary
    return ("Your eco score is %d out of 100. Today you've used %.4f kWh, about ₹%.2f and %.3f kg of CO₂, "
            "measured over %.1f hours. %s"
            % (score, t["kwh"], t["kwh"] * tariff, t["kwh"] * EMISSION_FACTOR,
               (t["seconds"] or 0) / 3600.0,
               "Nothing looks wasteful." if not failed
               else "Worth a look: " + failed[0]["label"].lower() + "."))


@bp.route("/api/assistant")
def api_assistant():
    q = (request.args.get("q") or "").strip()
    intent = request.args.get("intent", "")
    matched = None
    if q and not intent:
        low = q.lower()
        for words, name in _ROUTES:
            if any(w in low for w in words):
                intent = name
                matched = name
                break
        if not intent:
            intent = "summary"
    if intent not in {p["id"] for p in ASSISTANT_PROMPTS}:
        intent = "summary"
    snap = snapshot()
    return jsonify({
        "intent": intent, "matched": matched, "question": q,
        "reply": _assistant_reply(intent, snap),
        "prompts": ASSISTANT_PROMPTS,
        "understood": bool(matched) or not q,
    })


# --------------------------------------------------------------------------- #
# Comfort
# --------------------------------------------------------------------------- #
# Two kinds of setting live here, and the UI must not blur them:
#   * light_on_threshold ACTS. brain.py reads comfort_config.json live, so
#     changing it here changes what the smart switch does.
#   * the temperature band is a COMFORT TARGET only. Nothing in the current
#     firmware heats or cools, so it tells you whether the room is comfortable
#     and feeds the readout — it does not drive a relay.
COMFORT_FILE = os.path.join(BASE_DIR, "comfort_config.json")
COMFORT_DEFAULTS = {
    "light_on_threshold": 1500,
    "temp_min_c": 20.0,
    "temp_max_c": 26.0,
    "humidity_max": 70,
}
LIGHT_BIN = 500          # brain.py buckets the LDR into bins of 500, capped at 8
LIGHT_BINS = 9


def load_comfort():
    cfg = dict(COMFORT_DEFAULTS)
    try:
        with open(COMFORT_FILE) as f:
            cfg.update({k: v for k, v in json.load(f).items() if k in COMFORT_DEFAULTS})
    except Exception:
        pass
    return cfg


def save_comfort(cfg):
    tmp = COMFORT_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, COMFORT_FILE)


def _qtable():
    """brain.py's learned Q-tables, keyed by (motion, light_bin)."""
    try:
        import pickle
        with open(os.path.join(BASE_DIR, "rl_q_table.pkl"), "rb") as f:
            return pickle.load(f)
    except Exception:
        return {}


def comfort_state(snap, cfg):
    t = snap["temperature"]
    if t < cfg["temp_min_c"]:
        return "cold", "Below your comfort band"
    if t > cfg["temp_max_c"]:
        return "warm", "Above your comfort band"
    return "comfortable", "Inside your comfort band"


@bp.route("/api/comfort", methods=["GET", "PUT", "PATCH"])
def api_comfort():
    cfg = load_comfort()
    if request.method in ("PUT", "PATCH"):
        patch = request.get_json(silent=True) or {}
        try:
            if "light_on_threshold" in patch:
                cfg["light_on_threshold"] = max(0, min(int(patch["light_on_threshold"]), 4095))
            if "temp_min_c" in patch:
                cfg["temp_min_c"] = float(patch["temp_min_c"])
            if "temp_max_c" in patch:
                cfg["temp_max_c"] = float(patch["temp_max_c"])
            if "humidity_max" in patch:
                cfg["humidity_max"] = max(0, min(int(patch["humidity_max"]), 100))
        except (TypeError, ValueError):
            return jsonify({"error": "Those values need to be numbers."}), 400
        if cfg["temp_max_c"] <= cfg["temp_min_c"]:
            return jsonify({"error": "The upper comfort temperature must be above the lower one."}), 400
        save_comfort(cfg)

    snap = snapshot()
    state, note = comfort_state(snap, cfg)
    q = _qtable()
    qs = q.get("q_switch", {}) or {}
    bin_now = min(int(snap["light"]) // LIGHT_BIN, LIGHT_BINS - 1)

    # what the rule WOULD do right now, and what the agent has learned to do
    occupied = snap["motion"] == 1
    if not occupied:
        rule, why = "OFF", "Nobody in the room"
    elif snap["light"] >= cfg["light_on_threshold"]:
        rule, why = "OFF", "Enough light already"
    else:
        rule, why = "ON", "Occupied and dark"

    def row(motion, b):
        v = qs.get((motion, b))
        if not v:
            return {"motion": motion, "bin": b, "known": False,
                    "prefers": None, "q_off": None, "q_on": None, "confidence": "new"}
        q_off, q_on = float(v[0]), float(v[1])
        gap = abs(q_on - q_off)
        return {"motion": motion, "bin": b, "known": True,
                "prefers": "ON" if q_on > q_off else "OFF",
                "q_off": round(q_off, 2), "q_on": round(q_on, 2),
                "confidence": "high" if gap > 20 else "medium" if gap > 5 else "low"}

    learned = [row(m, b) for m in (0, 1) for b in range(LIGHT_BINS)]
    known = [r for r in learned if r["known"]]

    return jsonify({
        "config": cfg,
        "acts": {"light_on_threshold": True, "temp_min_c": False,
                 "temp_max_c": False, "humidity_max": False},
        "now": {
            "temperature": snap["temperature"], "humidity": snap["humidity"],
            "light": snap["light"], "light_bin": bin_now, "occupied": occupied,
            "light_is_on": snap["light_on"], "updated": snap["timestamp"],
        },
        "state": state, "note": note,
        "humid": snap["humidity"] > cfg["humidity_max"],
        "rule": {"action": rule, "why": why},
        "agent": {
            "current": row(1 if occupied else 0, bin_now),
            "learned": learned,
            "states_seen": len(known),
            "states_total": LIGHT_BINS * 2,
        },
        "light_bin_size": LIGHT_BIN,
    })


# --------------------------------------------------------------------------- #
# Prediction (the ML model brain.py runs)
# --------------------------------------------------------------------------- #
# These mirror brain.py's own feature engineering so the UI can show WHAT the
# model is being fed, not just what it output. If you change the formulas in
# brain.py, change them here too.
HOME_BASE_KWH_DAY = 8.0
HDD_BASE_C = 18.0
CDD_BASE_C = 24.0
LDR_MAX = 4095
DAYLIGHT_SCALE = 2.27          # trained range of daylight_loss
FEATURE_WINDOW_S = 30 * 60


def model_inputs():
    """Reconstruct the 6-feature vector brain.py feeds the RandomForest."""
    since = (datetime.datetime.now() - datetime.timedelta(seconds=FEATURE_WINDOW_S)
             ).strftime("%Y-%m-%d %H:%M:%S")
    room = _q("SELECT temperature, light, motion FROM room_sensor WHERE timestamp >= ?", (since,))
    sock = _q("SELECT current, relay FROM smart_socket WHERE timestamp >= ?", (since,))
    snap = snapshot()

    occupancy = (sum(1 for r in room if r["motion"]) / len(room)) if room else float(snap["motion"])
    off = live_offset()
    ws = []
    for r in sock:
        if str(r["relay"] or "").upper() != "ON":
            ws.append(0.0); continue
        w = max(0.0, _clean(r["current"]) - off) * SUPPLY_VOLTAGE
        ws.append(0.0 if w < NOISE_FLOOR_W else w)
    socket_kwh_day = (sum(ws) / len(ws) / 1000.0 * 24) if ws else 0.0

    temp = snap["temperature"]
    light = max(0, min(snap["light"], LDR_MAX))
    return [
        {"key": "base_load_kwh", "label": "Base load", "value": round(HOME_BASE_KWH_DAY + socket_kwh_day, 3),
         "unit": "kWh/day", "note": "assumed %.0f for the un-metered home + %.3f measured at the socket"
                                    % (HOME_BASE_KWH_DAY, socket_kwh_day)},
        {"key": "hdd", "label": "Heating need", "value": round(max(0.0, HDD_BASE_C - temp), 2),
         "unit": "°C below %.0f" % HDD_BASE_C, "note": "room is %.1f°C" % temp},
        {"key": "cdd", "label": "Cooling need", "value": round(max(0.0, temp - CDD_BASE_C), 2),
         "unit": "°C above %.0f" % CDD_BASE_C, "note": "room is %.1f°C" % temp},
        {"key": "daylight_loss", "label": "Daylight lost", "value": round((LDR_MAX - light) / LDR_MAX * DAYLIGHT_SCALE, 3),
         "unit": "scaled 0-%.2f" % DAYLIGHT_SCALE, "note": "light sensor reads %d" % light},
        {"key": "supply_factor", "label": "Supply factor", "value": 1.0,
         "unit": "", "note": "assumed stable mains"},
        {"key": "occupancy", "label": "Occupancy", "value": round(occupancy, 3),
         "unit": "share of 30 min", "note": "%d%% of recent readings saw motion" % round(occupancy * 100)},
    ]


def prediction_block():
    snap = snapshot()
    daily = snap["model_daily_kwh"]
    occupied = "No Occupancy" not in (snap["decision"] or "")
    return {
        "model": snap["model"] or "RandomForest",
        "daily_kwh": daily,
        "daily_cost": money(daily),
        "daily_co2": carbon(daily),
        "per_hour_kwh": round(daily / 24.0, 4),
        "per_hour_cost": money(daily / 24.0),
        "monthly_kwh": round(daily * 30, 2),
        "monthly_cost": money(daily * 30),
        "decision": snap["decision"],
        "occupied": occupied,
        "relay": snap["relay"],
        "light_on": snap["light_on"],
        "brain_online": snap["brain_online"],
        "updated": snap["timestamp"],
    }


@bp.route("/api/prediction")
def api_prediction():
    return jsonify({**prediction_block(), "inputs": model_inputs(), "tariff": current_tariff()})


@bp.route("/api/predictions")
def api_predictions():
    """Prediction history, bucketed, so the model's output can be charted."""
    period = _period()
    start = analytics._range_start(period)
    gran = {"today": 15, "24h": 60, "week": 60, "month": 1440}.get(period, 1440)
    if gran >= 1440:
        key = "substr(timestamp,1,10)"
    elif gran >= 60:
        key = "substr(timestamp,1,13)||':00:00'"
    else:
        key = "substr(timestamp,1,15)||'0:00'"

    q = ("SELECT %s AS t, AVG(predicted_kwh) kwh, MIN(predicted_kwh) lo, MAX(predicted_kwh) hi, "
         "COUNT(*) n, SUM(CASE WHEN decision LIKE '%%No Occupancy%%' THEN 0 ELSE 1 END)*1.0/COUNT(*) occ "
         "FROM predictions" % key)
    args = ()
    if start:
        q += " WHERE timestamp >= ?"
        args = (start.strftime("%Y-%m-%d %H:%M:%S"),)
    q += " GROUP BY t ORDER BY t"
    rows = _q(q, args)
    tariff = current_tariff()
    return jsonify({"period": period, "points": [{
        "t": r["t"], "kwh": round(r["kwh"], 3), "lo": round(r["lo"], 3), "hi": round(r["hi"], 3),
        "cost": round(r["kwh"] * tariff, 2), "occupied": round(r["occ"], 3), "n": r["n"],
    } for r in rows]})


def today_total():
    """Today's energy, continuous to the second.

    Completed rollup buckets + the in-flight tail integrated straight from raw
    samples, so the number climbs smoothly instead of stepping every rollup.
    """
    now = datetime.datetime.now()
    day0 = now.replace(hour=0, minute=0, second=0, microsecond=0)
    cur_bucket = now.replace(minute=(now.minute // 5) * 5, second=0, microsecond=0)

    kwh = 0.0
    peak = 0.0
    secs = 0.0
    nb = 0
    try:
        with analytics._hist() as c:
            r = c.execute("SELECT COALESCE(SUM(kwh),0) k, COALESCE(MAX(max_w),0) p, "
                          "COALESCE(SUM(seconds),0) s FROM energy_bucket "
                          "WHERE bucket >= ? AND bucket < ?",
                          (day0.strftime("%Y-%m-%d %H:%M:%S"),
                           cur_bucket.strftime("%Y-%m-%d %H:%M:%S"))).fetchone()
            kwh, peak, secs = r["k"], r["p"], r["s"]
            nb = c.execute("SELECT COUNT(*) n FROM energy_bucket WHERE bucket >= ? AND bucket < ?",
                           (day0.strftime("%Y-%m-%d %H:%M:%S"),
                            cur_bucket.strftime("%Y-%m-%d %H:%M:%S"))).fetchone()["n"]
    except Exception:
        pass

    # in-flight tail
    off = live_offset()
    tail = _q("SELECT timestamp, current, relay FROM smart_socket WHERE timestamp >= ? "
              "ORDER BY timestamp", (cur_bucket.strftime("%Y-%m-%d %H:%M:%S"),))
    prev_t = prev_w = None
    for row in tail:
        on = str(row["relay"] or "").upper() == "ON"
        w = 0.0
        if on:
            w = max(0.0, _clean(row["current"]) - off) * SUPPLY_VOLTAGE
            if w < NOISE_FLOOR_W:
                w = 0.0
        t = datetime.datetime.strptime(row["timestamp"], "%Y-%m-%d %H:%M:%S")
        if prev_t is not None:
            d = (t - prev_t).total_seconds()
            if 0 < d <= analytics.MAX_GAP_S:
                kwh += (prev_w + w) / 2.0 * d / 3600.0 / 1000.0
                secs += d
        prev_t, prev_w = t, w
        peak = max(peak, w)

    return {"kwh": round(kwh, 6), "peak_w": round(peak, 1), "seconds": round(secs, 1),
            "buckets": nb + (1 if tail else 0)}


@bp.route("/api/stats")
def api_stats():
    """Several derived datasets at once, for the analysis charts."""
    period = _period()
    start = analytics._range_start(period)
    where, args = "", ()
    if start:
        where = " WHERE bucket >= ?"
        args = (start.strftime("%Y-%m-%d %H:%M:%S"),)
    tariff = current_tariff()

    with analytics._hist() as c:
        by_hour = [dict(r) for r in c.execute(
            "SELECT CAST(substr(bucket,12,2) AS INTEGER) h, SUM(kwh) kwh, AVG(avg_w) avg_w, "
            "MAX(max_w) max_w, AVG(occupied_frac) occ, AVG(relay_on_frac) relay "
            "FROM energy_bucket" + where + " GROUP BY h ORDER BY h", args)]
        by_day = [dict(r) for r in c.execute(
            "SELECT substr(bucket,1,10) d, SUM(kwh) kwh, AVG(avg_w) avg_w, MAX(max_w) max_w, "
            "SUM(seconds) secs, AVG(avg_temp) temp FROM energy_bucket" + where +
            " GROUP BY d ORDER BY d", args)]
        buckets = [dict(r) for r in c.execute(
            "SELECT avg_w, max_w, kwh, avg_temp, occupied_frac FROM energy_bucket" + where, args)]

    # histogram of average draw
    edges = [0, 10, 25, 50, 100, 200, 400, 800, 10 ** 9]
    labels = ["0-10", "10-25", "25-50", "50-100", "100-200", "200-400", "400-800", "800+"]
    hist = [0] * (len(edges) - 1)
    for b in buckets:
        w = b["avg_w"] or 0
        for i in range(len(edges) - 1):
            if edges[i] <= w < edges[i + 1]:
                hist[i] += 1
                break

    hours = {r["h"]: r for r in by_hour}
    return jsonify({
        "period": period,
        "by_hour": [{
            "hour": h, "label": "%02d" % h,
            "kwh": round(hours[h]["kwh"] or 0, 5) if h in hours else 0,
            "cost": round((hours[h]["kwh"] or 0) * tariff, 3) if h in hours else 0,
            "avg_w": round(hours[h]["avg_w"] or 0, 1) if h in hours else 0,
            "max_w": round(hours[h]["max_w"] or 0, 1) if h in hours else 0,
            "occupied": round((hours[h]["occ"] or 0) * 100, 1) if h in hours else 0,
            "relay_on": round((hours[h]["relay"] or 0) * 100, 1) if h in hours else 0,
        } for h in range(24)],
        "by_day": [{
            "day": r["d"], "label": r["d"][5:], "kwh": round(r["kwh"] or 0, 5),
            "cost": round((r["kwh"] or 0) * tariff, 3),
            "avg_w": round(r["avg_w"] or 0, 1), "max_w": round(r["max_w"] or 0, 1),
            "hours": round((r["secs"] or 0) / 3600.0, 2),
            "temp": round(r["temp"], 1) if r["temp"] is not None else None,
        } for r in by_day],
        "histogram": [{"range": labels[i], "intervals": hist[i]} for i in range(len(hist))],
        "tariff": tariff,
    })


# --------------------------------------------------------------------------- #
# Realtime (Server-Sent Events)
# --------------------------------------------------------------------------- #
def _live_payload():
    snap = snapshot()
    t = today_total()
    tariff = current_tariff()
    return {
        "live": snap,
        "eco": eco_score(snap),
        "message": status_message(snap),
        "prediction": prediction_block(),
        "today": {"kwh": t["kwh"], "cost": round(t["kwh"] * tariff, 4),
                  "co2": carbon(t["kwh"]), "peak_w": t["peak_w"],
                  "hours": round((t["seconds"] or 0) / 3600.0, 2)},
        "tariff": tariff,
        "demo": DEMO_MODE,
        "ts": time.time(),
    }


@bp.route("/api/stream")
def api_stream():
    """Push live state to the browser ~1/s instead of it polling."""
    # Cap each stream's life. A disconnected browser isn't always noticed
    # immediately by the WSGI server, so without this, abandoned generator
    # threads pile up as the user navigates. EventSource reconnects on its
    # own (see the retry hint below), so recycling is invisible to the UI.
    MAX_STREAM_S = 120

    def gen():
        yield "retry: 2000\n\n"
        started = time.time()
        last = None
        while time.time() - started < MAX_STREAM_S:
            try:
                p = _live_payload()
                body = json.dumps(p, default=str)
                if body != last:          # only send when something actually changed
                    last = body
                    yield "event: tick\ndata: %s\n\n" % body
                else:
                    yield ": keepalive\n\n"
            except GeneratorExit:
                return
            except Exception as e:
                yield "event: error\ndata: %s\n\n" % json.dumps({"error": str(e)})
            time.sleep(1.0)

    return app_response(gen())


def app_response(stream):
    from flask import Response
    r = Response(stream, mimetype="text/event-stream")
    r.headers["Cache-Control"] = "no-cache, no-transform"
    r.headers["X-Accel-Buffering"] = "no"
    r.headers["Connection"] = "keep-alive"
    return r


# --------------------------------------------------------------------------- #
# SPA
# --------------------------------------------------------------------------- #
@bp.route("/", defaults={"path": ""})
@bp.route("/<path:path>")
def spa(path):
    if path.startswith("api/"):
        return jsonify({"error": "not found"}), 404
    full = os.path.join(DIST_DIR, path)
    if path and os.path.isfile(full):
        return send_from_directory(DIST_DIR, path)
    index = os.path.join(DIST_DIR, "index.html")
    if not os.path.isfile(index):
        return ("<h2>Dashboard not built</h2>"
                "<p>Run <code>cd web &amp;&amp; npm run build</code>.</p>"), 503
    return send_from_directory(DIST_DIR, "index.html")


def register_dashboard(app, state=None):
    app.register_blueprint(bp)
    start_rollup()
    return app
