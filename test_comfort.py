"""Demonstrate continuous comfort learning: a living-room occupant who likes it
warmer than the 20 C default keeps switching the heater back on. Watch the
learned heat-below threshold climb toward what they actually want, then converge
(they stop overriding once the brain agrees with them)."""

import os, json, importlib

# start from a clean slate
for f in ["comfort_profile.json", "comfort_observations.json",
          "override_counts.json", "room_patterns.json", "predictions_log.csv"]:
    if os.path.isfile(f):
        os.remove(f)

import comfort
import learning
import brain
importlib.reload(comfort); importlib.reload(learning); importlib.reload(brain)

ROOM = "living_room"
DEV = "sb01"


def show():
    prof = comfort.snapshot(ROOM).get("heating")
    if prof:
        return f"heat_below_c = {prof['threshold']}  (after {prof['samples']} overrides)"
    return "heat_below_c = 20.0  (default, nothing learned yet)"


print("Scenario: occupant is comfortable around 23 C, brain default is 20 C.\n")
print("start:", show())

# The user sits at ~21-22 C. The brain thinks that's 'warm enough' and keeps
# turning the heater off; the user keeps turning it back on.
temps = [21, 21, 22, 21, 22, 22, 23, 22, 23, 23]

for i, t in enumerate(temps, 1):
    # Reading A: heater is ON, room is at t. Brain will say 'warm enough' -> off,
    # and remembers issuing that command.
    brain.build_response({
        "device_id": DEV, "room": ROOM, "temperature_c": t, "occupancy": True,
        "ambient_light": 30, "humidity": 45,
        "switches": [{"name": "heater", "power_w": 1980, "state": "on"}],
    }, DEV)

    # Reading B (moments later): the user has flipped the heater back ON against
    # the brain. Same temperature. This is the override the system learns from.
    brain.build_response({
        "device_id": DEV, "room": ROOM, "temperature_c": t, "occupancy": True,
        "ambient_light": 30, "humidity": 45,
        "switches": [{"name": "heater", "power_w": 1980, "state": "on"}],
    }, DEV)

    print(f"override #{i:2d} at {t} C ->", show())

print("\nConverged. The brain now keeps the heater on where the user wants it,")
print("so the overrides stop naturally.\n")

# quick look at the humidity band and the raw observation log
prof = comfort.snapshot(ROOM)
print("full learned living-room profile:")
print(json.dumps(prof, indent=2))

print("\nlast 3 logged observations (auditable training data):")
obs = json.load(open("comfort_observations.json"))
print(json.dumps(obs[-3:], indent=2))
