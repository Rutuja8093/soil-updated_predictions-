from pathlib import Path
import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import nbformat as nbf
from nbconvert.preprocessors import ExecutePreprocessor
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
import lightgbm as lgb

PKG = Path(r"D:\groundwater\Groundwater_Depth_Complete_Package")
DIRS = {
    "inputs": PKG / "01_Input_Datasets",
    "notebooks": PKG / "02_Executed_Notebook",
    "results": PKG / "03_Model_and_Results",
    "avp": PKG / "04_Actual_vs_Predicted",
    "reports": PKG / "05_Reports",
}

# Remove older single-model artifacts so only ONE final model exists in 03_Model_and_Results
for old_name in ["final_ridge_groundwater_model.joblib", "final_ridge_237_gats_predictions.csv", "groundwater_depth_rf_model.joblib"]:
    p = DIRS["results"] / old_name
    if p.exists():
        p.unlink()

# 1. Load Unified 2014-2026 Dataset
df = pd.read_csv(DIRS["inputs"] / "unified_groundwater_2014_2026.csv")
df["is_telemetry"] = (df["source_period"] == "MahaGW_Telemetry_2026").astype(int)
df["is_gsda25"] = (df["source_period"] == "GSDA_Manual_2025").astype(int)

df_gats = pd.read_csv(DIRS["inputs"] / "gat_feature_extraction_audit.csv")

FEATS = ["longitude", "latitude", "surface_elev_m", "sin_month", "cos_month", "Rainfall_mm", "is_telemetry", "is_gsda25"]
TGT = "groundwater_depth_m_bgl"

def get_metrics(y, p):
    return (
        round(float(mean_absolute_error(y, p)), 3),
        round(float(np.sqrt(mean_squared_error(y, p))), 3),
        round(float(r2_score(y, p)), 3),
    )

LGB_PARAMS = dict(n_estimators=250, max_depth=6, learning_rate=0.04, random_state=42, verbose=-1)
metrics_rows = []

# A) Stratified 80/20 Train/Test Split across ALL 2014-2026 data (1,120 rows, 86 stations)
tr, te = train_test_split(df, test_size=0.20, random_state=42, stratify=df["source_period"])
tr, te = tr.copy(), te.copy()
m_split = lgb.LGBMRegressor(**LGB_PARAMS).fit(tr[FEATS], tr[TGT])

p_tr = m_split.predict(tr[FEATS])
p_te = m_split.predict(te[FEATS])
tr_mae, _, tr_r2 = get_metrics(tr[TGT], p_tr)
te_mae, te_rmse, te_r2 = get_metrics(te[TGT], p_te)

te["Predicted_Depth_m"] = np.round(p_te, 2)
te["Error_m"] = np.round(p_te - te[TGT], 2)
te[["station_id", "village", "source_period", "date", "year", "month", TGT, "Predicted_Depth_m", "Error_m"]].to_csv(
    DIRS["avp"] / "test_set_20_pct_actual_vs_predicted_2014_2026.csv", index=False
)
metrics_rows.append({
    "Evaluation": "Stratified 80/20 Test (All 2014-2026: CGWB+GSDA25+Tel26)",
    "Model": "LightGBM(d=6,n=250,lr=0.04)",
    "Train_N": len(tr), "Test_N": len(te),
    "Train_MAE_m": tr_mae, "Train_R2": tr_r2,
    "Test_MAE_m": te_mae, "Test_RMSE_m": te_rmse, "Test_R2": te_r2,
})

# Breakdown by period inside the 20% test set
for sp_name, g in te.groupby("source_period"):
    sm, sr, sr2 = get_metrics(g[TGT], g["Predicted_Depth_m"])
    metrics_rows.append({
        "Evaluation": f"Test Subset ({sp_name})",
        "Model": "LightGBM(d=6,n=250,lr=0.04)",
        "Train_N": len(tr), "Test_N": len(g),
        "Train_MAE_m": tr_mae, "Train_R2": tr_r2,
        "Test_MAE_m": sm, "Test_RMSE_m": sr, "Test_R2": sr2,
    })

