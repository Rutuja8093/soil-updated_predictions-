# Groundwater Depth Complete Package (2014–2027) — Malegaon Khurd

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

### `06_Scripts/`
- `01_fetch_official_2025_2026_data.py` — Streams official 2025 GSDA & 2026 Maharashtra GW Telemetry + 2025–2026 rainfall
- `02_merge_2014_2026_and_benchmark.py` — Merges 2014–2026 observations and benchmarks single models
- `03_train_single_lightgbm_and_forecast_2027.py` — Trains final `LGBMRegressor`, saves `.joblib`, evaluates Test set & 2027 forecast
- `04_correlation_soilpilot_join_and_pdf_report.py` — Computes correlation matrix, merges with SoilPilot (`gat_no`), generates PDF report

### Current Month Output Added to `03_Model_and_Results/`
- `current_dec_2026_237_gats_depth.csv` — Current Dec 2026 & Nov 2026 depths for all 237 Gats using real 2026 rainfall (`576.5 mm`)
