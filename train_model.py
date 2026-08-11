"""Train the Effigence kWh model on combined household + institutional data.

IMPORTANT — why the splits are GROUPED
--------------------------------------
The data is a daily panel: 12 entities (8 households H1-H8, 4 institutional
sites), each with 365 daily rows. Two things follow from that shape:

  1. Rows from the same entity are NOT independent.
  2. `base_load_kwh` is constant per entity, so it acts as an entity fingerprint.

With a plain random split, ~364 of an entity's 365 days land in train while the
rest land in test. A tree can then recognise the entity from base_load_kwh and
recall its usual consumption, which scores near-perfectly (R2 ~0.99) without
having learnt any physics. The honest question is "how well does this predict a
home the model has never seen?", so every split here is grouped by entity:
an entity is wholly in train or wholly in test, never both.

The random-split score is still printed, clearly labelled as leaked, because the
gap between the two is the evidence that the grouping matters.
"""

import pandas as pd
import numpy as np
import pickle

from sklearn.model_selection import GroupKFold, cross_val_score, train_test_split
from sklearn.linear_model import LinearRegression
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.metrics import mean_absolute_percentage_error, r2_score, mean_absolute_error

FEATURES = ["base_load_kwh", "hdd", "cdd", "daylight_loss", "supply_factor", "occupancy"]
TARGET = "actual_kwh"
GROUP = "entity_id"          # one held-out unit = one household / one site
HOUSEHOLD_FILE = "effigence_household_daily.csv"
INSTITUTIONAL_FILE = "effigence_institutional_daily.csv"

household = pd.read_csv(HOUSEHOLD_FILE)
household["context"] = "household"
household[GROUP] = household["household"]

institutional = pd.read_csv(INSTITUTIONAL_FILE)
institutional[GROUP] = institutional["entity"]

df = pd.concat([household, institutional], ignore_index=True, sort=False)
print(f"household rows: {len(household)}, institutional rows: {len(institutional)}, combined: {len(df)}")
print(f"entities (CV groups): {df[GROUP].nunique()} -> {sorted(df[GROUP].unique())}")

X, y, groups = df[FEATURES], df[TARGET], df[GROUP]

# One fold per held-out entity group. 4 folds keeps 3 entities per test fold.
N_SPLITS = 4
cv = GroupKFold(n_splits=N_SPLITS)

models = {
    "Linear Regression": LinearRegression(),
    "Random Forest": RandomForestRegressor(n_estimators=200, max_depth=12, random_state=42, n_jobs=-1),
    "Gradient Boosting": GradientBoostingRegressor(n_estimators=300, max_depth=3, learning_rate=0.05, random_state=42),
}

# Leaked reference split (reported only to show the size of the illusion).
Xtr_leak, Xte_leak, ytr_leak, yte_leak = train_test_split(X, y, test_size=0.2, random_state=42)

scores = {}
for name, m in models.items():
    # Honest: grouped CV — every score is on entities the model never saw.
    cv_r2 = cross_val_score(m, X, y, groups=groups, cv=cv, scoring="r2")
    cv_mape = -cross_val_score(m, X, y, groups=groups, cv=cv,
                               scoring="neg_mean_absolute_percentage_error")
    cv_mae = -cross_val_score(m, X, y, groups=groups, cv=cv,
                              scoring="neg_mean_absolute_error")
    # Leaked: same-entity rows on both sides of the split.
    leaked_r2 = r2_score(yte_leak, m.fit(Xtr_leak, ytr_leak).predict(Xte_leak))
    scores[name] = {
        "GroupCV_R2": round(cv_r2.mean(), 4),
        "GroupCV_R2_std": round(cv_r2.std(), 4),
        "GroupCV_MAPE": round(cv_mape.mean() * 100, 2),
        "GroupCV_MAE": round(cv_mae.mean(), 2),
        "Leaked_R2": round(leaked_r2, 4),
    }

results = pd.DataFrame(scores).T
print("\nGroupCV_* = honest (held-out entities). Leaked_R2 = random split, for contrast.")
print(results.to_string())

