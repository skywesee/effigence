"""
Proof that the RL agent learns to control the switches from user behaviour alone.

We invent a HIDDEN user whose true comfort preferences the agent has never been
told:
    * heater  ON when the room is colder than 21 C
    * fan      ON when the room is warmer than 25 C
    * light    ON when ambient brightness is below 45
The agent starts only with a rough rule-of-thumb (heat below 18, cool above 26,
light below 40) - deliberately WRONG vs the hidden truth - and must discover the
real boundaries purely from the user overriding it.

Every simulated reading:
  1. the Pi sees the current switch states and decides commands
  2. the ESP32 'executes' them (we update the states)
  3. the hidden user flips anything that doesn't match their true preference
     (this is an override - the only teaching signal the agent ever gets)

We then watch the override rate fall as the agent learns. A falling override rate
means the user is having to correct the system less and less - i.e. it learned.
"""

import random, datetime
import rl_agent, brain

rl_agent.reset()
random.seed(1)

DEV, ROOM = "sb01", "living_room"

# ---- the hidden truth the agent must discover (it is NOT given these) ----
def user_wants(appliance, temp, ambient):
    if appliance == "heater":      return temp < 21
    if appliance == "ceiling_fan": return temp > 25
    if appliance == "led_bulb":    return ambient < 45
    return False

# current physical switch states
states = {"heater": "off", "ceiling_fan": "off", "led_bulb": "off"}
WATTS = {"heater": 1980, "ceiling_fan": 75, "led_bulb": 40}

def build_reading(temp, ambient, occupied):
    return {
        "device_id": DEV, "room": ROOM, "temperature_c": temp,
        "occupancy": occupied, "ambient_light": ambient, "humidity": 45,
        "switches": [{"name": n, "power_w": WATTS[n] if states[n] == "on" else 0,
                      "state": states[n]} for n in states],
    }

N = 900
window = 100
override_hist = []

for step in range(1, N + 1):
    temp = round(random.uniform(15, 29), 1)
    ambient = random.randint(10, 80)
    occupied = random.random() < 0.85

    reading = build_reading(temp, ambient, occupied)
    resp = brain.build_response(reading, DEV)

    # ESP executes the Pi's commands
    for c in resp["commands"]:
        states[c["switch"]] = c["command"] if c["command"] in ("on", "off") else "off"

    # hidden user corrects anything they don't like (only if present)
    overrode = 0
    decisions = 0
    if occupied:
        for n in states:
            # agent only makes a real choice when the gate allows both options
            gate = brain._gate_actions(rl_agent.CONTROLLABLE[n],
                                       {"temp": temp, "ambient": ambient})
            if len(gate) < 2:
                continue
            decisions += 1
            desired = "on" if user_wants(n, temp, ambient) else "off"
            if states[n] != desired:
                states[n] = desired          # the override
                overrode += 1
    override_hist.append((decisions, overrode))

print("Hidden truth the agent had to discover on its own:")
print("   heater ON below 21C   |   fan ON above 25C   |   light ON below 45\n")
print("Agent started with the WRONG rule of thumb (18 / 26 / 40).\n")
print(f"{'readings':>12} | override rate (how often the user had to correct it)")
print("-" * 64)
for w in range(0, N, window):
    chunk = override_hist[w:w + window]
    dec = sum(d for d, _ in chunk)
    ov = sum(o for _, o in chunk)
    rate = (ov / dec * 100) if dec else 0
    bar = "#" * int(rate / 2)
    print(f"{w+1:>5}-{w+window:<6} | {rate:5.1f}%  {bar}")

print("\nWhat the agent learned (crossover temperature it discovered):")
for cat, truth in [("heating", "21C"), ("cooling", "25C")]:
    t = rl_agent.learned_comfort_temperature(ROOM, cat, occupied=True,
                                             hour=datetime.datetime.now().hour,
                                             weekend=datetime.datetime.now().weekday() >= 5)
    print(f"   {cat:8s}: learned boundary ~= {t}C   (hidden truth {truth})")

print("\nA peek inside the Q-table (heater, occupied, this time-of-day):")
now = datetime.datetime.now()
for mid in [16, 18, 20, 21, 22, 24]:
    ctx = {"room": ROOM, "temp": mid, "occupied": True, "ambient": 30,
           "humidity": 45, "hour": now.hour, "weekend": now.weekday() >= 5}
    info = rl_agent.explain("heating", ctx)
    if info.get("known"):
        pick = info["would_do"].upper()
        print(f"   {mid}C: Q(on)={info['q_on']:+6.2f}  Q(off)={info['q_off']:+6.2f}"
              f"  -> {pick}  [{info['confidence']} confidence]")
