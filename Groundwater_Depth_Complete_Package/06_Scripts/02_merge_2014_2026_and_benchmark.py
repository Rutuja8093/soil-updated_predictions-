import urllib.request
import json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import GroupKFold
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
import lightgbm as lgb

PKG = Path(r"D:\groundwater\Groundwater_Depth_Complete_Package")
INP = PKG / "01_Input_Datasets"
REAL2526 = INP / "real_2025_2026"

# 1. Unified Annual Rainfall (2014-2026)
rain_hist = pd.read_csv(INP / "baramati_rainfall_timeseries.csv")
rain_2526 = pd.read_csv(REAL2526 / "baramati_rainfall_2025_2026_monthly.csv")
ann_hist = rain_hist.groupby("Year", as_index=False)["Rainfall_mm"].sum()
ann_2526 = rain_2526.groupby("Year", as_index=False)["Rainfall_mm"].sum()
ann_rain = pd.concat([ann_hist, ann_2526], ignore_index=True).drop_duplicates("Year")
rain_map = dict(zip(ann_rain["Year"], ann_rain["Rainfall_mm"]))
print("Annual Rainfall Map (2014-2026):", {int(k): round(float(v), 1) for k, v in rain_map.items()})

# 2. Part A: 2014-2024 Historical Dug Wells (14 stations)
df_hist = pd.read_csv(INP / "verified_groundwater_database.csv")
df_hist = df_hist[df_hist["monitoring_station_type"] == "Dug Well"].copy()
df_hist["date"] = pd.to_datetime(df_hist["observation_date"])
df_hist["surface_elev_m"] = df_hist["groundwater_elevation_m_amsl"] + df_hist["groundwater_depth_m_bgl"]
df_hist["source_period"] = "CGWB_GSDA_2014_2024"
part_a = df_hist[["station_id", "village", "latitude", "longitude", "surface_elev_m", "date", "year", "groundwater_depth_m_bgl", "source_period"]].copy()
part_a["month"] = part_a["date"].dt.month

# 3. Part B: 2025 GSDA Baramati Dug Wells (11 stations)
gsda25 = pd.read_csv(REAL2526 / "gsda_baramati_only_2025.csv")
gsda_stns = gsda25[["Well ID", "Latitude ", "Longitude "]].drop_duplicates().reset_index(drop=True)
lats = ",".join(gsda_stns["Latitude "].astype(str))
lons = ",".join(gsda_stns["Longitude "].astype(str))
with urllib.request.urlopen(f"https://api.open-meteo.com/v1/elevation?latitude={lats}&longitude={lons}", timeout=15) as r:
    gsda_stns["surface_elev_m"] = json.loads(r.read().decode())["elevation"]
elev_map = dict(zip(gsda_stns["Well ID"], gsda_stns["surface_elev_m"]))

gsda25["date"] = pd.to_datetime(gsda25["Date of Monitoring"], dayfirst=True)
gsda25["year"] = gsda25["date"].dt.year
gsda25["month"] = gsda25["date"].dt.month
gsda25["surface_elev_m"] = gsda25["Well ID"].map(elev_map)
gsda25["groundwater_depth_m_bgl"] = pd.to_numeric(gsda25["Water Level, m bgl"], errors="coerce")
gsda25["source_period"] = "GSDA_Manual_2025"
part_b = gsda25.rename(columns={
    "Well ID": "station_id",
    "Village ": "village",
    "Latitude ": "latitude",
    "Longitude ": "longitude",
})[["station_id", "village", "latitude", "longitude", "surface_elev_m", "date", "year", "month", "groundwater_depth_m_bgl", "source_period"]].dropna()

# 4. Part C: 2026 Maharashtra GW Telemetry (Baramati Shallow Stations)
tel = pd.read_csv(REAL2526 / "telemetry_baramati_area_2026.csv")
tel["dt"] = pd.to_datetime(tel["Data Acquisition Time"], dayfirst=True, errors="coerce")
tel["val"] = pd.to_numeric(tel["Groundwater Level Telemetry 6 Hourly (meter)"], errors="coerce")
tel_valid = tel[(tel["val"] < -0.1) & (tel["val"] > -100) & tel["dt"].notna()].copy()
tel_valid["dtw_m"] = -tel_valid["val"]
tel_valid["year"] = tel_valid["dt"].dt.year
tel_valid["month"] = tel_valid["dt"].dt.month

# Monthly median per station
tel_monthly = tel_valid.groupby(["Station", "Latitude", "Longitude", "RL_MSL", "year", "month"], as_index=False)["dtw_m"].median()
stn_summary = tel_monthly.groupby("Station", as_index=False).agg(months=("month", "nunique"), med=("dtw_m", "median"))
valid_shallow_stns = stn_summary[(stn_summary["med"] <= 18.0) & (stn_summary["months"] >= 5)]["Station"]
tel_shallow = tel_monthly[tel_monthly["Station"].isin(valid_shallow_stns)].copy()
tel_shallow["station_id"] = "TEL26_" + tel_shallow["Station"].str.replace(" ", "_")
tel_shallow["village"] = tel_shallow["Station"]
tel_shallow["date"] = pd.to_datetime(tel_shallow["year"].astype(str) + "-" + tel_shallow["month"].astype(str).str.zfill(2) + "-15")
tel_shallow["source_period"] = "MahaGW_Telemetry_2026"
part_c = tel_shallow.rename(columns={
    "Latitude": "latitude",
    "Longitude": "longitude",
    "RL_MSL": "surface_elev_m",
    "dtw_m": "groundwater_depth_m_bgl",
})[["station_id", "village", "latitude", "longitude", "surface_elev_m", "date", "year", "month", "groundwater_depth_m_bgl", "source_period"]].copy()