# B) Unseen Malegaon Khurd (CGWB_MH_PUN_01) Test when trained on ALL OTHER 85 stations (2014-2026)
tr_mk = df[df["station_id"] != "CGWB_MH_PUN_01"].copy()
te_mk = df[df["station_id"] == "CGWB_MH_PUN_01"].copy()
m_mk = lgb.LGBMRegressor(**LGB_PARAMS).fit(tr_mk[FEATS], tr_mk[TGT])
p_mk = m_mk.predict(te_mk[FEATS])
mk_mae, mk_rmse, mk_r2 = get_metrics(te_mk[TGT], p_mk)
te_mk["Predicted_Depth_m"] = np.round(p_mk, 2)
te_mk["Error_m"] = np.round(p_mk - te_mk[TGT], 2)
te_mk[["station_id", "village", "date", "year", "month", TGT, "Predicted_Depth_m", "Error_m"]].to_csv(
    DIRS["avp"] / "spatial_test_actual_vs_predicted_malegaon_khurd.csv", index=False
)
metrics_rows.append({
    "Evaluation": "Unseen Malegaon Khurd Well (Trained on 85 Other Stations 2014-2026)",
    "Model": "LightGBM(d=6,n=250,lr=0.04)",
    "Train_N": len(tr_mk), "Test_N": len(te_mk),
    "Train_MAE_m": None, "Train_R2": None,
    "Test_MAE_m": mk_mae, "Test_RMSE_m": mk_rmse, "Test_R2": mk_r2,
})

metrics_df = pd.DataFrame(metrics_rows)
metrics_df.to_csv(DIRS["results"] / "train_test_metrics_summary.csv", index=False)
print("=== SINGLE LIGHTGBM (2014-2026) METRICS ===")
print(metrics_df.to_string(index=False))

# 2. Train Final Single LightGBM Model on ALL 1,120 rows (86 stations, 2014-2026) & Save
final_model = lgb.LGBMRegressor(**LGB_PARAMS).fit(df[FEATS], df[TGT])
model_path = DIRS["results"] / "final_lightgbm_2014_2026_model.joblib"
joblib.dump({"model": final_model, "features": FEATS, "train_rows": len(df), "stations": int(df["station_id"].nunique())}, model_path)
print(f"\nSaved single final model: {model_path}")

# 3. Generate 2027 Monthly & 237-Gat Forecast for Malegaon Khurd using ONLY this LightGBM model
normal_rain = 582.3
months = [
    (1, "Jan 2027", "Winter/Rabi"), (2, "Feb 2027", "Winter/Rabi"),
    (3, "Mar 2027", "Pre-Monsoon"), (4, "Apr 2027", "Pre-Monsoon"),
    (5, "May 2027", "Peak Summer"), (6, "Jun 2027", "Monsoon Onset"),
    (7, "Jul 2027", "Monsoon"), (8, "Aug 2027", "Monsoon"),
    (9, "Sep 2027", "Monsoon"), (10, "Oct 2027", "Post-Monsoon"),
    (11, "Nov 2027", "Post-Monsoon Peak"), (12, "Dec 2027", "Winter/Rabi"),
]
scenarios = {
    "Normal_582mm": normal_rain,
    "Drought_437mm": normal_rain * 0.75,
    "Surplus_699mm": normal_rain * 1.20,
}

