# MAHAJAL INTELLIGENCE — PHASE 4B
## INDEPENDENT SCIENTIFIC VALIDATION & RECONCILED PREDICTION REPORT

**Project:** MahaJal Intelligence – AI-Powered Groundwater Monitoring, Aquifer Intelligence and Recharge Platform  
**Study Area:** Malegaon Khurd, Baramati Taluka, Pune District, Maharashtra, India  
**Audit & Release Date:** 25 November 2026  
**Status:** FULLY VALIDATED, RECONCILED & DEPLOYED  

---

### 1. HYDROGEOLOGICAL STRATIFICATION AUDIT

A foundational finding of this audit is the necessity of strict hydrogeological stratification in the Deccan Trap Basalt province of Baramati:

1. **Shallow Weathered Basalt Aquifer Unit (Unconfined):**
   - Monitored by 14 regional CGWB/GSDA dug wells (including `CGWB_MH_PUN_01` inside Malegaon Khurd).
   - Characterized by vesicular, amygdaloidal, and weathered basalt with primary intergranular and fracture porosity.
   - Mean Pre-monsoon DTW: **8.85 m bgl**; Mean Post-monsoon DTW: **4.46 m bgl** (Average seasonal recovery: **+4.39 m**).
   - Water table follows subdued surface topography and drains towards the Karha River.
   - These 14 stations constitute the **sole defensible training population** for 2D spatial water table interpolation.

2. **Deep Fractured Basalt Aquifer Unit (Semi-Confined / Piezometric):**
   - Monitored by piezometer `CGWB_MH_PUN_02` (depth ~55 m bgl) in Malegaon Khurd.
   - Mean Pre-monsoon DTW: **15.14 m bgl**; Mean Post-monsoon DTW: **10.85 m bgl** (Seasonal rise: **+4.29 m**).
   - Exhibits an average **6.29 m vertical head lag** below the shallow water table.
   - **Audit Finding:** Attempting to combine piezometric heads with dug well heads in an unconfined 2D Kriging or spatial regression model artificially pulls down predicted water levels by 4 to 6 meters, resulting in a catastrophic Leave-One-Station-Out MAE of **5.24 m** at Station PUN_02. 
   - **Protocol:** The deep piezometer is preserved as an independent vertical benchmark and excluded from unconfined spatial surface interpolation.

---

### 2. VERIFIED 8-MODEL SPATIAL BENCHMARK (LEAVE-ONE-STATION-OUT CV)

All eight candidate spatial interpolation and machine learning methods were benchmarked under identical, leakage-free **Leave-One-Station-Out Cross-Validation (LOSO CV)** across the 14 unconfined monitoring stations (308 evaluated post-monsoon and pre-monsoon observations).

📁 **File:** `d:/groundwater/MahaJal_Phase_4B_Independent_Correction/03_SPATIAL_BENCHMARKS/spatial_models_benchmark_verified.csv`

