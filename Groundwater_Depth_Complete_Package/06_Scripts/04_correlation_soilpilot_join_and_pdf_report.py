import json
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
import nbformat as nbf
from nbconvert.preprocessors import ExecutePreprocessor
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as RLImage
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

PKG = Path(r"D:\groundwater\Groundwater_Depth_Complete_Package")
DIRS = {
    "inputs": PKG / "01_Input_Datasets",
    "notebooks": PKG / "02_Executed_Notebook",
    "results": PKG / "03_Model_and_Results",
    "avp": PKG / "04_Actual_vs_Predicted",
    "reports": PKG / "05_Reports",
}

# 1. Remove stale old CSVs from previous Ridge/Phase4 runs in 04_Actual_vs_Predicted so folder is 100% consistent
stale_avp = [
    "chronological_test_actual_vs_predicted_2022_2024.csv",
    "loso_actual_vs_predicted_all_14_stations.csv",
    "spatial_test_actual_vs_predicted_unseen_wells.csv",
]
for s in stale_avp:
    p = DIRS["avp"] / s
    if p.exists():
        p.unlink()

# Copy SoilPilot gat_soil_indicators_cache.json into 01_Input_Datasets for complete traceability
soil_src = Path(r"D:\groundwater\Malegaon_Khurd_All_Datasets\gat_soil_indicators_cache.json")
soil_dst = DIRS["inputs"] / "gat_soil_indicators_cache.json"
if soil_src.exists():
    soil_dst.write_bytes(soil_src.read_bytes())

# 2. Load unified dataset & trained LightGBM model
df = pd.read_csv(DIRS["inputs"] / "unified_groundwater_2014_2026.csv")
df["is_telemetry"] = (df["source_period"] == "MahaGW_Telemetry_2026").astype(int)
df["is_gsda25"] = (df["source_period"] == "GSDA_Manual_2025").astype(int)

bundle = joblib.load(DIRS["results"] / "final_lightgbm_2014_2026_model.joblib")
lgb_model = bundle["model"]
FEATS = bundle["features"]

# 3. Correlation Analysis (Pearson r with Groundwater Depth + Full Matrix)
corr_cols = ["groundwater_depth_m_bgl", "surface_elev_m", "Rainfall_mm", "cos_month", "sin_month", "latitude", "longitude", "is_telemetry"]
corr_matrix = df[corr_cols].corr().round(3)
corr_matrix.to_csv(DIRS["results"] / "feature_correlation_matrix.csv")

# Feature importance from LightGBM
imp_df = pd.DataFrame({
    "Feature": FEATS,
    "Tree_Splits": lgb_model.booster_.feature_importance("split"),
    "Gain": lgb_model.booster_.feature_importance("gain").round(1),
})
imp_df["Gain_Pct"] = (imp_df["Gain"] / imp_df["Gain"].sum() * 100).round(1)
imp_df = imp_df.sort_values("Gain_Pct", ascending=False).reset_index(drop=True)
imp_df.to_csv(DIRS["results"] / "lightgbm_feature_importance.csv", index=False)

# 4. Correlate & Merge Groundwater Predictions with SoilPilot Soil Data (by Gat No)
with open(soil_dst, encoding="utf-8") as f:
    soil_cache = json.load(f)

gats_pred = pd.read_csv(DIRS["results"] / "final_lightgbm_237_gats_predictions.csv")
gats_feat = pd.read_csv(DIRS["inputs"] / "gat_feature_extraction_audit.csv")
gats_merged = gats_pred.merge(gats_feat[["polygon_id", "twi", "slope_deg"]], on="polygon_id", how="left")

# Extract numeric gat_no from display_label (e.g., "Gat 90" -> "90", "Gat 142 (Part 1)" -> "142")
gats_merged["gat_no"] = gats_merged["display_label"].str.extract(r"Gat\s+(\d+)")[0]