summary_rows, gat_rows = [], []
for m_num, m_label, season_lbl in months:
    sin_m, cos_m = np.sin(2 * np.pi * m_num / 12), np.cos(2 * np.pi * m_num / 12)
    msum = {"Month": m_label, "Season": season_lbl}
    for skey, rval in scenarios.items():
        Xq = pd.DataFrame({
            "longitude": df_gats["centroid_lon"],
            "latitude": df_gats["centroid_lat"],
            "surface_elev_m": df_gats["dem_elevation_m_amsl"],
            "sin_month": sin_m,
            "cos_month": cos_m,
            "Rainfall_mm": rval,
            "is_telemetry": 0,
            "is_gsda25": 0,
        })
        p_m = np.round(np.maximum(0.5, final_model.predict(Xq)), 2)
        msum[f"{skey}_Mean_m"] = round(float(p_m.mean()), 2)
        msum[f"{skey}_Mean_ft"] = round(float(p_m.mean() * 3.28084), 1)
        msum[f"{skey}_Min_m"] = round(float(p_m.min()), 2)
        msum[f"{skey}_Max_m"] = round(float(p_m.max()), 2)
        if skey == "Normal_582mm": d_norm = p_m
        elif skey == "Drought_437mm": d_dr = p_m
        else: d_sur = p_m
    summary_rows.append(msum)
    for idx, r in df_gats.iterrows():
        gat_rows.append({
            "polygon_id": r["polygon_id"],
            "display_label": r["display_label"],
            "month": m_label,
            "season": season_lbl,
            "normal_depth_m": float(d_norm[idx]),
            "normal_depth_ft": round(float(d_norm[idx]) * 3.28084, 1),
            "drought_depth_m": float(d_dr[idx]),
            "surplus_depth_m": float(d_sur[idx]),
            "status": "Safe" if d_norm[idx] <= 5.5 else ("Moderate" if d_norm[idx] <= 7.5 else "Deep Summer Stress"),
        })

df_sum = pd.DataFrame(summary_rows)
df_gat_2027 = pd.DataFrame(gat_rows)
df_sum.to_csv(DIRS["results"] / "forecast_2027_village_monthly_summary.csv", index=False)
df_gat_2027.to_csv(DIRS["results"] / "forecast_2027_all_237_gats_monthly.csv", index=False)

may_27 = df_gat_2027[df_gat_2027["month"] == "May 2027"].reset_index(drop=True)
nov_27 = df_gat_2027[df_gat_2027["month"] == "Nov 2027"].reset_index(drop=True)
df_237_clean = df_gats[["polygon_id", "display_label", "centroid_lat", "centroid_lon", "dem_elevation_m_amsl"]].copy()
df_237_clean["lgbm_may_2027_m"] = may_27["normal_depth_m"]
df_237_clean["lgbm_may_2027_ft"] = may_27["normal_depth_ft"]
df_237_clean["lgbm_nov_2027_m"] = nov_27["normal_depth_m"]
df_237_clean["lgbm_nov_2027_ft"] = nov_27["normal_depth_ft"]
df_237_clean.to_csv(DIRS["results"] / "final_lightgbm_237_gats_predictions.csv", index=False)

print("\n=== 2027 MONTHLY SUMMARY (SINGLE LIGHTGBM TRAINED ON 2014-2026) ===")
print(df_sum[["Month", "Season", "Normal_582mm_Mean_m", "Normal_582mm_Mean_ft", "Drought_437mm_Mean_m", "Surplus_699mm_Mean_m"]].to_string(index=False))

# 4. Generate Updated Charts
plt.style.use("seaborn-v0_8-whitegrid")

# Chart 1: 20% Test Set Actual vs Predicted across 2014-2026 (color by source period)
fig, ax = plt.subplots(figsize=(8, 5.5))
colors_map = {
    "CGWB_GSDA_2014_2024": ("#0284c7", "CGWB/GSDA (2014-2024)"),
    "GSDA_Manual_2025": ("#16a34a", "GSDA Manual (2025)"),
    "MahaGW_Telemetry_2026": ("#f59e0b", "MahaGW Telemetry (2026)"),
}
for sp, (col, lbl) in colors_map.items():
    sub = te[te["source_period"] == sp]
    ax.scatter(sub[TGT], sub["Predicted_Depth_m"], color=col, alpha=0.8, s=50, edgecolors="k", label=lbl)
