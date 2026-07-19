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
| `train_model.py` | LR / RF / GBM comparison on combined household + institutional data, best by CV R² |
| `simulate_devices.py` | Registry-driven simulator for local demos |
| `templates/`, `static/` | The nine-screen app (server-rendered + Chart.js) |
| `knowledge_base.json` | Appliances, tariffs, peak hours, room preferences, tip templates |
| `device.ino` | ESP32 firmware for the physical switchboard |
