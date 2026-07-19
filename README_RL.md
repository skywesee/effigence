# Effigence — Reinforcement-Learning Controller

This document explains the RL brain end to end: what it does, how it learns, how
to run it, and — a question the group asked directly — whether it needs more
data. It's written to be **explained in a viva**, so every design choice has a
plain-English reason.

---

## 1. What it does in one sentence

For every controllable appliance (heater, fan, lights) the agent decides **ON or
OFF**, sends that command to the ESP32, watches whether you accept or undo it,
and continuously updates itself so it needs correcting less and less.

---

## 2. The idea, in kitchen-table language

Imagine a new flatmate who controls the switches. On day one they follow simple
common sense ("it's cold, put the heater on"). Every time they guess wrong, you
flip the switch back — and they *remember that*. After a few days they've learned
exactly how **you** like each room, and you barely touch the switches anymore.

That flatmate is the agent. Your act of overriding is the only teacher it needs.

---

## 3. The RL vocabulary, mapped to our system

| RL term | In Effigence |
|---|---|
| **Agent** | `rl_agent.py`, running on the Raspberry Pi |
| **Environment** | the room + you |
| **State** `s` | the situation: room, how warm, occupied?, time of day, weekday/weekend, brightness |
| **Action** `a` | `on` or `off` for one appliance |
| **Reward** `r` | **+1** you accepted it (plus a bonus for energy saved); **−10** you overrode it |
| **Policy** | "in this state, pick the action with the higher Q-value" |
| **Q(s, a)** | a learned score: how good action `a` is in state `s` |

The learning rule is the classic **Q-learning** update:

```
Q(s, a) ← Q(s, a) + α · ( r + γ · max Q(s', a') − Q(s, a) )
```

- `α` (alpha) — learning rate: how big a correction we make. Starts large, shrinks as we get confident, never hits zero.
- `γ` (gamma) — discount: how much the next moment's value matters (0.85).
- `s'` — the state at the **next** reading, where we find out what you did.

That single line is the entire "intelligence." Everything else is plumbing.

---

## 4. Why the reward function is the whole design

Read `compute_reward()` in `rl_agent.py` and you understand the agent's values:

- **Override → −10.** You undid us; we were wrong for you, full stop.
- **Accepted → +1**, and if we turned something **off** and it stayed off, a bonus
  proportional to the watts saved (extra during peak-tariff hours).

The override penalty (−10) is deliberately **much bigger** than any energy bonus
(a heater is worth about +4). So the agent will **never freeze you to save
power** — it only saves energy when you've shown you don't mind. Comfort always
wins; savings are the tie-breaker. That balance is the core of the whole project,
and it's four lines of code you can point to.

---

## 5. How a single reading flows

```
ESP32 sends a reading  ─►  brain.build_response()
                              │
     1. rl_agent.settle()  ── grade last round's commands:
                              did you accept or override? update Q(s,a)
                              │
     2. decide()          ── for each appliance:
                              • safety envelope picks the allowed actions
                              • rl_agent.choose_action() picks on/off
                              • remember it for next-round grading
                              │
                            return commands  ─►  ESP32 switches the relays
```

Learning happens at step 1 of the **next** reading, because that's when we can
see what you did to the last command. A few seconds later, the loop repeats.

---

## 6. The safety envelope (why RL never does anything stupid)

The agent is only allowed to choose in genuinely ambiguous situations. Hard rules
wrap around it:

- **Essential loads** (fridge, router) are never touched — they aren't in the
  controllable list at all.
- **Empty room** → the only allowed action is OFF. Nothing to explore, nothing to
  get wrong, no comfort cost.
- **Nonsensical actions gated out** — never heat a hot room, never cool a cold
  one (`_gate_actions()` in `brain.py`).
- **Persistent disagreement handled automatically** — because an override scores
  −10, two or three overrides drive that action's Q-value below the alternative
  and the agent flips on its own. (This *replaces* the old separate
  "override-suppression" counter — Q-learning subsumes it.)

So RL owns the *judgement calls*; fixed rules own the *safety*. That's the
standard, defensible way to put learning into a real control system.

---

## 7. **Do we need more data?** (the group's question)

**No — and here's the precise reason.**

There is no dataset to collect. The agent learns **online**, from its own live
interactions, and three properties make that enough:

1. **Warm start.** The first time it meets any situation, the table is seeded
   from the old common-sense rule, so it behaves sensibly immediately — there's
   no "collect 10,000 samples first" phase.