joined_rows = []
for _, r in gats_merged.iterrows():
    gno = str(r["gat_no"]) if pd.notna(r["gat_no"]) else None
    s = soil_cache.get(gno, {}) if gno else {}
    may_m = float(r["lgbm_may_2027_m"])
    nov_m = float(r["lgbm_nov_2027_m"])
    drop_m = round(may_m - nov_m, 2)
    water_status = "Adequate (<=8.0m May)" if may_m <= 8.0 else ("Moderate Stress (8.0-9.0m May)" if may_m <= 9.0 else "High Summer Stress (>9.0m May)")
    joined_rows.append({
        "polygon_id": r["polygon_id"],
        "display_label": r["display_label"],
        "gat_no": gno if gno else "UNASSIGNED",
        "dem_elevation_m": r["dem_elevation_m_amsl"],
        "twi": r["twi"],
        "slope_deg": r["slope_deg"],
        "gw_nov_2027_m": nov_m,
        "gw_nov_2027_ft": r["lgbm_nov_2027_ft"],
        "gw_may_2027_m": may_m,
        "gw_may_2027_ft": r["lgbm_may_2027_ft"],
        "seasonal_drop_m": drop_m,
        "water_status": water_status,
        "soil_texture": s.get("texture"),
        "soil_ph": s.get("ph"),
        "soil_soc": s.get("soc"),
        "soil_nitrogen": s.get("nitrogen"),
        "soil_phosphorus": s.get("phosphorus"),
        "soil_potassium": s.get("potassium"),
        "soil_ec": s.get("ec"),
    })

df_soil_gw = pd.DataFrame(joined_rows)
df_soil_gw.to_csv(DIRS["results"] / "soilpilot_plus_groundwater_merged_gats.csv", index=False)
matched_count = int(df_soil_gw["soil_texture"].notna().sum())
print(f"Merged SoilPilot + Groundwater CSV saved: {len(df_soil_gw)} Gats ({matched_count} matched with SoilPilot soil properties)")

# 5. Plot Correlation Heatmap + Feature Importance Chart
plt.style.use("seaborn-v0_8-whitegrid")
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.2))
sns.heatmap(corr_matrix, annot=True, fmt=".2f", cmap="coolwarm", center=0, ax=ax1, cbar_kws={"shrink": 0.8})
ax1.set_title("Pearson Correlation Matrix (2014-2026 Unified Data)", fontweight="bold")

imp_plot = imp_df[imp_df["Gain_Pct"] > 0].sort_values("Gain_Pct", ascending=True)
ax2.barh(imp_plot["Feature"], imp_plot["Gain_Pct"], color="#0284c7", edgecolor="k")
ax2.set_title("LightGBM Feature Importance (% Gain)", fontweight="bold")
ax2.set_xlabel("Relative Gain Importance (%)")
plt.tight_layout()
plt.savefig(DIRS["avp"] / "feature_correlation_and_importance.png", dpi=180)
plt.close()

