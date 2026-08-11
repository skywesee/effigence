"""
rl_agent.py - the reinforcement-learning controller for Effigence.

============================================================================
WHAT THIS IS, IN ONE PARAGRAPH
============================================================================
This is a tabular Q-learning agent. For every controllable appliance (heater,
fan, lights) it decides ON or OFF based on the current situation, sends that
command to the ESP32, and then watches what the user does. If the user leaves
the command alone, the agent got it right and is rewarded. If the user undoes
it within a few minutes, the agent got it wrong and is penalised. Over time it
fills in a table that says, for each situation, how good ON is and how good OFF
is - and it simply picks the better one. It never stops learning, so if your
habits change, it follows.

============================================================================
THE REINFORCEMENT-LEARNING VOCABULARY, MAPPED TO OUR SYSTEM
============================================================================
  Agent        -> this module (runs on the Raspberry Pi)
  Environment  -> the room + the user
  State (s)    -> a short description of the situation: which room, how warm,
                  occupied or not, time of day, weekday/weekend, how bright
  Action (a)   -> "on" or "off" for one appliance
  Reward (r)   -> +1 the user accepted it, plus a bonus for energy saved;
                  -10 if the user overrode it (comfort/preference violated)
  Policy       -> "in this state, pick the action with the higher Q-value"
  Q(s, a)      -> a learned number: how good action a is in state s
  Learning     -> after we see the result, nudge Q(s,a) toward what we observed

The update is the classic Q-learning / temporal-difference rule:

    Q(s, a)  <-  Q(s, a) + alpha * ( r + gamma * max_a' Q(s', a') - Q(s, a) )

  alpha = learning rate (how big a step we take; shrinks as we get confident)
  gamma = discount (how much we care about the next state's value)
  s'    = the state at the *next* reading (where we find out what the user did)

============================================================================
WHY THIS LEARNS FAST AND NEEDS NO PRE-COLLECTED DATASET
============================================================================
1. WARM START. The first time we hit any situation, we seed the table from the
   old rule-of-thumb (cold room -> heat is good). So the agent behaves sensibly
   from minute one and only improves from there - no "dumb phase".
2. IMMEDIATE, DENSE FEEDBACK. The reward arrives on the very next reading (a few
   seconds later), not at the end of some long episode. Every single override is
   a labelled training example. This makes the problem behave almost like a
   "contextual bandit", which is about the most sample-efficient RL there is.
3. SMALL STATE SPACE. We discretise the sensors into a handful of bins and only
   keep the features that matter for each appliance. A few hundred situations,
   not millions. A plain table covers it - no neural network, no GPU.
4. SAFETY ENVELOPE. The agent is only ever asked to decide the genuinely
   ambiguous cases (an occupied room). Empty rooms, essential loads, and
   commands the user has firmly rejected are handled by fixed safety rules, so
   the agent never wastes learning on the obvious.

=> We do NOT need a bigger dataset. The system generates its own training signal
   continuously while it runs. The only thing that makes it better is USE (time),
   not more stored data. A week of normal living per room is plenty to converge.

============================================================================
IT ALWAYS KEEPS LEARNING
============================================================================
alpha never drops to zero and we keep a small exploration rate, so the agent
keeps adapting to seasonal shifts, new appliances, and changed routines for as
long as it runs. Its table is saved to disk (qtable.json) after every reading,
so learning survives reboots and power cuts.
"""

import json
import os
import random
import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
QTABLE_FILE = os.path.join(BASE_DIR, "qtable.json")
PENDING_FILE = os.path.join(BASE_DIR, "rl_pending.json")

# ----------------------------------------------------------------------------
# HYPERPARAMETERS  (all in one place, all explained)
# ----------------------------------------------------------------------------
GAMMA = 0.85            # how much the next state's value matters (0=greedy now)
ALPHA_START = 0.50      # initial learning rate for a fresh situation
ALPHA_MIN = 0.05        # never fully stop learning
ALPHA_DECAY = 0.10      # alpha = max(ALPHA_MIN, ALPHA_START / (1 + visits*DECAY))