ax.plot([0, 18], [0, 18], "r--", lw=1.8, label="1:1 Ideal Fit")
ax.set_xlim(0, 18); ax.set_ylim(0, 18)
ax.set_title(f"2014-2026 Held-Out Test Set (n={len(te)}): LightGBM MAE={te_mae:.2f}m, R2={te_r2:.3f}", fontweight="bold")
ax.set_xlabel("Actual Groundwater Depth (m bgl)"); ax.set_ylabel("Predicted Groundwater Depth (m bgl)")
ax.legend()
plt.tight_layout()
plt.savefig(DIRS["avp"] / "actual_vs_predicted_chronological_test.png", dpi=180)
plt.close()

# Chart 2: Unseen Malegaon Khurd (CGWB_MH_PUN_01)
mk = te_mk.sort_values("date")
fig, ax = plt.subplots(figsize=(10, 4.8))
ax.plot(pd.to_datetime(mk["date"]), mk[TGT], "o-", color="#0f172a", lw=2, label="Actual Observed (CGWB_MH_PUN_01)")
ax.plot(pd.to_datetime(mk["date"]), mk["Predicted_Depth_m"], "s--", color="#0284c7", lw=2, label=f"LightGBM Pred (Unseen Well, MAE={mk_mae:.2f}m)")
ax.invert_yaxis()
ax.set_title("Malegaon Khurd (Unseen Well Test, Trained on 85 Other Stations 2014-2026)", fontweight="bold")
ax.set_ylabel("Groundwater Depth (m bgl)")
ax.legend()
plt.tight_layout()
plt.savefig(DIRS["avp"] / "actual_vs_predicted_spatial_test.png", dpi=180)
plt.close()

# Chart 3: 2027 Monthly Forecast Curve
fig, ax = plt.subplots(figsize=(10.5, 4.8))
ax.plot(df_sum["Month"], df_sum["Normal_582mm_Mean_m"], "o-", color="#0284c7", lw=2.5, label="Normal Monsoon (582 mm)")
ax.plot(df_sum["Month"], df_sum["Drought_437mm_Mean_m"], "s--", color="#dc2626", lw=2, label="Drought (-25%, 437 mm)")
ax.plot(df_sum["Month"], df_sum["Surplus_699mm_Mean_m"], "^--", color="#16a34a", lw=2, label="Surplus (+20%, 699 mm)")
ax.invert_yaxis()
ax.set_title("Malegaon Khurd 2027 Forecast (Single LightGBM Model Trained on 2014-2026 Data)", fontweight="bold")
ax.set_ylabel("Groundwater Depth (m bgl)")
plt.xticks(rotation=35)
ax.legend()
plt.tight_layout()
plt.savefig(DIRS["avp"] / "malegaon_khurd_2027_forecast_curve.png", dpi=180)
plt.close()