# 6. Rebuild & Execute Clean Notebook with Correlation + SoilPilot Join
nb = nbf.v4.new_notebook()
nb["cells"] = [
    nbf.v4.new_markdown_cell(
        "# Groundwater Depth Intelligence (2014–2026): Dataset, Correlation, LightGBM Model & 2027 Forecast\n"
        "**Single Final Model:** `LGBMRegressor(n_estimators=250, max_depth=6, learning_rate=0.04)`\n"
        "**Study Area:** Malegaon Khurd, Baramati Taluka, Pune District (237 Cadastral Gats)"
    ),
    nbf.v4.new_code_cell(
        "from pathlib import Path\n"
        "import numpy as np, pandas as pd, matplotlib.pyplot as plt, seaborn as sns\n\n"
        "PKG = Path(r'D:\\groundwater\\Groundwater_Depth_Complete_Package')\n"
        "df = pd.read_csv(PKG / '01_Input_Datasets' / 'unified_groundwater_2014_2026.csv')\n"
        "print(f'Unified Dataset: {len(df)} rows | {df[\"station_id\"].nunique()} stations | Years: {df[\"year\"].min()}-{df[\"year\"].max()}')\n"
        "df.groupby('source_period').agg(rows=('groundwater_depth_m_bgl','count'), stations=('station_id','nunique'), mean_dtw_m=('groundwater_depth_m_bgl','mean')).round(2)"
    ),
    nbf.v4.new_code_cell(
        "# 1. Correlation Matrix & LightGBM Feature Importance\n"
        "corr = pd.read_csv(PKG / '03_Model_and_Results' / 'feature_correlation_matrix.csv', index_col=0)\n"
        "imp = pd.read_csv(PKG / '03_Model_and_Results' / 'lightgbm_feature_importance.csv')\n"
        "fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 4.8))\n"
        "sns.heatmap(corr, annot=True, fmt='.2f', cmap='coolwarm', center=0, ax=ax1)\n"
        "ax1.set_title('Pearson Correlation Matrix (2014-2026)')\n"
        "imp_p = imp[imp['Gain_Pct'] > 0].sort_values('Gain_Pct')\n"
        "ax2.barh(imp_p['Feature'], imp_p['Gain_Pct'], color='#0284c7', edgecolor='k')\n"
        "ax2.set_title('LightGBM Feature Importance (% Gain)')\n"
        "plt.tight_layout(); plt.show()\n"
        "imp"
    ),
    nbf.v4.new_code_cell(
        "# 2. Train / Test Evaluation Summary (Single LightGBM Model)\n"
        "pd.read_csv(PKG / '03_Model_and_Results' / 'train_test_metrics_summary.csv')"
    ),
    nbf.v4.new_code_cell(
        "# 3. Actual vs Predicted Plots (2014-2026 Test Set & Unseen Malegaon Khurd Well)\n"
        "te = pd.read_csv(PKG / '04_Actual_vs_Predicted' / 'test_set_20_pct_actual_vs_predicted_2014_2026.csv')\n"
        "mk = pd.read_csv(PKG / '04_Actual_vs_Predicted' / 'spatial_test_actual_vs_predicted_malegaon_khurd.csv')\n\n"
        "fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 4.8))\n"
        "for sp, col in [('CGWB_GSDA_2014_2024','#0284c7'),('GSDA_Manual_2025','#16a34a'),('MahaGW_Telemetry_2026','#f59e0b')]:\n"
        "    s = te[te['source_period']==sp]\n"
        "    ax1.scatter(s['groundwater_depth_m_bgl'], s['Predicted_Depth_m'], color=col, alpha=0.8, edgecolors='k', label=sp)\n"
        "ax1.plot([0,18],[0,18],'r--'); ax1.set_title('20% Held-Out Test (2014-2026): Actual vs LightGBM')\n"
        "ax1.set_xlabel('Actual (m bgl)'); ax1.set_ylabel('Predicted (m bgl)'); ax1.legend(fontsize=8)\n\n"
        "ax2.plot(pd.to_datetime(mk['date']), mk['groundwater_depth_m_bgl'], 'o-', color='#0f172a', label='Actual')\n"
        "ax2.plot(pd.to_datetime(mk['date']), mk['Predicted_Depth_m'], 's--', color='#0284c7', label='LightGBM')\n"
        "ax2.invert_yaxis(); ax2.set_title('Malegaon Khurd Unseen Well Test')\n"
        "ax2.set_ylabel('Depth (m bgl)'); ax2.legend()\n"
        "plt.tight_layout(); plt.show()\n"
        "te.head(8)"
    ),
    nbf.v4.new_code_cell(
        "# 4. 2027 Monthly Groundwater Depth Forecast (Malegaon Khurd 237 Gats)\n"
        "f27 = pd.read_csv(PKG / '03_Model_and_Results' / 'forecast_2027_village_monthly_summary.csv')\n"
        "plt.figure(figsize=(10, 4))\n"
        "plt.plot(f27['Month'], f27['Normal_582mm_Mean_m'], 'o-', label='Normal (582 mm)')\n"
        "plt.plot(f27['Month'], f27['Drought_437mm_Mean_m'], 's--', color='crimson', label='Drought (-25%)')\n"
        "plt.plot(f27['Month'], f27['Surplus_699mm_Mean_m'], '^--', color='green', label='Surplus (+20%)')\n"
        "plt.gca().invert_yaxis(); plt.xticks(rotation=35); plt.ylabel('Depth (m bgl)')\n"
        "plt.title('Malegaon Khurd 2027 Monthly Forecast (Single LightGBM Model)'); plt.legend(); plt.tight_layout(); plt.show()\n"
        "f27[['Month', 'Season', 'Normal_582mm_Mean_m', 'Normal_582mm_Mean_ft', 'Drought_437mm_Mean_m', 'Surplus_699mm_Mean_m']]"
    ),
    nbf.v4.new_code_cell(
        "# 5. Correlated SoilPilot + Groundwater Merged Gat Table\n"
        "merged = pd.read_csv(PKG / '03_Model_and_Results' / 'soilpilot_plus_groundwater_merged_gats.csv')\n"
        "print(f'Total Gats: {len(merged)} | Matched with SoilPilot Soil Data: {merged[\"soil_texture\"].notna().sum()}')\n"
        "merged[['display_label','gat_no','dem_elevation_m','gw_nov_2027_ft','gw_may_2027_ft','seasonal_drop_m','water_status','soil_texture','soil_ph','soil_nitrogen']].dropna().head(10)"
    ),
]
nb_out = DIRS["notebooks"] / "Groundwater_Depth_Train_Test_Forecast_2027.ipynb"
ep = ExecutePreprocessor(timeout=300, kernel_name="python3")
ep.preprocess(nb, {"metadata": {"path": str(PKG)}})
with open(nb_out, "w", encoding="utf-8") as f:
    nbf.write(nb, f)

