import pandas as pd
import numpy as np

np.random.seed(7)

audit = pd.read_csv('effigence_institutional.csv')
LAT = 34.0837
EMISSION_FACTOR = 0.73
TARIFF = 6.0
HDD_BASE, CDD_BASE, DAYLIGHT_REF = 18, 24, 12

def day_length_hours(day_of_year, lat_deg=LAT):
    lat = np.radians(lat_deg)
    decl = np.radians(23.44) * np.sin(2*np.pi*(284+day_of_year)/365)
    cos_h = np.clip(-np.tan(lat)*np.tan(decl), -1, 1)
    return 24/np.pi * np.arccos(cos_h)

dates = pd.date_range("2025-01-01", "2025-12-31", freq="D")
day_of_year = np.arange(1, len(dates)+1)
daylight_hrs = day_length_hours(day_of_year)
daylight_loss = np.clip(12 - daylight_hrs, 0, None)

# reuse the real Srinagar temperature curve already embedded in the household file
household = pd.read_csv('effigence_household_daily.csv')
temp_by_doy = household[household.household=='H1'].sort_values('day_of_year')['avg_temp_c'].values
hdd = np.clip(HDD_BASE - temp_by_doy, 0, None)
cdd = np.clip(temp_by_doy - CDD_BASE, 0, None)

NON_WEATHER = {"instrument", "computer", "fabrication", "av", "infra"}

rows = []
for room, g in audit.groupby('room'):
    room_type = g['room_type'].iloc[0]
    heating = g[g.category == 'heating']
    cooling = g[g.category == 'cooling']
    lighting = g[g.category == 'lighting']
    baseline = g[~g['category'].isin(['heating', 'cooling', 'lighting'])]

    base_load = (baseline['watts']*baseline['quantity'] * (baseline['daily_hrs_winter']+baseline['daily_hrs_summer'])/2 / 1000).sum()
    heating_winter_kwh = (heating['watts']*heating['quantity']*heating['daily_hrs_winter']/1000).sum()
    cooling_summer_kwh = (cooling['watts']*cooling['quantity']*cooling['daily_hrs_summer']/1000).sum()
    lighting_avg_kwh = (lighting['watts']*lighting['quantity'] * (lighting['daily_hrs_winter']+lighting['daily_hrs_summer'])/2 / 1000).sum()

    weekday = pd.Series(dates).dt.weekday.values  # 0=Mon .. 6=Sun
    month = pd.Series(dates).dt.month.values
    is_weekend = weekday >= 5
    is_winter_closure = np.isin(month, [12, 1, 2])

    occupancy = np.where(is_weekend, np.random.normal(0.08, 0.04, len(dates)),
                          np.random.normal(0.88, 0.06, len(dates)))
    occupancy = np.where(is_winter_closure, occupancy * 0.35, occupancy)
    occupancy = np.clip(occupancy, 0.02, 0.98)

    supply_factor = np.clip(np.random.normal(0.906, 0.092, len(dates)), 0.70, 1.0)

    hdd_winter_ref = hdd[np.isin(month, [12, 1, 2])].mean()
    warmth = np.clip(temp_by_doy - 10, 0, None)
    warmth_summer_ref = warmth[np.isin(month, [6, 7, 8])].mean()

    heating_term = heating_winter_kwh * (hdd / hdd_winter_ref) if heating_winter_kwh > 0 else np.zeros(len(dates))
    cooling_term = cooling_summer_kwh * (warmth / warmth_summer_ref) if cooling_summer_kwh > 0 else np.zeros(len(dates))
    lighting_term = lighting_avg_kwh * (1 + daylight_loss/12)

    discretionary = occupancy * (base_load + lighting_term)
    noise = np.random.normal(1.0, 0.04, len(dates))
    actual = supply_factor * (discretionary + heating_term + cooling_term) * noise
    actual = np.clip(actual, 0.2, None)

    co2 = actual * EMISSION_FACTOR
    cost = actual * TARIFF

    for i in range(len(dates)):
        rows.append([room, room_type, day_of_year[i], month[i], dates[i].date().isoformat(),
                     round(temp_by_doy[i], 2), round(hdd[i], 2), round(cdd[i], 2),
                     round(daylight_hrs[i], 2), round(daylight_loss[i], 2),
                     round(supply_factor[i], 3), round(occupancy[i], 2),
                     round(base_load, 2), round(actual[i], 2), round(co2[i], 2), round(cost[i], 2)])

cols = ["entity","room_type","day_of_year","month","date","avg_temp_c","hdd","cdd",
        "daylight_hrs","daylight_loss","supply_factor","occupancy","base_load_kwh",
        "actual_kwh","co2_kg","cost_rs"]
out = pd.DataFrame(rows, columns=cols)
out.insert(0, "context", "institutional")
out.to_csv("effigence_institutional_daily.csv", index=False)
print(out.shape)
print(out.groupby('entity')['actual_kwh'].mean().round(2))