# Select on the honest grouped score, never on the leaked one.
best_name = max(scores, key=lambda n: scores[n]["GroupCV_R2"])
print(f"\nbest model by grouped CV R2: {best_name}")
print(f"  honest R2 {scores[best_name]['GroupCV_R2']} "
      f"(+/- {scores[best_name]['GroupCV_R2_std']}) vs leaked {scores[best_name]['Leaked_R2']}")

# Per-entity generalisation: hold out each entity in turn, so a weak site shows up.
print("\nheld-out entity performance with the chosen model (trained without that entity):")
per_entity = []
for ent in sorted(df[GROUP].unique()):
    te = (groups == ent).values
    m = models[best_name].__class__(**models[best_name].get_params())
    m.fit(X[~te], y[~te])
    pred = m.predict(X[te])
    per_entity.append({
        "entity": ent,
        "context": df.loc[te, "context"].iloc[0],
        "R2": round(r2_score(y[te], pred), 3),
        "MAPE": round(mean_absolute_percentage_error(y[te], pred) * 100, 2),
        "MAE": round(mean_absolute_error(y[te], pred), 2),
        "n": int(te.sum()),
    })
per_entity_df = pd.DataFrame(per_entity)
print(per_entity_df.to_string(index=False))

print("\nper-context MAPE (averaged over held-out entities):")
for ctx, grp in per_entity_df.groupby("context"):
    print(f"  {ctx}: {round(grp['MAPE'].mean(), 2)}% MAPE across {len(grp)} entities")

# Grouped CV within each context separately. The pooled number above understates
# household accuracy and hides the institutional weakness, so report them apart.
print("\ngrouped CV within each context (this is what we actually claim):")
per_context = {}
for ctx, grp in df.groupby("context"):
    gX, gy, gg = grp[FEATURES], grp[TARGET], grp[GROUP]
    n_groups = gg.nunique()
    if n_groups < 2:
        continue
    ctx_cv = GroupKFold(n_splits=min(N_SPLITS, n_groups))
    m = models[best_name].__class__(**models[best_name].get_params())
    r2 = cross_val_score(m, gX, gy, groups=gg, cv=ctx_cv, scoring="r2")
    mape = -cross_val_score(m, gX, gy, groups=gg, cv=ctx_cv,
                            scoring="neg_mean_absolute_percentage_error")
    per_context[ctx] = {"r2": float(round(r2.mean(), 3)), "r2_std": float(round(r2.std(), 3)),
                        "mape": float(round(mape.mean() * 100, 2)), "n_entities": int(n_groups)}
    print(f"  {ctx:14s} R2={r2.mean():.3f} (+/- {r2.std():.3f})  "
          f"MAPE={mape.mean()*100:.1f}%  over {n_groups} entities")

if per_context.get("institutional", {}).get("r2_std", 0) > 0.4:
    print("\n  NOTE: institutional variance is high across only "
          f"{per_context['institutional']['n_entities']} very different sites "
          "(labs vs classrooms).\n  Held-out accuracy there is NOT yet a "
          "defensible claim - more sites are needed.\n  The household figure is "
          "the one that generalises.")

# Ship a model fitted on everything — the grouped scores above are the honest
# estimate of how it will do on a home it has not seen.
best_model = models[best_name].__class__(**models[best_name].get_params())
best_model.fit(X, y)

if hasattr(best_model, "feature_importances_"):
    imp = pd.Series(best_model.feature_importances_, index=FEATURES).sort_values(ascending=False)
    print("\nfeature importance (%):")
    print((imp * 100).round(1).to_string())
else:
    print("\ncoefficients:", dict(zip(FEATURES, best_model.coef_.round(3))))

bundle = {
    "model": best_model,
    "features": FEATURES,
    "model_name": best_name,
    "validation": {
        "scheme": f"GroupKFold(n_splits={N_SPLITS}) grouped by {GROUP}",
        "group_cv_r2": scores[best_name]["GroupCV_R2"],
        "group_cv_mape": scores[best_name]["GroupCV_MAPE"],
        "leaked_random_split_r2": scores[best_name]["Leaked_R2"],
        "per_context": per_context,
        "per_entity": per_entity,
    },
}
with open("effigence_model.pkl", "wb") as f:
    pickle.dump(bundle, f)
print("\nsaved effigence_model.pkl")