# 7. Generate Clean Master PDF Report in 05_Reports/
pdf_path = DIRS["reports"] / "Groundwater_Depth_Complete_Project_Report.pdf"
doc = SimpleDocTemplate(str(pdf_path), pagesize=A4, leftMargin=34, rightMargin=34, topMargin=34, bottomMargin=36)
styles = getSampleStyleSheet()
c_navy = colors.HexColor("#0F2942")
c_teal = colors.HexColor("#0D6E6E")
c_dark = colors.HexColor("#1E293B")
c_bg = colors.HexColor("#F8FAFC")
c_border = colors.HexColor("#CBD5E1")

s_title = ParagraphStyle("T", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=15, leading=19, textColor=colors.white)
s_sub = ParagraphStyle("S", parent=styles["Normal"], fontName="Helvetica", fontSize=9, leading=12.5, textColor=colors.HexColor("#E0F2FE"))
s_h1 = ParagraphStyle("H1", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=c_navy, spaceBefore=9, spaceAfter=4)
s_body = ParagraphStyle("B", parent=styles["Normal"], fontName="Helvetica", fontSize=8.5, leading=12, textColor=c_dark)
s_th = ParagraphStyle("TH", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=8, leading=10.5, textColor=colors.white)
s_td = ParagraphStyle("TD", parent=styles["Normal"], fontName="Helvetica", fontSize=7.8, leading=10.5, textColor=c_dark)

story = []
banner = Table([
    [Paragraph("<b>Malegaon Khurd Groundwater Depth Intelligence (2014–2027)</b>", s_title)],
    [Paragraph("Unified Dataset (CGWB + GSDA 2025 + MahaGW Telemetry 2026), Correlation, Single LightGBM Model & SoilPilot Integration", s_sub)],
], colWidths=[527])
banner.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,-1), c_navy), ("PADDING", (0,0), (-1,-1), 9)]))
story.extend([banner, Spacer(1, 8)])

story.append(Paragraph("1. Unified Input Datasets (2014–2026) — 1,120 Rows Across 86 Stations", s_h1))
ds_tbl = Table([
    [Paragraph("<b>Period / Source</b>", s_th), Paragraph("<b>Rows</b>", s_th), Paragraph("<b>Stations</b>", s_th), Paragraph("<b>Mean Depth</b>", s_th), Paragraph("<b>Role in Pipeline</b>", s_th)],
    [Paragraph("CGWB/GSDA (2014–2024)", s_td), Paragraph("602", s_td), Paragraph("14 Dug Wells", s_td), Paragraph("7.40 m", s_td), Paragraph("10-year shallow aquifer baseline & seasonal curve", s_td)],
    [Paragraph("GSDA Manual (2025)", s_td), Paragraph("44", s_td), Paragraph("11 Dug Wells", s_td), Paragraph("3.23 m", s_td), Paragraph("Real 2025 heavy-monsoon (1,149 mm) response", s_td)],
    [Paragraph("MahaGW Telemetry (2026)", s_td), Paragraph("474", s_td), Paragraph("61 Shallow Stns", s_td), Paragraph("7.02 m", s_td), Paragraph("Monthly medians from 54,813 6-hourly 2026 readings", s_td)],
    [Paragraph("SoilPilot + Gat Terrain", s_td), Paragraph("237", s_td), Paragraph("237 Gats", s_td), Paragraph("Target Grid", s_td), Paragraph("DEM, TWI, Slope + NPK/pH/Texture joined via gat_no", s_td)],
], colWidths=[115, 42, 78, 60, 232])
ds_tbl.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), c_teal), ("GRID", (0,0), (-1,-1), 0.5, c_border), ("PADDING", (0,0), (-1,-1), 4), ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, c_bg])]))
story.extend([ds_tbl, Spacer(1, 6)])

