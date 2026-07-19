"""
comfort.py - continuous comfort-preference learning for Effigence.

WHAT THIS ADDS
--------------
The existing learning.py learns two things: when a room is usually occupied,
and which commands the user keeps undoing (so the brain backs off). What it did
NOT do was learn *what the user is actually comfortable with*. If the brain kept
turning the heater off at 20 C and you kept turning it back on, the old system
just stopped touching the heater. It never realised the real lesson: "this user
wants heat at 20 C - so 20 C is not 'warm enough' for them."

This module closes that loop. Every override is treated as a labelled data point
about where the user's comfort boundary really sits, and the per-room thresholds
(heat-below, cool-above, light-below) drift continuously toward what the user
keeps demonstrating.

THE ONE RULE (same for every category)
--------------------------------------
When the user reverses a command, look at the sensor value at that moment and
nudge the relevant threshold toward it:

    threshold  <-  threshold + rate * (observed_value - threshold)

Why this works, worked out per case:

  HEATING (threshold = heat_below_c: heat when temp is BELOW this)
    * brain said "warm enough" (heater off) at temp T, user forces heater ON
        -> user wants heat at T, so their boundary is >= T -> nudge UP toward T
    * brain said "room cold" (heater on) at temp T, user forces heater OFF
        -> user is fine without heat at T, boundary is <= T -> nudge DOWN toward T

  COOLING (threshold = cool_above_c: cool when temp is ABOVE this)
    * brain said "cool enough" (fan off) at T, user forces fan ON
        -> user wants cooling at T, boundary is <= T -> nudge DOWN toward T
    * brain said "room warm" (fan on) at T, user forces fan OFF
        -> user is fine at T, boundary is >= T -> nudge UP toward T

  LIGHTING (threshold = light_below: light when ambient is BELOW this)
    * brain said "enough daylight" (lights off) at ambient A, user forces ON
        -> user wants light at A, boundary is >= A -> nudge UP toward A
    * brain said "room dark" (lights on) at A, user forces OFF
        -> user fine at A, boundary is <= A -> nudge DOWN toward A

In every single case the correct move is "pull the threshold toward the value we
just observed." The threshold settles exactly at the point where the user stops
overriding - i.e. their true comfort boundary - with no per-case branching.

CONFIDENCE
----------
The learning rate decays as evidence accumulates, so early overrides move the
threshold quickly and later ones fine-tune:

    rate = max(MIN_RATE, BASE_RATE / (1 + samples * DECAY))

GUARD RAILS
-----------
Learned thresholds are clamped to a sane band per category so a handful of odd
overrides (a party, a heatwave, someone leaning on a switch) can never push the
comfort target somewhere absurd or unsafe.

HUMIDITY
--------
The DHT22 already measures humidity; the firmware just needs to send it (one
line - see note at the bottom of this file). There is no humidifier/dehumidifier
relay, so humidity is not directly actuated. But it is recorded with every
observation, a preferred-humidity band is tracked, and - because muggy air feels
warmer - a small, clearly-separated humidity correction can lower the effective
cooling threshold when the air is humid. That keeps the data honest: we learn and
expose humidity comfort now, and it is ready the day a humidity actuator exists.
"""

import json
import os
import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROFILE_FILE = os.path.join(BASE_DIR, "comfort_profile.json")
OBS_LOG_FILE = os.path.join(BASE_DIR, "comfort_observations.json")

# Learning-rate schedule.
BASE_RATE = 0.60     # first overrides move the threshold a lot
DECAY = 0.15         # how fast we get more conservative as samples grow
MIN_RATE = 0.05      # never fully freeze - the user can always keep teaching it

# Sane bands per category. (temp in C; ambient light on the firmware's 0-100 scale)
BOUNDS = {
    "heating": (14.0, 26.0),
    "cooling": (22.0, 33.0),
    "lighting": (10.0, 85.0),
}

# Which sensor drives each comfort category.
SENSOR_FOR = {"heating": "temperature_c", "cooling": "temperature_c", "lighting": "ambient"}

# How much humidity nudges the *effective* cooling threshold, per %RH away from a
# neutral 50%. Small and optional. Positive humidity -> cool sooner (lower thresh).
HUMIDITY_COOL_SHIFT_PER_PCT = 0.04   # e.g. 70%RH -> cool ~0.8 C sooner
HUMIDITY_NEUTRAL = 50.0
HUMIDITY_MAX_SHIFT = 2.0             # never shift cooling target by more than 2 C


# ----------------------------------------------------------------------------- io
def _load(path, default):
    if os.path.isfile(path):
        try:
            with open(path) as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return default
    return default


