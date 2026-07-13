import json
import os
import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PATTERNS_FILE = os.path.join(BASE_DIR, "room_patterns.json")
OVERRIDES_FILE = os.path.join(BASE_DIR, "override_counts.json")


def _load(path, default):
    if os.path.isfile(path):
        with open(path) as f:
            return json.load(f)
    return default


def _save(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def update_room_pattern(room, hour, occupied):
    patterns = _load(PATTERNS_FILE, {})
    hour_data = patterns.setdefault(room, {}).setdefault(str(hour), {"occupied": 0, "total": 0})
    hour_data["total"] += 1
    if occupied:
        hour_data["occupied"] += 1
    _save(PATTERNS_FILE, patterns)


def typical_occupancy(room, hour, min_samples=5):
    patterns = _load(PATTERNS_FILE, {})
    hour_data = patterns.get(room, {}).get(str(hour))
    if not hour_data or hour_data["total"] < min_samples:
        return None
    return round(hour_data["occupied"] / hour_data["total"], 2)


_last_actions = {}


def record_actions(device_id, actions):
    now = datetime.datetime.now()
    for a in actions:
        _last_actions[(device_id, a["switch"])] = {
            "command": a["command"],
            "reason": a["reason"],
            "time": now,
        }


def check_and_record_override(device_id, switches, window_minutes=30):
    now = datetime.datetime.now()
    overrides = _load(OVERRIDES_FILE, {})
    changed = False

    for sw in switches:
        key = (device_id, sw["name"])
        last = _last_actions.get(key)
        if not last:
            continue
        elapsed_minutes = (now - last["time"]).total_seconds() / 60
        if elapsed_minutes > window_minutes:
            continue

        state = sw.get("state", "off")
        was_reversed = last["command"] in ("off", "reduce") and state == "on"
        if was_reversed:
            okey = f"{device_id}:{sw['name']}:{last['reason']}"
            overrides[okey] = overrides.get(okey, 0) + 1
            changed = True

    if changed:
        _save(OVERRIDES_FILE, overrides)


def is_suppressed(device_id, switch_name, reason, threshold=3):
    overrides = _load(OVERRIDES_FILE, {})
    okey = f"{device_id}:{switch_name}:{reason}"
    return overrides.get(okey, 0) >= threshold


def override_count(device_id, switch_name, reason):
    overrides = _load(OVERRIDES_FILE, {})
    return overrides.get(f"{device_id}:{switch_name}:{reason}", 0)