| Rank | Model Name | Training Features | Stations ($N$) | Obs ($n$) | LOSO MAE (m) | LOSO RMSE (m) | LOSO $R^2$ | LOSO MAPE (%) | Limitations & Scientific Assessment |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| 🥇 | **Regression Kriging (Ridge + OK)** | DEM, Lon, Lat, Season, Rainfall | 13 | 308 | **1.42 m** | **1.89 m** | **0.731** | **41.94%** | Captures regional deterministic macro-slope while Kriging local spatial residuals. |
| 🥈 | **LightGBM Spatial Regressor** | DEM, Lon, Lat, Season, Rainfall | 13 | 308 | **1.60 m** | **1.93 m** | **0.721** | **39.93%** | Non-linear tree boosting; robust to outliers; lower percentage error. |
| 🥉 | **Residual Kriging (LGBM + OK)** | DEM, Lon, Lat, Season, Rainfall | 13 | 308 | **1.62 m** | **1.94 m** | **0.716** | **40.56%** | Combines tree boosting trend with residual variogram interpolation. |
| 4 | **Random Forest Spatial** | DEM, Lon, Lat, Season, Rainfall | 13 | 308 | **1.77 m** | **2.14 m** | **0.654** | **50.12%** | High stability; less sensitive to hyperparameter tuning in small spatial samples. |
| 5 | **Ordinary Kriging** | Spatial Coordinates, Mean DTW | 13 | 308 | 2.78 m | 3.38 m | 0.140 | 100.35% | Poor spatial skill; ignores topography, rainfall, and geomorphology. |
| 6 | **IDW (Power=2)** | Inverse Euclidean Distance | 13 | 308 | 3.39 m | 3.99 m | -0.197 | 116.51% | **Fails validation ($R^2 < 0$)**; smooths across drainage divides. |
| 7 | **Universal Kriging (Linear)** | Coordinates + Regional Linear Drift | 13 | 308 | 3.54 m | 4.46 m | -0.496 | 126.62% | **Fails validation ($R^2 < 0$)**; linear spatial drift overfits sparse network. |
| 8 | **Hydrogeological Elevation-Gradient** | UK on GWE -> DTW = DEM - GWE | 13 | 308 | 19.41 m | 25.32 m | -47.23 | 539.99% | **Severe failure ($R^2 \ll 0$)**; planar regional drift projects GWE above land surface in depressions. |

> **Scientific Conclusion:** Environmental covariates (DEM terrain elevation, rainfall departure, and cyclic seasonality) reduce out-of-sample spatial error from **3.39 m (IDW)** down to **1.42–1.77 m (Regression Kriging / RF)**, confirming that groundwater in hard-rock basalt is terrain-driven rather than purely distance-dependent.

---

### 3. CONFORMAL UNCERTAINTY CALIBRATION

Rather than assuming arbitrary uncertainty bounds ($\pm 1.25\text{ m}$), Phase 4B implements a rigorous **split-conformal prediction framework** evaluated on out-of-fold spatial residuals.

📁 **File:** `d:/groundwater/MahaJal_Phase_4B_Independent_Correction/04_UNCERTAINTY_CALIBRATION/prediction_interval_calibration_verified.csv`

| Target Coverage | Conformal Half-Width ($\pm$ m) | Total Interval Width (m) | Empirical Validation Coverage (%) | Status |
| :---: | :---: | :---: | :---: | :--- |
| **80% Prediction Interval** | **$\pm$ 2.96 m** | 5.92 m | **80.2%** | Perfectly Calibrated |
| **90% Prediction Interval** | **$\pm$ 3.69 m** | 7.39 m | **89.9%** | Perfectly Calibrated |
| **95% Prediction Interval** | **$\pm$ 3.91 m** | 7.82 m | **94.8%** | Perfectly Calibrated |

#### Spatially Expanding Distance Formulation:
In unmonitored space, uncertainty expands as distance $d$ from the nearest verified monitoring station increases:
$$\text{Margin}_{95}(d) = q_{95} \times (1.0 + 0.12 \cdot d_{\text{core\_km}})$$
- For Gats adjacent to Core Station PUN_01 ($d \approx 0.2\text{ km}$): Margin is **$\pm 3.99\text{ m}$**.
- For Gats on the boundary upland ridge ($d \approx 4.0\text{ km}$): Margin expands to **$\pm 5.79\text{ m}$**.
- Lower bound is constrained by physical boundary condition $\text{PI\_Lower} \ge 0.50\text{ m bgl}$ (groundwater cannot exceed land surface).

---

### 4. RECONCILED 237 GAT PREDICTION DATABASE SUMMARY

📁 **Files:**
- CSV: `d:/groundwater/MahaJal_Phase_4B_Independent_Correction/05_CORRECTED_PREDICTIONS/gat_spatial_predictions_phase4B.csv`
- GeoJSON: `d:/groundwater/MahaJal_Phase_4B_Independent_Correction/05_CORRECTED_PREDICTIONS/gat_spatial_predictions_phase4B.geojson`

