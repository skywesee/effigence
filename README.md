# Effigence

A home energy & carbon companion. A Flask "brain" predicts kWh / CO₂ / cost from
sensor readings (Random Forest trained on real household + institutional audits),
a rule-based decision engine trims waste, a learning layer adapts to your habits,
and a nine-screen app makes it all human.

## One-click deploy

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/natiqnabi/effigence)

## How it decides (reinforcement learning)

The controller is a tabular **Q-learning agent** (`rl_agent.py`): for every
heating / cooling / lighting load it chooses on/off within a fixed safety
envelope (empty room → off only; never heat a hot room), then learns from whether
you accept or undo the command — an override scores −10, an accepted command +1
plus an energy bonus, so comfort always wins and savings are the tie-breaker. It
warm-starts from common-sense rules, needs no pre-collected dataset, and converges
in a day or two per room. `python3 test_rl.py` proves it: against a hidden-preference
user the override rate falls ~8%→1% within 100 readings and it recovers the exact
comfort boundaries. `learning.py` still tracks occupancy patterns; `comfort.py` and
`occupancy_ql.py` are optional standalone learners with their own tests.

The blueprint (`render.yaml`) retrains the model during build and starts the app
in **demo mode** (`DEMO_MODE=1`): the brain generates realistic winter readings
for its registered rooms every 20 s, so the deployed app is alive with real
predictions — no hardware needed. Remove that env var to serve real devices.

> Free-tier notes: the instance sleeps when idle (first visit takes ~1 min to
> wake) and its disk is ephemeral — device edits and logs reset on restart.

## Run locally

```bash
pip install -r requirements.txt
python train_model.py        # -> effigence_model.pkl
python brain.py              # app on http://localhost:5000
python simulate_devices.py   # (second terminal) live readings, no hardware
```

`DEMO_MODE=1 python brain.py` self-feeds readings without the simulator.

## Repo map

| File | What it is |
|---|---|
| `brain.py` | Flask server: prediction, decision engine, learning, projections, the app + JSON API |
| `learning.py` | Occupancy patterns + override learning (stops repeating undone suggestions) |
| `train_model.py` | LR / RF / GBM comparison on combined household + institutional data, selected by **grouped** CV R² (see below) |
| `simulate_devices.py` | Registry-driven simulator for local demos |
| `templates/`, `static/` | The nine-screen app (server-rendered + Chart.js) |
| `knowledge_base.json` | Appliances, tariffs, peak hours, room preferences, tip templates |
| `device.ino` | ESP32 firmware for the physical switchboard |

## How the model is validated

The data is a **daily panel**: 12 entities (8 households, 4 institutional sites)
× 365 days. Rows from the same entity are not independent, and `base_load_kwh`
is constant per entity — so it doubles as an entity fingerprint.

A plain random split therefore leaks: ~364 of an entity's 365 days sit in train
while the rest sit in test, and a tree can score near-perfectly by recognising
the entity rather than learning any physics.

`train_model.py` uses **`GroupKFold` grouped by entity** — an entity is wholly
in train or wholly in test, never both. The leaked random-split score is still
printed, labelled as such, because the gap *is* the evidence:

| Split | R² |
|---|---|
| Random split (leaked, same entity both sides) | **0.98** |
| Grouped by entity (honest, unseen entity) | **0.29** pooled |

The pooled honest number is misleading in both directions, so the per-context
grouped CV is what we actually claim:

| Context | Entities | Grouped CV R² | MAPE |
|---|---|---|---|
| **Household** | 8 | **0.91** (± 0.04) | **6.6%** |
| Institutional | 4 | 0.09 (± 0.78) | 47.2% |

**What is defensible:** the model predicts a household it has never seen at
R² ≈ 0.91 / ~7% MAPE. That is the product claim, and it holds up.

**What is not:** held-out accuracy on institutional sites. With only 4 very
heterogeneous sites (labs at 26 kWh base load vs classrooms at 1.4), holding one
out leaves nothing comparable to learn from — hence R² ≈ 0.09 with a ±0.78 swing.
More sites are needed before any institutional generalisation claim is made.

## How the RL reward stays comfort-first

`rl_agent.py` learns from your overrides: −10 when you undo it, +1 when you
accept, plus a bonus for energy saved. The savings bonus is **capped**
(`MAX_SAVINGS_BONUS = 5.0`) so that the best possible accept (6.0) can never pay
for a single override (10.0) — for a load of *any* size.

Without the cap the bonus grew linearly with wattage, so a 4.5 kW geyser scored
`1 + 9.0 + 1.0 = 11.0` and a 20 kW load scored 42.0 — both beating the override
penalty, which would teach the agent that annoying you is worth it on big loads.
The invariant is now asserted at import, so the config cannot regress silently.
