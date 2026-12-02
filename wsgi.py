"""
Effigence — single-process entry point, for hosting (Render, Fly, a VPS…).

Locally you run two processes on two ports:
    brain.py            :5000   the ESP32 boards post here (hardcoded in firmware)
    dashboard_server.py :5001   the dashboard

A hosted free tier gives you ONE web service on ONE port, so this mounts both
onto a single Flask app:

    /reading /socket/* /switch/* /health   brain, unchanged
    /api/*  and the React dashboard        the dashboard

    gunicorn wsgi:app

DEMO_MODE
---------
There are no ESP32 boards in the cloud. With DEMO_MODE=1 this generates
plausible readings through the real code path so the hosted copy is alive to
look at. It is clearly flagged as demo data in the API (`demo: true`) so a
hosted demo can never be mistaken for your actual home.

Leave DEMO_MODE unset to host it for real — then point the boards at the public
URL and it will show genuine readings.
"""

import datetime
import math
import os
import random
import threading
import time

import brain                      # registers the ESP32 routes on brain.app
import dashboard_api

app = brain.app
DEMO = os.environ.get("DEMO_MODE", "").strip() in ("1", "true", "yes", "on")


def _local_health():
    """brain's live state, read straight from its globals (no HTTP hop)."""
    return {
        "server": "running",
        "model": brain.MODEL_NAME,
        "prediction": brain.latest_prediction["kwh"],
        "socket_relay": brain.socket_data["relay"],
        "smart_switch": brain.switch_data["switch"],
        "light": brain.room_data["light"],
        "motion": bool(brain.room_data["motion"]),
    }


dashboard_api.set_local_brain(_local_health)
dashboard_api.register_dashboard(app)

# brain.py already owns "/" with a plain status page, and because it is
# registered first it shadows the dashboard's SPA route. Repoint that endpoint
# at the dashboard and keep brain's page at /status. Swapping the view function
# leaves the URL map alone, so every ESP32 route keeps working untouched.
_brain_status = app.view_functions.get("home")
if _brain_status is not None:
    app.view_functions["home"] = lambda: dashboard_api.spa("")
    app.add_url_rule("/status", "brain_status", _brain_status)


# --------------------------------------------------------------------------- #
# Demo feeder
# --------------------------------------------------------------------------- #
def _demo_reading(now):
    """A believable room: warmer and brighter by day, occupied at sane hours."""
    h = now.hour + now.minute / 60.0
    daylight = max(0.0, math.sin((h - 6) / 12 * math.pi))        # 0 at 06:00/18:00
    temp = 19 + 6 * daylight + random.uniform(-0.4, 0.4)
    light = int(max(0, min(4095, daylight * 3600 + random.uniform(-120, 120))))
    occupied = 1 if (7 <= h < 9 or 17 <= h < 23) and random.random() > 0.15 else 0
    return {
        "temperature": round(temp, 1),
        "humidity": round(55 + 10 * (1 - daylight) + random.uniform(-2, 2), 1),
        "light": light,
        "motion": occupied,
    }


def _demo_current(occupied):
    """Mostly idle, with the odd appliance switched on while someone's about."""
    if occupied and random.random() < 0.25:
        return round(random.uniform(0.6, 3.2), 3)        # ~140-740 W
    return round(max(0.0, random.gauss(0.05, 0.04)), 3)  # idle noise


def _demo_loop():
    time.sleep(4)
    client = app.test_client()                            # real handlers, no network
    while True:
        try:
            now = datetime.datetime.now()
            r = _demo_reading(now)
            client.post("/reading", json=r)
            client.post("/socket/update", json={
                "relay": brain.socket_data.get("relay", "ON"),
                "current": _demo_current(r["motion"]),
            })
        except Exception:
            pass                                          # never kill the thread
        time.sleep(2)


if DEMO:
    threading.Thread(target=_demo_loop, daemon=True, name="demo-feeder").start()


@app.after_request
def _mark_demo(resp):
    """Tell the UI when it is looking at generated data."""
    if DEMO:
        resp.headers["X-Effigence-Demo"] = "1"
    return resp


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    print("Effigence combined app on :%d  (demo data: %s)" % (port, "on" if DEMO else "off"))
    app.run(host="0.0.0.0", port=port, threaded=True)
