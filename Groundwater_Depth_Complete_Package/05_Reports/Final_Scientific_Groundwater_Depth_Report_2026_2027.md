# Scientific Technical Report: Shallow Groundwater Depth Estimation & 2027 Seasonal Forecasting for Malegaon Khurd (237 Cadastral Gats)

**Study Area:** Malegaon Khurd, Baramati Taluka, Pune District, Maharashtra, India (`18.15°N, 74.50°E`)  
**Target Variable:** Depth to Water Table in the Shallow Unconfined Basalt Aquifer (`groundwater_depth_m_bgl`, meters below ground level)  
**Primary Model:** Single Standalone `LightGBM` Regressor (`LGBMRegressor(n_estimators=250, max_depth=6, learning_rate=0.04, random_state=42)`)  
**Training Span:** May 2014 – November 2026 (`1,120` observations across `86` shallow stations)  
**Inference Coverage:** `237` Cadastral Gat Parcels (`Dec 2026` current estimate & `Jan–Dec 2027` 12-month scenario forecast)

---

## 1. Scientific Method Assessment: Is This Method Scientifically Valid?

**Yes — with clearly defined scope and error bounds.** The pipeline follows established **hydrogeological data-driven modeling** (spatio-temporal machine learning applied to stratified unconfined aquifer observations), rather than ad-hoc interpolation or black-box curve fitting:

1. **Aquifer Stratification (Physical Consistency):** Deep piezometers (`CGWB_MH_PUN_02`, fractured/confined zone, ~6.39 m deeper hydraulic head) and deep telemetry stations (`median > 18.0 m`) are excluded from the shallow water-table dataset so distinct vertical aquifer compartments are never mixed.
2. **Coordinate Projection & Topographic Alignment:** Parcel elevation (`DEM_SRTM_30m.tif`), slope (`Slope_Horn_deg.tif`), and wetness index (`Topographic_Wetness_Index_TWI.tif`) are projected in **WGS 84 / UTM Zone 43N (`EPSG:32643`)** prior to parcel extraction (`gat_feature_extraction_audit.csv`).
3. **Cyclical Seasonality & Climate Coupling:** Calendar months are encoded orthogonally (`sin_month`, `cos_month`) to preserve December-to-January continuity alongside annual precipitation (`Rainfall_mm`).
4. **Out-of-Sample & Spatial Validation:** The model is evaluated both on a **Stratified 80/20 Train/Test split** (`896` train / `224` test) and on a **Strict Spatial Holdout** (predicting the unseen Malegaon Khurd core station `CGWB_MH_PUN_01` after training exclusively on the `85` external regional stations).