EPS_START = 0.20        # 20% chance to "explore" (try the non-preferred action)
EPS_MIN = 0.01          # a tiny bit of exploration forever, so it keeps adapting
EPS_DECAY = 0.002       # epsilon shrinks with experience (settles after ~90 readings)

# Reward weights. The override penalty is deliberately much larger than any
# energy bonus, so the agent will NEVER sacrifice your comfort to save power -
# it only saves power when you've shown you don't mind.
OVERRIDE_PENALTY = -10.0
ACCEPT_REWARD = 1.0
ENERGY_REWARD_PER_KW = 2.0   # bonus for each kW switched off and left off
PEAK_BONUS = 1.0             # extra for saving during peak-tariff hours

# HARD CEILING on the savings bonus. Without this the bonus grows linearly with
# wattage, so a big enough load (a 4.5 kW geyser: 1 + 9.0 + 1.0 = 11.0) out-earns
# the -10 override penalty, and the agent learns it is worth annoying you to
# switch that load off. The cap keeps the comfort-first invariant true for a load
# of ANY size: the best possible accept can never pay for a single override.
MAX_SAVINGS_BONUS = 5.0      # ceiling on (energy + peak) combined
MAX_ACCEPT_REWARD = ACCEPT_REWARD + MAX_SAVINGS_BONUS

# Enforced at import: comfort must always dominate savings.
assert MAX_ACCEPT_REWARD < -OVERRIDE_PENALTY, (
    "reward misconfigured: a best-case accept (%.1f) must stay below the cost of "
    "one override (%.1f), or the agent can profit by overriding the user"
    % (MAX_ACCEPT_REWARD, -OVERRIDE_PENALTY)
)

ACTIONS = ["off", "on"]

# Which appliances the agent is allowed to control, and their comfort category.
# (Essential loads like the fridge are simply not in this list.)
CONTROLLABLE = {
    "heater": "heating", "heater_blower": "heating", "geyser": "heating",
    "electric_blanket": "heating",
    "ceiling_fan": "cooling", "cooler": "cooling",
    "led_bulb": "lighting",
}


# ----------------------------------------------------------------------------
# DISCRETISERS  - turn raw sensor numbers into a few named bins
# ----------------------------------------------------------------------------
def temp_bin(t):
    # 1 C resolution (floor) so a boundary that sits on a whole degree splits
    # cleanly instead of falling inside a bin and forcing avoidable overrides.
    if t < 8:    return "t<8"
    if t >= 30:  return "t>=30"
    return f"t{int(t)}"

def light_bin(a):
    # 5-unit resolution across the range, for the same clean-split reason.
    if a < 5:    return "l0"
    if a >= 95:  return "l19"
    return f"l{int(a // 5)}"

def time_bin(h):
    if 5 <= h < 11:  return "morning"
    if 11 <= h < 17: return "afternoon"
    if 17 <= h < 22: return "evening"
    return "night"

def hum_bin(h):
    if h is None:    return "na"
    return "humid" if h >= 60 else "normal"


# ----------------------------------------------------------------------------
# STATE ENCODING - only the features that matter for each appliance, to keep the
# table small and learning fast.
# ----------------------------------------------------------------------------
def encode_state(category, ctx):
    room = ctx["room"]
    occ = "in" if ctx["occupied"] else "out"
    if category == "heating":
        return f"{room}|heating|{temp_bin(ctx['temp'])}|{occ}|{time_bin(ctx['hour'])}|{'we' if ctx['weekend'] else 'wd'}"
    if category == "cooling":
        return f"{room}|cooling|{temp_bin(ctx['temp'])}|{occ}|{hum_bin(ctx['humidity'])}|{time_bin(ctx['hour'])}"
    if category == "lighting":
        return f"{room}|lighting|{light_bin(ctx['ambient'])}|{occ}|{time_bin(ctx['hour'])}"
    return f"{room}|{category}|{occ}"