def _save(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def _clamp(category, value):
    lo, hi = BOUNDS[category]
    return max(lo, min(hi, value))


# ------------------------------------------------------------------- learning core
def get_threshold(room, category, default, humidity=None):
    """Return the learned comfort threshold for this room+category, or `default`
    if nothing has been learned yet. For cooling, an optional humidity correction
    is applied on top so muggy air triggers cooling a little sooner."""
    profile = _load(PROFILE_FILE, {})
    entry = profile.get(room, {}).get(category)
    base = entry["threshold"] if entry else default

    if category == "cooling" and humidity is not None:
        shift = (humidity - HUMIDITY_NEUTRAL) * HUMIDITY_COOL_SHIFT_PER_PCT
        shift = max(-HUMIDITY_MAX_SHIFT, min(HUMIDITY_MAX_SHIFT, shift))
        base = base - shift  # higher humidity -> lower effective cool-above
    return base


def observe_override(room, category, sensor_value, forced_on,
                     humidity=None, default=None):
    """Record one override and pull the learned threshold toward the observed
    sensor value. `forced_on` is True if the user switched the appliance ON
    against the brain, False if they switched it OFF. (The direction is not
    actually needed to move the threshold - pulling toward the observed value is
    correct either way - but we store it so the observation log is auditable.)"""
    if sensor_value is None:
        return None

    profile = _load(PROFILE_FILE, {})
    room_entry = profile.setdefault(room, {})
    entry = room_entry.get(category)

    if entry is None:
        # Seed from the hard-coded default so the very first nudge is a small,
        # sensible move rather than a jump from nowhere.
        start = default if default is not None else sensor_value
        entry = {"threshold": float(start), "samples": 0,
                 "last_updated": None}

    samples = entry["samples"]
    rate = max(MIN_RATE, BASE_RATE / (1 + samples * DECAY))
    old = entry["threshold"]
    new = old + rate * (sensor_value - old)
    new = _clamp(category, new)

    entry["threshold"] = round(new, 2)
    entry["samples"] = samples + 1
    entry["last_updated"] = datetime.datetime.now().isoformat(timespec="seconds")
    room_entry[category] = entry
    _save(PROFILE_FILE, profile)

    _log_observation(room, category, sensor_value, forced_on, humidity, old, new)
    return entry


def _log_observation(room, category, sensor_value, forced_on, humidity, old, new):
    log = _load(OBS_LOG_FILE, [])
    log.append({
        "time": datetime.datetime.now().isoformat(timespec="seconds"),
        "room": room,
        "category": category,
        "sensor": SENSOR_FOR.get(category, "?"),
        "value": round(float(sensor_value), 2),
        "humidity": None if humidity is None else round(float(humidity), 1),
        "user_forced": "on" if forced_on else "off",
        "threshold_before": round(float(old), 2),
        "threshold_after": round(float(new), 2),
    })
    _save(OBS_LOG_FILE, log[-500:])   # keep the last 500 observations


# ------------------------------------------------------------- humidity comfort band
def note_comfortable_humidity(room, humidity):
    """Called when the user is present and NOT overriding anything - i.e. they're
    comfortable right now. Tracks a running mean humidity per room so the app can
    show a 'preferred humidity' and, later, drive a (de)humidifier."""
    if humidity is None:
        return
    profile = _load(PROFILE_FILE, {})
    room_entry = profile.setdefault(room, {})
    hb = room_entry.get("humidity_band", {"mean": float(humidity), "samples": 0})
    n = hb["samples"]
    hb["mean"] = round((hb["mean"] * n + humidity) / (n + 1), 1)
    hb["samples"] = n + 1
    room_entry["humidity_band"] = hb
    profile[room] = room_entry
    _save(PROFILE_FILE, profile)


# ----------------------------------------------------------------------- read-outs
def snapshot(room=None):
    """Everything learned so far, for the app / for your report's screenshots."""
    profile = _load(PROFILE_FILE, {})
    return profile.get(room, {}) if room else profile


# category <-> appliance-category mapping the brain already uses
CATEGORY_FROM_APPLIANCE = {"heating": "heating", "cooling": "cooling", "lighting": "lighting"}


# --- FIRMWARE NOTE -----------------------------------------------------------
# device.ino already has the DHT22. To feed humidity comfort, add one line in the
# REPORT section:
#     doc["humidity"] = dht.readHumidity();
# (guard NaN the same way tempC is guarded). Nothing else in the firmware changes.
# ---------------------------------------------------------------------------