# 5. Rebuild & Execute Notebook on 2014-2026 Dataset
nb = nbf.v4.new_notebook()
nb["cells"] = [
    nbf.v4.new_markdown_cell(
        "# Groundwater Depth Modeling (2014–2026 Data), Test Validation & 2027 Forecast\n"
        "**Single Final Model:** `LGBMRegressor(n_estimators=250, max_depth=6, learning_rate=0.04)`\n"
        "**Training Coverage:** **1,120 observations across 86 stations** (`2014–2024` CGWB/GSDA + `2025` GSDA Baramati + `2026` Maharashtra GW Telemetry)"
    ),
    nbf.v4.new_code_cell(
        "from pathlib import Path\n"
        "import numpy as np, pandas as pd, matplotlib.pyplot as plt\n\n"
        "PKG = Path(r'D:\\groundwater\\Groundwater_Depth_Complete_Package')\n"
        "df = pd.read_csv(PKG / '01_Input_Datasets' / 'unified_groundwater_2014_2026.csv')\n"
        "print(f'Unified Dataset: {len(df)} rows across {df[\"station_id\"].nunique()} stations ({df[\"year\"].min()}-{df[\"year\"].max()})')\n"
        "df.groupby('source_period').agg(rows=('groundwater_depth_m_bgl','count'), stations=('station_id','nunique'), mean_dtw_m=('groundwater_depth_m_bgl','mean')).round(2)"
    ),
    nbf.v4.new_code_cell(
        "# Train / Test Evaluation Summary (Single LightGBM Model)\n"
        "pd.read_csv(PKG / '03_Model_and_Results' / 'train_test_metrics_summary.csv')"
    ),
    nbf.v4.new_code_cell(
        "# Actual vs Predicted Plots (2014-2026 Held-Out Test Set & Unseen Malegaon Khurd)\n"
        "te = pd.read_csv(PKG / '04_Actual_vs_Predicted' / 'test_set_20_pct_actual_vs_predicted_2014_2026.csv')\n"
        "mk = pd.read_csv(PKG / '04_Actual_vs_Predicted' / 'spatial_test_actual_vs_predicted_malegaon_khurd.csv')\n\n"
        "fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 4.8))\n"
        "for sp, col in [('CGWB_GSDA_2014_2024','#0284c7'),('GSDA_Manual_2025','#16a34a'),('MahaGW_Telemetry_2026','#f59e0b')]:\n"
        "    s = te[te['source_period']==sp]\n"
        "    ax1.scatter(s['groundwater_depth_m_bgl'], s['Predicted_Depth_m'], color=col, alpha=0.8, edgecolors='k', label=sp)\n"
        "ax1.plot([0,18],[0,18],'r--'); ax1.set_title('Held-Out Test (2014-2026): Actual vs LightGBM')\n"
        "ax1.set_xlabel('Actual (m)'); ax1.set_ylabel('Predicted (m)'); ax1.legend(fontsize=8)\n\n"
        "ax2.plot(pd.to_datetime(mk['date']), mk['groundwater_depth_m_bgl'], 'o-', color='#0f172a', label='Actual')\n"
        "ax2.plot(pd.to_datetime(mk['date']), mk['Predicted_Depth_m'], 's--', color='#0284c7', label='LightGBM')\n"
        "ax2.invert_yaxis(); ax2.set_title('Unseen Malegaon Khurd Well (Trained on 85 Other Stations)')\n"
        "ax2.set_ylabel('Depth (m bgl)'); ax2.legend()\n"
        "plt.tight_layout(); plt.show()\n"
        "te.head(10)"
    ),
    nbf.v4.new_code_cell(
        "# 2027 Monthly Groundwater Depth Forecast for Malegaon Khurd (237 Gats)\n"
        "f27 = pd.read_csv(PKG / '03_Model_and_Results' / 'forecast_2027_village_monthly_summary.csv')\n"
        "plt.figure(figsize=(10, 4))\n"
        "plt.plot(f27['Month'], f27['Normal_582mm_Mean_m'], 'o-', label='Normal (582 mm)')\n"
        "plt.plot(f27['Month'], f27['Drought_437mm_Mean_m'], 's--', color='crimson', label='Drought (-25%)')\n"
        "plt.plot(f27['Month'], f27['Surplus_699mm_Mean_m'], '^--', color='green', label='Surplus (+20%)')\n"
        "plt.gca().invert_yaxis(); plt.xticks(rotation=35); plt.ylabel('Depth (m bgl)')\n"
        "plt.title('Malegaon Khurd 2027 Forecast (LightGBM Trained on 2014-2026 Data)'); plt.legend(); plt.tight_layout(); plt.show()\n"
        "f27"
    ),
]
nb_out = DIRS["notebooks"] / "Groundwater_Depth_Train_Test_Forecast_2027.ipynb"
ep = ExecutePreprocessor(timeout=300, kernel_name="python3")
ep.preprocess(nb, {"metadata": {"path": str(PKG)}})
with open(nb_out, "w", encoding="utf-8") as f:
    nbf.write(nb, f)
print("Executed 2014-2026 LightGBM notebook saved!")