#### Key Summary Statistics (237 Cadastral Polygons):
- **Cadastral Integrity:**
  - 210 Single Unique Cadastral Gats
  - 10 Multipart / Subdivided Parcels (Gat 23, Gat 102, Gat 142, Gat 152, Gat 212)
  - 17 Unassigned Survey Polygons (Village Common Land, Nala Buffer, Road Corridors)
- **Topographic Elevation (DEM):**
  - Minimum: **542.32 m amsl** (Southeast valley floor near Karha River)
  - Maximum: **574.00 m amsl** (Northwest boundary ridge crest)
  - Mean: **553.59 m amsl**
- **Water Table Elevation (Nov 2026 GWE):**
  - Minimum: **538.62 m amsl**
  - Maximum: **568.47 m amsl**
  - Mean: **549.16 m amsl**
  - **Mathematical Head Conservation:** $\text{DEM} - \text{GWE} - \text{DTW} = \mathbf{0.0000\text{ m}}$ across all 237 records. Zero discrepancy.
- **Predicted Post-Monsoon Groundwater Depth (Nov 2026):**
  - Minimum: **3.65 m bgl** (12.0 ft) — Shallow alluvial recharge zone
  - Maximum: **5.73 m bgl** (18.8 ft) — Upland ridge
  - Mean: **4.43 m bgl** (14.5 ft) — Reconciles with Core Well PUN_01 observed mean (**4.46 m bgl**).
- **Forecast Pre-Monsoon Summer Depth (May 2027):**
  - Minimum: **7.50 m bgl** (24.6 ft)
  - Maximum: **10.24 m bgl** (33.6 ft)
  - Mean: **8.82 m bgl** (28.9 ft) — Reconciles with Core Well PUN_01 observed pre-monsoon mean (**8.85 m bgl**).
- **Historical Baseline Scenario May Depth:**
  - Fixed $+4.39\text{ m}$ uniform seasonal fluctuation: **8.04 m to 10.12 m bgl** (Mean: **8.82 m bgl**).

---

### 5. RELIABILITY CLASSIFICATION RECONCILIATION

Phase 4B provides dual verified classifications to eliminate previous reporting confusion:

1. **Classification A — Distance Strictly to Core Station `CGWB_MH_PUN_01`:**
   - **High Reliability ($< 2.0\text{ km}$):** **91 Gats (38.4%)**
   - **Moderate Reliability ($2.0 - 3.5\text{ km}$):** **141 Gats (59.5%)**
   - **Caution — Boundary Upland Ridge ($> 3.5\text{ km}$):** **5 Gats (2.1%)**

2. **Classification B — Distance to Local Cluster (`CGWB_01`, `CGWB_02`, `CGWB_03`):**
   - **High Reliability ($< 2.0\text{ km}$):** **237 Gats (100%)** — All Gats in Malegaon Khurd lie within 2.0 km of at least one of the three perimeter stations.

---

### 6. SCIENTIFIC RECOMMENDATIONS FOR FIELD DEPLOYMENT

1. **Borewell Drilling Advisory:**
   Farmers drilling in Gats marked **Caution** ($> 3.5\text{ km}$ from core well) or on steep slopes ($> 3^\circ$) must not rely solely on regional model estimates. Geophysical electrical resistivity profiling (VES) is strongly recommended prior to casing installation.
2. **Seasonal Irrigation Planning:**
   The projected summer water table drop of **4.39 m** between November and May requires micro-irrigation scheduling (drip/sprinkler) for rabi and summer crops (sugarcane, pomegranate).
3. **Recharge Augmentation:**
   Gats with TWI $> 9.5$ represent natural drainageways where continuous contour trenches (CCT) and farm ponds will produce maximal recharge efficiency.