# ----------------------------------------------------------------------------
# STORAGE
# ----------------------------------------------------------------------------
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


def _row(q, state, warm_action):
    """Fetch the Q-values for a state, creating them with a WARM START the first
    time we see it: the action the old rule would have taken starts slightly
    positive, so the agent defaults to sensible behaviour before it has learned
    anything of its own."""
    if state not in q:
        row = {"off": 0.0, "on": 0.0, "visits": 0}
        if warm_action in ("on", "off"):
            row[warm_action] = 0.5     # gentle nudge toward the rule's choice
        q[state] = row
    return q[state]


# ----------------------------------------------------------------------------
# THE RULE-OF-THUMB  - used only for warm-starting and as a readable fallback.
# This is the same common-sense logic the system had before RL; the agent starts
# here and then learns where the user actually disagrees with it.
# ----------------------------------------------------------------------------
def rule_action(category, ctx):
    if category == "heating":
        return "on" if ctx["temp"] < 18 else "off"
    if category == "cooling":
        return "on" if ctx["temp"] > 26 else "off"
    if category == "lighting":
        return "on" if ctx["ambient"] < 40 else "off"
    return "off"


# ----------------------------------------------------------------------------
# ACTION SELECTION  (epsilon-greedy within the allowed actions)
# ----------------------------------------------------------------------------
def choose_action(category, ctx, allowed, nominal_watts, device_id, appliance):
    """Pick an action for this appliance, remember it as 'pending' so we can
    grade it on the next reading, and return it."""
    q = _load(QTABLE_FILE, {})
    meta = q.get("_meta", {"steps": 0})

    warm = rule_action(category, ctx)
    state = encode_state(category, ctx)
    row = _row(q, state, warm)

    if len(allowed) == 1:
        action = allowed[0]                     # only one safe choice - take it
        explored = False
    else:
        eps = max(EPS_MIN, EPS_START - meta["steps"] * EPS_DECAY)
        if random.random() < eps:
            action = random.choice(allowed)     # explore
            explored = True
        else:
            # exploit: the higher-valued action among those allowed
            action = max(allowed, key=lambda a: row[a])
            explored = False

    meta["steps"] = meta.get("steps", 0) + 1
    q["_meta"] = meta
    _save(QTABLE_FILE, q)

    # remember what we did, so settle() can reward/penalise it next time
    pending = _load(PENDING_FILE, {})
    pending[f"{device_id}|{appliance}"] = {
        "state": state, "action": action, "category": category,
        "nominal_watts": nominal_watts,
        "time": datetime.datetime.now().isoformat(timespec="seconds"),
    }
    _save(PENDING_FILE, pending)
    return action, explored


# ----------------------------------------------------------------------------
# LEARNING  - grade the previous action against what the user actually did
# ----------------------------------------------------------------------------
def settle(device_id, ctx, switches, peak_hour, window_minutes=30):
    """Called at the start of every reading. For each controllable appliance we
    commanded last time, look at its CURRENT state to see whether the user
    overrode us, compute the reward, and apply the Q-learning update."""
    pending = _load(PENDING_FILE, {})
    if not pending:
        return []

    q = _load(QTABLE_FILE, {})
    state_now = {}      # cache encoded next-states per category
    events = []
    now = datetime.datetime.now()
    current_state = {s["name"]: s.get("state", "off") for s in switches}

    for sw in switches:
        appliance = sw["name"]
        key = f"{device_id}|{appliance}"
        pend = pending.get(key)
        if not pend:
            continue

        # ignore stale pending actions (e.g. after a long gap)
        try:
            age = (now - datetime.datetime.fromisoformat(pend["time"])).total_seconds() / 60
        except Exception:
            age = 0
        if age > window_minutes:
            pending.pop(key, None)
            continue

        commanded = pend["action"]
        actual = current_state.get(appliance, "off")
        overridden = (actual != commanded)   # user changed it back

        reward = compute_reward(commanded, overridden, pend["nominal_watts"],
                                ctx["occupied"], peak_hour)

        # Q-learning update
        category = pend["category"]
        s = pend["state"]
        if category not in state_now:
            state_now[category] = encode_state(category, ctx)
        s_next = state_now[category]

        row = _row(q, s, None)
        next_row = _row(q, s_next, None)
        row["visits"] = row.get("visits", 0) + 1
        alpha = max(ALPHA_MIN, ALPHA_START / (1 + row["visits"] * ALPHA_DECAY))
        best_next = max(next_row["off"], next_row["on"])
        td_target = reward + GAMMA * best_next
        row[commanded] = round(row[commanded] + alpha * (td_target - row[commanded]), 4)

        events.append({"appliance": appliance, "action": commanded,
                       "overridden": overridden, "reward": round(reward, 2)})
        pending.pop(key, None)

    _save(QTABLE_FILE, q)
    _save(PENDING_FILE, pending)
    return events