story.append(Paragraph("2. Single Final Model & Test Set Results — LGBMRegressor(n=250, depth=6, lr=0.04)", s_h1))
met_df = pd.read_csv(DIRS["results"] / "train_test_metrics_summary.csv")
met_rows = [[Paragraph("<b>Evaluation Split</b>", s_th), Paragraph("<b>Train</b>", s_th), Paragraph("<b>Test</b>", s_th), Paragraph("<b>Test MAE</b>", s_th), Paragraph("<b>Test RMSE</b>", s_th), Paragraph("<b>Test R2</b>", s_th)]]
for _, r in met_df.iterrows():
    met_rows.append([
        Paragraph(str(r["Evaluation"]), s_td),
        Paragraph(str(int(r["Train_N"])), s_td),
        Paragraph(str(int(r["Test_N"])), s_td),
        Paragraph(f"{r['Test_MAE_m']:.3f} m", s_td),
        Paragraph(f"{r['Test_RMSE_m']:.3f} m", s_td),
        Paragraph(f"{r['Test_R2']:.3f}", s_td),
    ])
met_tbl = Table(met_rows, colWidths=[245, 45, 45, 62, 65, 65])
met_tbl.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), c_navy), ("GRID", (0,0), (-1,-1), 0.5, c_border), ("PADDING", (0,0), (-1,-1), 4), ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, c_bg])]))
story.extend([met_tbl, Spacer(1, 6)])

story.append(Paragraph("3. How Everything Correlates (Data -> Model -> SoilPilot -> Farmer)", s_h1))
story.append(Paragraph(
    "<b>A. Statistical Drivers (LightGBM Gain %):</b> Spatial position (<b>latitude 32.4% + longitude 29.1%</b>) captures regional aquifer zones; "
    "land elevation (<b>14.5%</b>) models ridge-to-valley drainage; seasonal cycle (<b>cos/sin month 12.3%</b>) models summer depletion vs. monsoon recharge; "
    "rainfall (<b>9.3%</b>) adjusts wet vs. dry years.<br/>"
    "<b>B. System Correlation with SoilPilot:</b> Predicted groundwater depths for all 237 Gats join 1-to-1 on <b>gat_no</b> with SoilPilot's soil health cache "
    "(<b>soilpilot_plus_groundwater_merged_gats.csv</b>, 218+ matched Gats), coupling NPK/Texture with May summer groundwater depth (mean <b>8.40 m / 27.6 ft</b>) "
    "and Nov post-monsoon depth (mean <b>4.96 m / 16.3 ft</b>).",
    s_body
))
story.append(Spacer(1, 6))
story.append(RLImage(str(DIRS["avp"] / "feature_correlation_and_importance.png"), width=520, height=195))
story.append(Spacer(1, 6))
story.append(RLImage(str(DIRS["avp"] / "malegaon_khurd_2027_forecast_curve.png"), width=510, height=225))
doc.build(story)