2. **Dense, immediate reward.** Feedback arrives on the *next reading* (seconds
   later), not at the end of a long episode. Every override is one clean labelled
   example. Technically this makes the problem close to a **contextual bandit**,
   which is about the most sample-efficient learning there is.
3. **Tiny state space.** We bin the sensors and keep only the features that
   matter per appliance, so there are a few hundred situations, not millions. A
   plain lookup table covers it — no neural network, no GPU, no big data.

**Evidence (from `test_rl.py`):** against a simulated user with a hidden comfort
policy the agent was never told, the override rate fell from **8% to ~1% within
the first ~100 readings**, and it recovered the hidden boundaries **exactly**
(heating 21 °C, cooling 25 °C). At a realistic reading cadence that's a day or
two of normal living per room.

What *does* help is **time/usage** (more days of the agent being used), not a
bigger stored dataset. The kWh-prediction model (`effigence_model.pkl`) is a
separate thing and still needs a real energy meter to retrain — that hasn't
changed. The RL controller does **not** need it.

> One honest caveat: the more *distinct* rooms/appliances you add, the more
> situations there are to learn, so each new room takes its own day-or-two to
> settle. Learning is per-room. That's expected and fine.

---

## 8. It never stops learning

`α` never reaches zero and a small exploration rate (`ε`, ~1%) always remains, so
the agent keeps adapting to seasonal shifts, new routines, and new appliances for
as long as it runs. The Q-table is written to `qtable.json` after every reading,
so learning **survives reboots and power cuts**.

---

## 9. Files

| File | What it is |
|---|---|
| `rl_agent.py` | **The RL brain.** State encoding, action choice, the Q-learning update, the reward function, safety-relevant read-outs. Fully commented. |
| `brain.py` | The Flask server. `decide()` now asks the agent (inside the safety envelope); `build_response()` runs the learning step first, then decides. |
| `learning.py` | Occupancy-pattern learning (kept — feeds the "room is usually empty now" insight). |
| `device.ino` | ESP32 firmware. Now also reports **humidity** (two added lines around the DHT read). |
| `test_rl.py` | The proof: simulates a hidden-preference user and shows the override rate collapse + the learned boundaries. **Run this to see it learn.** |
| `knowledge_base.json` | Appliance list, tariff/location constants, peak hours, etc. |
| `qtable.json` | The learned Q-table (created on first run; safe to delete to reset learning). |
| `rl_pending.json` | Bookkeeping: the last command per appliance, awaiting grading (auto-created). |

`comfort.py` and `occupancy_ql.py` from the earlier step are **optional** now: the
RL agent has taken over control decisions, and it can report a human-readable
comfort temperature itself via `rl_agent.learned_comfort_temperature()`. Keep
them only if you want their separate read-outs.

---

## 10. Running it

```bash
pip install flask pandas scikit-learn

# see it learn (no hardware needed):
python3 test_rl.py

# start the real server:
python3 brain.py            # Flask on port 5000

# quick canned check:
python3 brain.py --selftest
```

Every `/reading` response now includes:
- `commands` — the on/off instructions the ESP32 executes (unchanged shape),
- `learned_this_step` — what the agent just learned from your last actions,
- `agent_view` — for each category, what it would do now and how confident it is.

---

## 11. Tuning knobs (all at the top of `rl_agent.py`, all explained)

| Knob | Meaning | Turn it up if… |
|---|---|---|
| `OVERRIDE_PENALTY` | how strongly an override is punished | the agent isn't respecting your corrections fast enough |
| `ENERGY_REWARD_PER_KW` | how much energy-saving is valued | you want it more aggressive about switching things off |
| `EPS_START` / `EPS_MIN` | how much it experiments | lower if random switching annoys you; higher to adapt faster |
| `ALPHA_START` | how fast it learns per correction | rarely needs changing |
| temperature/light bins | resolution of "situations" | finer = sharper boundaries, slightly slower to fill |

---

## 12. How to describe this in the report (three sentences)

> Effigence uses tabular Q-learning to control each appliance. The agent is
> rewarded when the user accepts its command and penalised when the user
> overrides it, so it continuously learns each room's true comfort preferences
> from behaviour alone, with fixed safety rules guaranteeing it never wastes
> energy in empty rooms or overrides essential loads. Because feedback is
> immediate and the state space is small, it learns online within a day or two of
> use and needs no pre-collected training dataset.