### Explicit Scientific Limitations & Assumptions
* **Empirical ML vs. Physical Flow PDE:** `LightGBM` learns empirical spatio-temporal relationships from location, elevation, seasonality, and annual rainfall. It does **not** solve 3D transient groundwater flow equations (Darcy's Law / MODFLOW) with measured hydraulic conductivity ($K$), specific yield ($S_y$), or metered borewell extraction rates.
* **Spatial Uncertainty at Unmonitored Parcels:** While regional fit is strong (`Test R² = 0.778`, `MAE = 1.108 m`), predicting an unseen station (`CGWB_MH_PUN_01`, `43` records) from external stations yields `MAE = 1.795 m` (`RMSE = 1.928 m`, `R² = 0.072`), reflecting micro-scale basalt fracture heterogeneity and unmeasured local pumping.
* **Rainfall Resolution & Telemetry Filtering:** Annual `Rainfall_mm` is paired with cyclical month features (`2026` covers Jan–Nov `576.5 mm`), and `2026` telemetry stations (`61` stations) rely on a depth-based shallow filter (`median <= 18.0 m`, `>= 5` months) where explicit well-construction logs are absent.
* **Application Layer Metadata:** In the SoilPilot backend (`backend/app/api/v1/groundwater.py`), depth forecasts (`Dec 2026`, `May 2027`, `Nov 2027`, `2027 monthly`) come from this `LightGBM 2014–2026` model, while auxiliary parcel intervals (`pi_95_*`), nearest-cluster distances, and `status_color` are carried from `gat_spatial_predictions_phase4B.csv`.

---

## 2. Multi-Source Datasets & Quality Control (`2014–2026`)

All cleaned observations are consolidated in `01_Input_Datasets/unified_groundwater_2014_2026.csv` (`1,120` rows × `13` columns, `0` missing values, spanning `2014-05-15` to `2026-11-15`):

| Source Period | Agency / Origin | Stations | Rows | Depth Range (Min – Max) | Mean Depth | Key Processing / QC Steps |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `CGWB_GSDA_2014_2024` | CGWB / GSDA Quarterly Network | 14 Dug Wells | 602 | `0.40 – 15.31 m` | `7.40 m` | Retained 14 unconfined dug wells from `645` raw rows; excluded `43` deep piezometer (`CGWB_MH_PUN_02`) rows |
| `GSDA_Manual_2025` | NWIC / GSDA Manual Quarterly (2025) | 11 Dug Wells | 44 | `0.40 – 9.20 m` | `3.23 m` | Filtered Baramati `Dug Well` (`Unconfined`) from `887` Pune rows; surface elevations fetched via Open-Meteo Elevation API |
| `MahaGW_Telemetry_2026` | NWIC / Maharashtra GW 6-Hourly Telemetry (2026) | 61 Shallow Stations | 474 | `0.21 – 19.42 m` | `7.02 m` | Filtered `54,813` Baramati readings from `84,331` Pune rows; kept `-100 < val < -0.1`, converted `dtw_m = -val`, took monthly medians, kept shallow (`median <= 18.0 m`, `>= 5` months) |
| **Combined Total** | **Multi-Agency Shallow Unconfined** | **86 Stations** | **1,120** | **`0.21 – 19.42 m`** | — | **Zero missing values (`nulls = 0`)** |

### Supporting Meteorological & Geospatial Datasets
* **Rainfall (`2014–2026`):** `baramati_rainfall_timeseries.csv` (`132` monthly rows, `2014-01` to `2024-12`, IMD Pune / CHIRPS Blended) + `baramati_rainfall_2025_2026_monthly.csv` (`23` monthly rows, `2025-01` to `2026-11`, Open-Meteo Archive at `18.1558°N, 74.5028°E`).
  * Annual totals mapped to training years (`mm`): `2014: 545.7`, `2015: 321.1`, `2016: 594.8`, `2017: 540.8`, `2018: 365.2`, `2019: 825.6`, `2020: 824.6`, `2021: 643.7`, `2022: 707.5`, `2023: 468.1`, `2024: 568.5`, `2025: 1149.3`, `2026 (Jan–Nov): 576.5`.
* **Cadastral Terrain (`237` Gats):** `gat_feature_extraction_audit.csv` (`237` rows × `18` cols) containing Gat centroids, UTM coordinates, `dem_elevation_m_amsl`, `twi`, `slope_deg`, `ndvi`, `ndmi`, and monitoring station distances.
* **Soil Integration:** `gat_soil_indicators_cache.json` joined on `gat_no` (`220` of `237` Gats matched in `soilpilot_plus_groundwater_merged_gats.csv`).

---

## 3. Feature Engineering & Model Architecture

### Input Features (`8` Features) & Empirical Importance
Each training observation and Gat inference query uses:

$$\mathbf{x} = \left[\text{longitude},\; \text{latitude},\; \text{surface\_elev\_m},\; \sin\left(\frac{2\pi \cdot \text{month}}{12}\right),\; \cos\left(\frac{2\pi \cdot \text{month}}{12}\right),\; \text{Rainfall\_mm},\; \text{is\_telemetry},\; \text{is\_gsda25}\right]$$

At parcel inference across the `237` Gats, `is_telemetry = 0` and `is_gsda25 = 0` to evaluate predictions on the unified shallow dug-well baseline.

| Feature | Pearson Correlation (`r`) with Depth | LightGBM Tree Splits | LightGBM Gain | Gain Share (%) |
| :--- | :---: | :---: | :---: | :---: |
| `latitude` | `+0.313` | 722 | 58,644.5 | **32.4%** |
| `longitude` | `-0.101` | 971 | 52,753.5 | **29.1%** |
| `surface_elev_m` | `+0.100` | 725 | 26,241.5 | **14.5%** |
| `Rainfall_mm` | `-0.244` | 401 | 16,816.6 | **9.3%** |
| `cos_month` | `-0.222` | 322 | 14,296.2 | **7.9%** |
| `sin_month` | `+0.179` | 258 | 7,879.5 | **4.4%** |
| `is_telemetry` | `-0.013` | 71 | 4,365.3 | **2.4%** |
| `is_gsda25` | — | 0 | 0.0 | **0.0%** |

*Hydrogeological check:* `Rainfall_mm` correlates negatively (`r = -0.244`) with depth to water table (higher rainfall $\rightarrow$ shallower groundwater), while spatial coordinates and elevation together account for `76.0%` of split gain, capturing regional hydrogeological gradients.

---

## 4. Model Validation & Error Metrics

Trained model artifact: `03_Model_and_Results/final_lightgbm_2014_2026_model.joblib`

| Evaluation Split | Train N | Test N | Train MAE (m) | Train R² | Test MAE (m) | Test RMSE (m) | Test R² |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Stratified 80/20 Test (All 2014–2026)** | 896 | 224 | 0.89 | 0.886 | **1.108** | **1.729** | **0.778** |
| └─ `CGWB_GSDA_2014_2024` subset | 896 | 120 | 0.89 | 0.886 | **0.632** | **0.906** | **0.918** |
| └─ `GSDA_Manual_2025` subset | 896 | 9 | 0.89 | 0.886 | **1.140** | **1.663** | **0.547** |
| └─ `MahaGW_Telemetry_2026` subset | 896 | 95 | 0.89 | 0.886 | **1.706** | **2.398** | **0.666** |
| **Unseen Malegaon Khurd Well (`CGWB_MH_PUN_01`)** | 1,077 | 43 | — | — | **1.795** | **1.928** | **0.072** |

---


### Per-Period Actual vs. Predicted Tolerance Summary (`20%` Held-Out Test, `n = 224`)

| Source Period | Test Rows | Mean Actual | Mean Predicted | Mean Bias | MAE | Within `±1.0 m` | Within `±1.5 m` | Within `±2.0 m` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `CGWB_GSDA_2014_2024` | 120 | 7.49 m | 7.43 m | -0.06 m | 0.632 m | 82.5% | 91.7% | 93.3% |
| `GSDA_Manual_2025` | 9 | 3.56 m | 3.73 m | +0.18 m | 1.140 m | 55.6% | 55.6% | 66.7% |
| `MahaGW_Telemetry_2026` | 95 | 7.11 m | 6.83 m | -0.28 m | 1.706 m | 42.1% | 60.0% | 69.5% |

### Sample Actual vs. Predicted Values Across 2014–2026 Test Set (`test_set_20_pct_actual_vs_predicted_2014_2026.csv`)

| Station ID | Village | Source Period | Date | Actual Depth (`m bgl`) | Predicted (`m bgl`) | Error (`Pred - Actual`) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| `CGWB_MH_PUN_04` | Baramati | `CGWB_GSDA_2014_2024` | 2018-05-15 | 8.26 | 7.32 | -0.94 |
| `CGWB_MH_PUN_12` | Dhumalwadi | `CGWB_GSDA_2014_2024` | 2018-11-15 | 8.59 | 8.65 | +0.06 |
| `CGWB_MH_PUN_03` | Malegaon Budruk | `CGWB_GSDA_2014_2024` | 2019-08-15 | 4.23 | 4.77 | +0.54 |
| `CGWB_MH_PUN_07` | Pandare | `CGWB_GSDA_2014_2024` | 2014-05-15 | 9.62 | 9.66 | +0.04 |
| `CGWB_MH_PUN_05` | Vadgaon Nimbalkar | `CGWB_GSDA_2014_2024` | 2022-05-15 | 5.16 | 4.99 | -0.17 |
| `CGWB_MH_PUN_03` | Malegaon Budruk | `CGWB_GSDA_2014_2024` | 2021-05-15 | 8.14 | 7.70 | -0.44 |
| `W180331074291101` | Sangavi | `GSDA_Manual_2025` | 2025-03-26 | 3.40 | 1.87 | -1.53 |
| `W181341074231101` | Loni Bhapkar | `GSDA_Manual_2025` | 2025-05-27 | 0.50 | 3.51 | +3.01 |
| `W181230074174501` | Jogwadi | `GSDA_Manual_2025` | 2025-02-03 | 5.20 | 2.40 | -2.80 |
| `W182010074231501` | Supe | `GSDA_Manual_2025` | 2025-09-25 | 4.10 | 4.09 | -0.01 |
| `TEL26_Bhilarwadi` | Bhilarwadi | `MahaGW_Telemetry_2026` | 2026-06-15 | 4.83 | 6.06 | +1.23 |
| `TEL26_Loni_Bhapkar` | Loni Bhapkar | `MahaGW_Telemetry_2026` | 2026-09-15 | 9.86 | 9.05 | -0.81 |
| `TEL26_Karanjepul` | Karanjepul | `MahaGW_Telemetry_2026` | 2026-08-15 | 7.21 | 5.11 | -2.10 |
| `TEL26_Khandobachiwadi` | Khandobachiwadi | `MahaGW_Telemetry_2026` | 2026-07-15 | 3.62 | 4.92 | +1.30 |
| `TEL26_Mawadi_Kade_Pathar` | Mawadi Kade Pathar | `MahaGW_Telemetry_2026` | 2026-10-15 | 4.75 | 3.46 | -1.29 |
| `TEL26_Naroli_2` | Naroli_2 | `MahaGW_Telemetry_2026` | 2026-07-15 | 3.68 | 6.56 | +2.88 |

### Unseen Malegaon Khurd Well (`CGWB_MH_PUN_01`) Sample Actual vs. Predicted (`spatial_test_actual_vs_predicted_malegaon_khurd.csv`)

| Date | Year | Month | Actual Depth (`m bgl`) | LightGBM Predicted (`m bgl`) | Error (`m`) |
| :---: | :---: | :---: | :---: | :---: | :---: |
| 2022-08-15 | 2022 | 8 | 4.57 | 3.78 | -0.79 |
| 2022-11-15 | 2022 | 11 | 2.97 | 1.46 | -1.51 |
| 2023-01-15 | 2023 | 1 | 4.40 | 4.35 | -0.05 |
| 2023-05-15 | 2023 | 5 | 9.36 | 6.94 | -2.42 |
| 2023-08-15 | 2023 | 8 | 6.65 | 5.04 | -1.61 |
| 2023-11-15 | 2023 | 11 | 5.33 | 3.63 | -1.70 |
| 2024-01-15 | 2024 | 1 | 7.19 | 4.64 | -2.55 |
| 2024-05-15 | 2024 | 5 | 8.82 | 6.43 | -2.39 |
| 2024-08-15 | 2024 | 8 | 6.00 | 4.22 | -1.78 |
| 2024-11-15 | 2024 | 11 | 3.95 | 3.09 | -0.86 |

---

## 5. Malegaon Khurd `237`-Gat Predictions (`Dec 2026` & `2027` Scenarios)

### A. Current Depth Estimate (`Nov–Dec 2026`, Actual 2026 Rainfall = `576.5 mm`)
* **Nov 2026:** Mean `4.96 m` (`16.3 ft`), Range `3.13 – 5.83 m` (`10.3 – 19.1 ft`)
* **Dec 2026:** Mean `5.99 m` (`19.6 ft`), Range `4.27 – 6.96 m` (`14.0 – 22.8 ft`)

### B. Full 2027 Village-Wide Monthly Forecast (`forecast_2027_village_monthly_summary.csv`)
Evaluated across three annual rainfall scenarios: **Normal (`582.3 mm`)**, **Drought (`437 mm`)**, and **Surplus (`699 mm`)**:

| Month | Season | Normal (`582.3 mm`) Mean (m / ft) | Normal Min – Max (m) | Drought (`437 mm`) Mean (m / ft) | Surplus (`699 mm`) Mean (m / ft) |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Jan 2027** | Winter/Rabi | 6.54 m (21.5 ft) | 4.96 – 7.47 | 6.20 m (20.4 ft) | 5.38 m (17.6 ft) |
| **Feb 2027** | Winter/Rabi | 6.62 m (21.7 ft) | 5.03 – 7.55 | 6.28 m (20.6 ft) | 5.35 m (17.6 ft) |
| **Mar 2027** | Pre-Monsoon | 6.86 m (22.5 ft) | 5.20 – 7.79 | 6.90 m (22.6 ft) | 5.81 m (19.1 ft) |
| **Apr 2027** | Pre-Monsoon | 7.01 m (23.0 ft) | 5.38 – 7.90 | 7.24 m (23.8 ft) | 5.95 m (19.5 ft) |
| **May 2027** | **Peak Summer** | **8.40 m (27.6 ft)** | 6.18 – 9.36 | **8.61 m (28.2 ft)** | **8.13 m (26.7 ft)** |
| **Jun 2027** | Monsoon Onset | 8.42 m (27.6 ft) | 6.17 – 9.44 | 8.60 m (28.2 ft) | 8.10 m (26.6 ft) |
| **Jul 2027** | Monsoon | 8.31 m (27.3 ft) | 6.08 – 9.40 | 8.57 m (28.1 ft) | 7.94 m (26.1 ft) |
| **Aug 2027** | Monsoon | 6.16 m (20.2 ft) | 4.29 – 7.17 | 6.64 m (21.8 ft) | 5.05 m (16.6 ft) |
| **Sep 2027** | Monsoon | 5.54 m (18.2 ft) | 3.74 – 6.52 | 6.09 m (20.0 ft) | 4.44 m (14.6 ft) |
| **Oct 2027** | Post-Monsoon | 5.29 m (17.3 ft) | 3.59 – 6.28 | 5.58 m (18.3 ft) | 3.29 m (10.8 ft) |
| **Nov 2027** | **Post-Monsoon Peak** | **4.96 m (16.3 ft)** | 3.13 – 5.83 | **5.48 m (18.0 ft)** | **2.99 m (9.8 ft)** |
| **Dec 2027** | Winter/Rabi | 5.99 m (19.6 ft) | 4.27 – 6.96 | 6.05 m (19.8 ft) | 4.51 m (14.8 ft) |

---

## 6. Key References & Data Provenance

### Official Hydrogeological & Meteorological Data Sources
1. **CGWB & GSDA Maharashtra (`2014–2024`):** Central Ground Water Board & Groundwater Surveys and Development Agency quarterly dug-well and piezometer monitoring network for Baramati Taluka, Pune District (`01_Input_Datasets/baramati_cgwb_gsda_groundwater_observations_raw.csv`, `verified_groundwater_database.csv`).
2. **NWIC / GSDA Maharashtra (`2025`):** National Water Informatics Centre manual quarterly groundwater level dataset (`ground_water_level_manual_quarterly_maharashtra_1970_2025.csv`), filtered for Pune/Baramati unconfined dug wells (`01_Input_Datasets/real_2025_2026/gsda_baramati_only_2025.csv`).
3. **NWIC / Maharashtra GW Telemetry (`2026`):** 6-hourly automated groundwater level telemetry (`gwl_tel_6_hourly_maharashtra_gw_mh_2026_2030.csv`), filtered for Baramati bounding box (`01_Input_Datasets/real_2025_2026/telemetry_baramati_area_2026.csv`).
4. **IMD Pune / CHIRPS Blended Rainfall (`2014–2024`):** Baramati IMD Observatory monthly rainfall time series (`01_Input_Datasets/baramati_rainfall_timeseries.csv`).
5. **Open-Meteo Archive & Elevation APIs (`2025–2026`):** Baramati monthly precipitation (`18.1558°N, 74.5028°E`, `01_Input_Datasets/real_2025_2026/baramati_rainfall_2025_2026_monthly.csv`) and GSDA 2025 well surface elevations.

### Methodological & Geospatial Standards
6. **Gradient Boosted Decision Trees (`LightGBM`):** Ke, G., Meng, Q., Finley, T., Wang, T., Chen, W., Ma, W., Ye, Q., & Liu, T.-Y. (2017). *LightGBM: A Highly Efficient Gradient Boosting Decision Tree*. Advances in Neural Information Processing Systems (NeurIPS).
7. **Digital Elevation & Terrain Derivatives:** NASA Shuttle Radar Topography Mission (SRTM) 30 m DEM (`DEM_SRTM_30m.tif`), Horn (1981) terrain slope algorithm (`Slope_Horn_deg.tif`), and Beven & Kirkby (1979) Topographic Wetness Index (`Topographic_Wetness_Index_TWI.tif`), projected to WGS 84 / UTM Zone 43N (`EPSG:32643`).

### Project Artifacts, Reproducible Code & Audit Reports
8. **Executed Modeling Notebook:** `02_Executed_Notebook/Groundwater_Depth_Train_Test_Forecast_2027.ipynb` and `02_Executed_Notebook/MahaJal_Groundwater_Depth_Intelligence.ipynb`.
9. **Model & Output Tables:** `03_Model_and_Results/final_lightgbm_2014_2026_model.joblib`, `train_test_metrics_summary.csv`, `current_dec_2026_237_gats_depth.csv`, `forecast_2027_all_237_gats_monthly.csv`, and `soilpilot_plus_groundwater_merged_gats.csv`.
10. **Prior Internal Validation & QC Audits:** `05_Reports/data_quality_audit_report.md`, `05_Reports/MAHAJAL_COMPLETE_INDEPENDENT_SCIENTIFIC_AUDIT.md`, and `05_Reports/phase4B_scientific_validation_report.md`.
