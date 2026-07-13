import pandas as pd
import numpy as np
import pickle

from sklearn.model_selection import train_test_split, cross_val_score
from sklearn.linear_model import LinearRegression
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.metrics import mean_absolute_percentage_error, r2_score, mean_absolute_error

FEATURES = ["base_load_kwh", "hdd", "cdd", "daylight_loss", "supply_factor", "occupancy"]
TARGET = "actual_kwh"
HOUSEHOLD_FILE = "effigence_household_daily.csv"
INSTITUTIONAL_FILE = "effigence_institutional_daily.csv"

household = pd.read_csv(HOUSEHOLD_FILE)
household["context"] = "household"
institutional = pd.read_csv(INSTITUTIONAL_FILE)

df = pd.concat([household, institutional], ignore_index=True, sort=False)
print(f"household rows: {len(household)}, institutional rows: {len(institutional)}, combined: {len(df)}")

X, y = df[FEATURES], df[TARGET]
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
print(f"rows: {len(df)}, train: {len(X_train)}, test: {len(X_test)}")

models = {
    "Linear Regression": LinearRegression(),
    "Random Forest": RandomForestRegressor(n_estimators=200, max_depth=12, random_state=42, n_jobs=-1),
    "Gradient Boosting": GradientBoostingRegressor(n_estimators=300, max_depth=3, learning_rate=0.05, random_state=42),
}

scores = {}
for name, m in models.items():
    m.fit(X_train, y_train)
    pred = m.predict(X_test)
    scores[name] = {
        "MAPE": round(mean_absolute_percentage_error(y_test, pred) * 100, 2),
        "MAE": round(mean_absolute_error(y_test, pred), 2),
        "R2": round(r2_score(y_test, pred), 4),
        "CV_R2": round(cross_val_score(m, X, y, cv=5, scoring="r2").mean(), 4),
    }

results = pd.DataFrame(scores).T
print(results.to_string())

best_name = max(scores, key=lambda n: scores[n]["CV_R2"])
best_model = models[best_name]
print("best model:", best_name)

if hasattr(best_model, "feature_importances_"):
    imp = pd.Series(best_model.feature_importances_, index=FEATURES).sort_values(ascending=False)
    print((imp * 100).round(1))
else:
    print(dict(zip(FEATURES, best_model.coef_.round(3))))

bundle = {"model": best_model, "features": FEATURES, "model_name": best_name}
with open("effigence_model.pkl", "wb") as f:
    pickle.dump(bundle, f)

print("\nper-context MAPE with the chosen model, on the held-out test split:")
test_df = df.loc[X_test.index]
pred_all = best_model.predict(X_test)
for ctx in test_df["context"].unique():
    mask = (test_df["context"] == ctx).values
    if mask.sum() > 0:
        mape = mean_absolute_percentage_error(y_test[mask], pred_all[mask]) * 100
        print(f"  {ctx}: {round(mape, 2)}% MAPE, n={mask.sum()}")