def compute_reward(action, overridden, nominal_watts, occupied, peak_hour):
    """The reward function - the single most important piece of the whole system,
    because it defines what 'good' means. Read this and you understand the agent."""
    if overridden:
        # The user undid us. Whatever we did, it was wrong for them right now.
        return OVERRIDE_PENALTY
    # Not overridden: the user accepted our decision.
    r = ACCEPT_REWARD
    if action == "off":
        # We turned something off and it stayed off => real energy saved.
        bonus = (nominal_watts / 1000.0) * ENERGY_REWARD_PER_KW
        if peak_hour:
            bonus += PEAK_BONUS
        # Capped: past ~2 kW the extra watts stop buying extra reward, so no
        # load is ever large enough to make overriding the user worthwhile.
        r += min(bonus, MAX_SAVINGS_BONUS)
    return r


# ----------------------------------------------------------------------------
# READ-OUTS  (for the app, and for explaining the agent in your report)
# ----------------------------------------------------------------------------
def snapshot():
    return _load(QTABLE_FILE, {})


def explain(category, ctx):
    """Human-readable: what would the agent do right now, and how sure is it?"""
    q = _load(QTABLE_FILE, {})
    state = encode_state(category, ctx)
    row = q.get(state)
    if not row:
        return {"state": state, "known": False,
                "would_do": rule_action(category, ctx), "reason": "no experience yet (using rule of thumb)"}
    choice = "on" if row["on"] >= row["off"] else "off"
    margin = abs(row["on"] - row["off"])
    return {"state": state, "known": True, "would_do": choice,
            "q_on": row["on"], "q_off": row["off"], "visits": row.get("visits", 0),
            "confidence": "high" if margin > 3 else "medium" if margin > 1 else "low"}


def learned_comfort_temperature(room, category="heating", occupied=True,
                                hour=19, weekend=False):
    """Derive a HUMAN-READABLE comfort threshold straight from the Q-table.
    We scan temperatures from cold to warm and find where the agent flips from
    preferring the appliance ON to preferring it OFF. That crossover IS the
    learned comfort boundary - a nice number to show in the UI."""
    q = _load(QTABLE_FILE, {})
    boundary = None
    for deg in range(10, 30):
        ctx = {"room": room, "temp": deg, "occupied": occupied, "hour": hour,
               "weekend": weekend, "ambient": 30, "humidity": 45}
        row = q.get(encode_state(category, ctx))
        if not row:
            continue
        on_pref = row["on"] >= row["off"]
        if category == "heating" and on_pref:
            boundary = deg          # warmest temp where it still wants heat ON
        elif category == "cooling" and not on_pref:
            boundary = deg          # warmest temp where it still wants cooling OFF
    if boundary is None:
        return None
    # the boundary sits just above the last "on" degree for heating
    return boundary + 1 if category == "heating" else boundary + 1


def reset():
    for f in (QTABLE_FILE, PENDING_FILE):
        if os.path.isfile(f):
            os.remove(f)
