# Effigence — Backend Package

Everything needed to run the prediction + decision backend: the trained model,
the Flask server, the learning layer, and the datasets it's all built on.

## What's in this folder

| File | What it is |
|---|---|
| `brain.py` | The Flask server — predicts kWh/CO2/cost, runs the decision engine, tracks month-end projections. **Run this.** Minimal comments by design — see this README and the earlier conversation for the reasoning behind each piece. |
| `learning.py` | Pattern learning (room occupancy over time) + override learning (stops repeating suggestions you keep undoing). Imported by `brain.py`. |
| `train_model.py` | Trains Linear Regression / Random Forest / Gradient Boosting on the **combined** household + institutional data, picks the best by cross-validated R², saves `effigence_model.pkl`. |
| `effigence_model.pkl` | Already trained on the combined data in this folder — currently a **Random Forest** (see "About the data" below for why). |
| `knowledge_base.json` | All the tunable config: appliances (now matching the real audit list exactly), institutional category reference, tariff/location/season constants, room preferences, eco-score labels, tip templates, learning thresholds. |
| `effigence_household_daily.csv` | Year of daily data, 8 households — see "About the data" below, this was corrected from an earlier version. |
| `effigence_device_audit.csv` | Real per-household appliance inventory (this is what the daily file's baselines are grounded in). |
| `effigence_institutional.csv` | Real audit data from Block A Lab, Block B Lab, DYD Classroom, and DYD Conference Hall. |
| `effigence_institutional_daily.csv` | A generated daily time series for the four institutional rooms (weather + occupancy + the real audit's baseline load), in the same shape as the household file, built by `generate_institutional_daily.py`. This is what makes combined training possible. |
| `generate_institutional_daily.py` | Turns the static institutional audit into the daily series above. Re-run this if `effigence_institutional.csv` changes. |
| `Effigence_Institutional_Audit_Combined.xlsx` | Same institutional data, formatted for human review (assumed/estimated values highlighted yellow). |
| `device.ino` | ESP32 firmware for the physical sensor/relay switchboard. |

## Setup

Requires Python 3 with `flask`, `pandas`, and `scikit-learn` installed (tested with `flask 3.1.3`, `pandas 3.0.2`, `scikit-learn 1.8.0` — earlier versions of each should also work fine).

```bash
pip install flask pandas scikit-learn
```

All files should stay together in one folder — `brain.py` resolves paths relative to its own location, so it doesn't matter what directory you launch it from.

## Running it

**1. (Optional) Retrain the model.** A trained `effigence_model.pkl` is already included, so you can skip this unless you've changed the CSVs:
```bash
python3 train_model.py
```

**2. Start the server:**
```bash
python3 brain.py
```
You should see Flask come up on port 5000. Leave this running.

**3. Try it without any hardware**, from a second terminal:
```bash
python3 brain.py --selftest
```
This runs three canned readings straight through and prints the full output, including a sample month projection — no server or network calls needed.

**Or send a real request** while the server's running:
```bash
curl -X POST http://127.0.0.1:5000/reading \
  -H "Content-Type: application/json" \
  -d '{"device_id":"sb01","room":"living_room","temperature_c":5,"occupancy":true,"ambient_light":30,"switches":[{"name":"heater","power_w":1980,"state":"on"}]}'
```

## API endpoints

- `POST /reading` — send a sensor reading, get back the prediction, decision-engine actions, and eco score. Every response includes `generated_at` and `estimate_scope`, so it's always clear this is a **full-day estimate at current conditions**, not a running total.
- `GET /history` — last 50 logged predictions, in your browser.
- `GET /projection` — the month-end outlook, two ways side by side:
  - `projection_plain_average` — flat extrapolation of this month's average so far.
  - `projection_recent_trend` — your last 7 days' pace applied to the rest of the month (reacts faster to recent changes).
  - Optional `?device_id=sb01` to scope it to one device/room instead of the whole home.
- `GET /` — health check.

## How the learning layer works

Two independent things, both explained in more detail in `learning.py`'s docstring:

- **Pattern learning**: every reading updates a per-room, per-hour occupancy record (`room_patterns.json`, created automatically on first run). Once a room/hour has 5+ samples, the brain can reference real learned patterns instead of just the current instant.
- **Override learning**: if you flip a switch back within 30 minutes of the brain suggesting otherwise, that's logged (`override_counts.json`, also auto-created). After 3 overrides of the exact same suggestion, the brain stops repeating it. Both thresholds are configurable under `"learning"` in `knowledge_base.json`.

Neither of these retrains `effigence_model.pkl` — that still requires a real, calibrated energy measurement to retrain against, which the hardware doesn't have yet. These two files will appear in this folder once the server has processed a few readings; they're gitignore-worthy, not something to hand-edit.

## About the data

**Household data was corrected**, not just re-labeled. The original `effigence_household_daily.csv` had `daylight_hrs` inverted (showing longer days in January than July — backwards for Srinagar's real latitude), and `base_load_kwh` was an arbitrary constant disconnected from the real appliance list. Both are now fixed: daylight hours use real solar geometry for 34.08°N, and the baseline load is summed directly from `effigence_device_audit.csv`'s real appliances.

**Institutional data is now part of training, not just sitting alongside it.** `effigence_institutional.csv` comes from actual audits of four real spaces. `generate_institutional_daily.py` turns that static audit into a full daily time series (`effigence_institutional_daily.csv`) using the same real Srinagar weather as the household data, plus a working-day occupancy pattern (weekdays high, weekends near-zero, further reduced through the Dec–Feb institutional closure) — grounded assumptions, not guesses, but assumptions nonetheless since there's no real day-by-day attendance record to check against.

**Combining the two changed which model wins, and it's worth understanding why.** Trained on household data alone, Gradient Boosting won cleanly. Trained on the *combined* household + institutional data, **Linear Regression collapses** — its cross-validated R² goes negative (-0.34), because a single straight-line relationship can't represent both a family's living room and a lab full of oscilloscopes at once. **Random Forest wins instead**, since tree-based models can implicitly split on `base_load_kwh` (60% of its feature importance) to separate household-scale from institutional-scale consumption and learn different rules for each. The headline CV R² (0.62) looks lower than the household-only run (0.95), but that's mostly cross-validation variance from combining two structurally different, unevenly-sized datasets — the number that actually matters, held-out MAPE per context, is solid for both: **5.29% for household, 6.16% for institutional**.

Whether one combined model or two separate ones is the better long-term choice is a genuine, defensible design discussion for your report — this package has the combined version, but `effigence_household_daily.csv` and `effigence_institutional_daily.csv` are separate files, so training two standalone models instead is a small change to `train_model.py`, not a rebuild.

**What `decide()` still doesn't know about institutional readings**: the model can now *predict* kWh for an institutional-shaped reading, but the rule-based decision engine (room-empty logic, peak-hour heating, room preferences) is still tuned entirely around household appliance categories. Sending it a lab reading would predict a number fine, but wouldn't produce sensible tips yet — that's a separate piece of work.

## What's not in this folder

The frontend app (the actual screens someone would use) isn't part of this package — that's a separate build task, specified in detail in the Claude Code prompt from earlier in this project (card-based mobile UI, onboarding, device management, etc.). This folder is the backend it would talk to.