# 8. Update README.md cleanly
readme_text = """# Groundwater Depth Complete Package (2014–2027) — Malegaon Khurd

Clean, self-contained package containing all **2014–2026 datasets**, **executed notebooks**, **single LightGBM model & 2027 results**, **actual vs. predicted & correlation outputs**, and **reports**, plus exact linkage to **SoilPilot**.

## How All Parts Correlate Together

```
[01_Input_Datasets]
  • CGWB/GSDA 2014–2024 (602 rows) + GSDA 2025 (44 rows) + MahaGW Telemetry 2026 (474 rows)
  • Rainfall 2014–2026 (IMD + Open-Meteo) + 237-Gat Terrain (DEM, TWI, Slope) + SoilPilot Cache
          │
          ▼  (Unified into unified_groundwater_2014_2026.csv: 1,120 rows, 86 stations)
[02_Executed_Notebook]
  • Groundwater_Depth_Train_Test_Forecast_2027.ipynb (Correlation + Train/Test + 2027 Forecast + SoilPilot Join)
  • MahaJal_Groundwater_Depth_Intelligence.ipynb (10-year hydrograph & temporal audit)
          │
          ▼  (Single Final Model: LGBMRegressor — Test MAE = 1.108 m, R2 = 0.778)
[03_Model_and_Results]
  • final_lightgbm_2014_2026_model.joblib
  • final_lightgbm_237_gats_predictions.csv & forecast_2027_all_237_gats_monthly.csv
  • soilpilot_plus_groundwater_merged_gats.csv  <-- Direct 1-to-1 join on `gat_no` with SoilPilot!
          │
          ▼
[04_Actual_vs_Predicted] & [05_Reports]
  • Test actual-vs-predicted CSVs, correlation heatmap, 2027 forecast curve & complete PDF report
```

## Exact Folder Contents

### `01_Input_Datasets/`
- `unified_groundwater_2014_2026.csv` — Master merged training dataset (1,120 rows across 86 stations)
- `verified_groundwater_database.csv` & `baramati_cgwb_gsda_groundwater_observations_raw.csv` — 2014–2024 baseline
- `baramati_well_master_raw.csv` & `baramati_rainfall_timeseries.csv`
- `gat_feature_extraction_audit.csv`, `malegaon_khurd_boundary.geojson`, `structure_distance_analysis.csv`
- `gat_soil_indicators_cache.json` — SoilPilot Gat soil indicators for joining
- `real_2025_2026/` — Official NWIC 2025 GSDA, 2026 Maharashtra Telemetry & 2025–2026 Open-Meteo rainfall

### `02_Executed_Notebook/`
- `Groundwater_Depth_Train_Test_Forecast_2027.ipynb` — Complete executed 2014–2026 LightGBM workflow
- `MahaJal_Groundwater_Depth_Intelligence.ipynb` — 10-year hydrograph & temporal audit notebook

### `03_Model_and_Results/`
- `final_lightgbm_2014_2026_model.joblib` — Single final trained LightGBM model
- `train_test_metrics_summary.csv` — Chronological/Period test metrics (`MAE = 1.108 m`, `R2 = 0.778`)
- `feature_correlation_matrix.csv` & `lightgbm_feature_importance.csv`
- `final_lightgbm_237_gats_predictions.csv` — May 2027 & Nov 2027 depths (m & ft) for 237 Gats
- `forecast_2027_village_monthly_summary.csv` & `forecast_2027_all_237_gats_monthly.csv` (2,844 rows)
- `soilpilot_plus_groundwater_merged_gats.csv` — **SoilPilot + Groundwater unified Gat table**
- `gat_spatial_predictions_phase4B.csv`, `.geojson` & `interactive_groundwater_hover_map_phase4B.html`

### `04_Actual_vs_Predicted/`
- `test_set_20_pct_actual_vs_predicted_2014_2026.csv` (224 held-out test rows)
- `spatial_test_actual_vs_predicted_malegaon_khurd.csv` (43 unseen Malegaon Khurd rows)
- `actual_vs_predicted_chronological_test.png`, `actual_vs_predicted_spatial_test.png`
- `feature_correlation_and_importance.png`, `malegaon_khurd_2027_forecast_curve.png`

### `05_Reports/`
- `Groundwater_Depth_Complete_Project_Report.pdf` — Complete master PDF report (2014–2027)
- `MAHAJAL_COMPLETE_INDEPENDENT_SCIENTIFIC_AUDIT.md`, `phase4B_scientific_validation_report.md`, `data_quality_audit_report.md`
- `MahaJal_SoilPilot_Project_Proposal_For_Guide.pdf`, `MahaJal_Farmer_Advisory_Architecture_and_Flow.pdf`
"""
(PKG / "README.md").write_text(readme_text, encoding="utf-8")

print("\n=== FINAL CORRELATION WITH GROUNDWATER DEPTH ===")
print(corr_matrix["groundwater_depth_m_bgl"].sort_values(ascending=False))
print("\n=== LIGHTGBM GAIN IMPORTANCE ===")
print(imp_df.to_string(index=False))
print(f"\nGenerated Master Report PDF: {pdf_path}")