# Combine all 2014-2026
df_all = pd.concat([part_a, part_b, part_c], ignore_index=True)
df_all["Rainfall_mm"] = df_all["year"].map(rain_map)
df_all["sin_month"] = np.sin(2 * np.pi * df_all["month"] / 12)
df_all["cos_month"] = np.cos(2 * np.pi * df_all["month"] / 12)
df_all["groundwater_depth_m_bgl"] = df_all["groundwater_depth_m_bgl"].round(2)
df_all = df_all.dropna(subset=["latitude", "longitude", "surface_elev_m", "Rainfall_mm", "groundwater_depth_m_bgl"]).reset_index(drop=True)

unified_path = INP / "unified_groundwater_2014_2026.csv"
df_all.to_csv(unified_path, index=False)
print(f"\nSaved unified 2014-2026 dataset: {unified_path}")
print(df_all.groupby("source_period").agg(rows=("groundwater_depth_m_bgl", "count"), stations=("station_id", "nunique"), mean_dtw=("groundwater_depth_m_bgl", "mean")).round(2))

# 5. Benchmark Single Models on Unified 2014-2026 Data
FEATS = ["longitude", "latitude", "surface_elev_m", "sin_month", "cos_month", "Rainfall_mm"]
TGT = "groundwater_depth_m_bgl"

def score(y, p):
    return round(float(mean_absolute_error(y, p)), 3), round(float(np.sqrt(mean_squared_error(y, p))), 3), round(float(r2_score(y, p)), 3)

factory = lambda: {
    "Ridge(alpha=10.0)": Ridge(alpha=10.0),
    "RandomForest(d=6,n=200)": RandomForestRegressor(n_estimators=200, max_depth=6, random_state=42),
    "LightGBM(d=4,n=150)": lgb.LGBMRegressor(n_estimators=150, max_depth=4, learning_rate=0.05, random_state=42, verbose=-1),
}

# Split A: Chronological (2014-2024 -> Real 2025-2026)
tr_c = df_all[df_all["year"] <= 2024]
te_c = df_all[df_all["year"] >= 2025]
print(f"\n=== SPLIT A: CHRONOLOGICAL (Train 2014-2024: {len(tr_c)} rows -> Test Real 2025-2026: {len(te_c)} rows) ===")
for name, m in factory().items():
    m.fit(tr_c[FEATS], tr_c[TGT])
    tr_m = score(tr_c[TGT], m.predict(tr_c[FEATS]))
    te_m = score(te_c[TGT], m.predict(te_c[FEATS]))
    print(f"  {name:24s} | Train MAE={tr_m[0]:.3f} (R2={tr_m[2]:.3f}) | Test 2025-26 MAE={te_m[0]:.3f}, RMSE={te_m[1]:.3f}, R2={te_m[2]:.3f}")

# Split B: 10-Fold GroupKFold by Station across ALL 86 stations
gkf = GroupKFold(n_splits=10)
print(f"\n=== SPLIT B: 10-FOLD STATION-GROUPED SPATIAL CV (ALL {df_all['station_id'].nunique()} STATIONS, {len(df_all)} ROWS) ===")
for name, _ in factory().items():
    y_t, y_p = [], []
    for tr_idx, te_idx in gkf.split(df_all[FEATS], df_all[TGT], groups=df_all["station_id"]):
        m = factory()[name]
        m.fit(df_all.iloc[tr_idx][FEATS], df_all.iloc[tr_idx][TGT])
        y_p.extend(m.predict(df_all.iloc[te_idx][FEATS]))
        y_t.extend(df_all.iloc[te_idx][TGT])
    mae, rmse, r2 = score(y_t, y_p)
    print(f"  {name:24s} | Spatial CV MAE={mae:.3f}, RMSE={rmse:.3f}, R2={r2:.3f}")

# Split C: Unseen Malegaon Khurd (CGWB_MH_PUN_01) evaluated from ALL OTHER stations (2014-2026)
tr_mk = df_all[df_all["station_id"] != "CGWB_MH_PUN_01"]
te_mk = df_all[df_all["station_id"] == "CGWB_MH_PUN_01"]
print(f"\n=== SPLIT C: MALEGAON KHURD (CGWB_MH_PUN_01, n={len(te_mk)}) UNSEEN TEST (TRAINED ON ALL OTHER 2014-2026 STATIONS) ===")
for name, m in factory().items():
    m.fit(tr_mk[FEATS], tr_mk[TGT])
    mae, rmse, r2 = score(te_mk[TGT], m.predict(te_mk[FEATS]))
    print(f"  {name:24s} | Malegaon Khurd Test MAE={mae:.3f}, RMSE={rmse:.3f}, R2={r2:.3f}")
