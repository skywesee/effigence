"""Software simulator for one Effigence home.

Mimics the home's rooms and the devices in them (an ESP32 switchboard per room)
without any physical hardware. Each loop it asks the brain what's registered
(`GET /api/home`), so rooms and devices you add in the app are picked up
automatically without a restart — and removed ones simply stop reporting.

Seasonal temperature / daylight come from `effigence_household_daily.csv` (not
just random noise); an hour-of-day pattern is layered on top.

Usage:
    python simulate_devices.py                 # loop forever
    python simulate_devices.py --interval 2    # faster loop (seconds)
    python simulate_devices.py --once          # one round per room, then exit
    python simulate_devices.py --month 1       # pretend it's January (cold demo)
    python simulate_devices.py --url http://host:5000/reading
"""
import argparse
import os
import random
import time
import datetime

import pandas as pd
import requests

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE_DIR, "effigence_household_daily.csv")
DEFAULT_BASE = "http://127.0.0.1:5000"

# used only if the brain's registry can't be reached
FALLBACK_ROOMS = [{"id": "room_living", "name": "Living room"}]
FALLBACK_DEVICES = [
    {"id": "d1", "name": "Heater", "room_id": "room_living", "category": "heating", "watts": 2000, "quantity": 1, "essential": False},
    {"id": "d2", "name": "LED lights", "room_id": "room_living", "category": "lighting", "watts": 10, "quantity": 4, "essential": False},
    {"id": "d3", "name": "Wi-Fi router", "room_id": "room_living", "category": "neutral", "watts": 10, "quantity": 1, "essential": True},
]


def month_profile(df):
    g = df.groupby("month").agg(
        avg_temp_c=("avg_temp_c", "mean"),
        daylight_hrs=("daylight_hrs", "mean"),
        supply_factor=("supply_factor", "mean"),
    )
    return {int(m): row._asdict() for m, row in zip(g.index, g.itertuples(index=False))}


def occupancy_for_hour(hour):
    if 0 <= hour < 6:
        return 0.85
    if 9 <= hour < 17:
        return 0.35
    if 18 <= hour < 23:
        return 0.9
    return 0.7


def ambient_light_for_hour(hour, daylight_hrs):
    half = daylight_hrs / 2.0
    if abs(hour - 12) >= half:
        return random.randint(0, 15)
    frac = 1 - abs(hour - 12) / half
    return int(max(0, min(100, frac * 100 + random.randint(-10, 10))))


def make_reading(room, devices, now, profile):
    prof = profile[now.month]
    temp = round(prof["avg_temp_c"] + random.uniform(-3, 3), 1)
    daylight = prof["daylight_hrs"]
    occupied = random.random() < occupancy_for_hour(now.hour)
    ambient = ambient_light_for_hour(now.hour, daylight)

    switches = []
    for dev in devices:
        cat = dev.get("category", "neutral")
        essential = bool(dev.get("essential", False))
        watts = float(dev.get("watts", 100)) * max(1, int(dev.get("quantity", 1)))
        if essential:
            want = True
        elif cat == "heating":
            want = temp < 16
        elif cat == "cooling":
            want = temp > 26
        elif cat == "lighting":
            want = ambient < 55
        else:
            want = random.random() < 0.5
        # a forgetful occupant: loads sometimes left on in an empty room, lights
        # occasionally left on in daylight — real waste for the brain to catch.
        if essential:
            on = True
        elif not occupied:
            on = want and random.random() < 0.6
        elif cat == "lighting":
            on = want or random.random() < 0.2
        else:
            on = want
        power = round(watts * random.uniform(0.85, 1.05), 1) if on else 0.0
        switches.append({"name": dev["name"], "power_w": power, "state": "on" if on else "off",
                         "category": cat, "essential": essential})

    return {
        "device_id": room["id"],
        "room": room["name"],
        "temperature_c": temp,
        "occupancy": occupied,
        "ambient_light": ambient,
        "daylight_hrs": round(daylight, 2),
        "supply_factor": round(prof["supply_factor"], 3),
        "switches": switches,
    }


def fetch_home(base):
    try:
        r = requests.get(base + "/api/home", timeout=4)
        if r.status_code == 200:
            d = r.json()
            return d.get("rooms", []), d.get("devices", [])
    except requests.RequestException:
        pass
    return None, None


def post(reading, base, timeout=5):
    try:
        r = requests.post(base + "/reading", json=reading, timeout=timeout)
        if r.status_code == 200:
            res = r.json()
            print("  {:16s} eco {:>3}  {} kWh  -> {}".format(
                reading["room"], res["eco_score"], res["estimated_kwh"], res["message"]))
            return res
        print("  {} -> HTTP {}".format(reading["room"], r.status_code))
    except requests.RequestException as exc:
        print("  brain not reachable ({}). Is `python brain.py` running?".format(exc))
    return None


def main():
    ap = argparse.ArgumentParser(description="Effigence device simulator (single home)")
    ap.add_argument("--url", default=DEFAULT_BASE + "/reading", help="brain /reading endpoint")
    ap.add_argument("--interval", type=float, default=3.0, help="seconds between rounds")
    ap.add_argument("--once", action="store_true", help="one round per room, then exit")
    ap.add_argument("--seed", type=int, default=None, help="RNG seed for reproducibility")
    ap.add_argument("--month", type=int, default=None, metavar="1-12",
                    help="pretend it is this month (e.g. 1 for a cold, action-heavy winter demo)")
    args = ap.parse_args()

    if args.seed is not None:
        random.seed(args.seed)

    base = args.url[:-len("/reading")] if args.url.endswith("/reading") else args.url
    df = pd.read_csv(DATA_FILE)
    profile = month_profile(df)

    print("Effigence simulator -> {}  (registry-driven, one home)".format(base))
    rounds = 0
    while True:
        now = datetime.datetime.now()
        if args.month:
            now = now.replace(month=max(1, min(12, args.month)))
        rooms, devices = fetch_home(base)
        if rooms is None:
            rooms, devices = FALLBACK_ROOMS, FALLBACK_DEVICES
        print("[{:%H:%M:%S}] round {} · {} room(s)".format(now, rounds + 1, len(rooms)))
        for room in rooms:
            devs = [d for d in devices if d.get("room_id") == room["id"]]
            post(make_reading(room, devs, now, profile), base)
        rounds += 1
        if args.once:
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
