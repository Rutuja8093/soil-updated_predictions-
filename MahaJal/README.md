# MahaJal Groundwater Intelligence — Online-Enriched Final Repository

Scientifically audited & online-data-enriched shallow groundwater depth (`m bgl`) modeling, causal `2027` forecasting, empirical out-of-station error bands, and `237`-Gat **SoilPilot** integration for **Malegaon Khurd, Baramati, Pune, Maharashtra**.

---

## Online Datasets Collected (`Processed_Data/online_collected/`)

1. **Open-Meteo Archive (`2013-01` to `2026-11`, `11` Spatial Sub-Zones, `1,837` rows):** Per-zone precipitation, Reference Evapotranspiration (`ET₀`), Net Water Balance (`Rain - ET₀`), Temperature, and **ERA5-Land Deep Soil Moisture (`28–100 cm`)** — eliminating `2014` warm-up estimation.
2. **Open-Meteo DEM 9-Point Terrain Stencils (`331` locations):** Consistent `om_slope_deg`, `om_tpi_200m_m`, and `om_tpi_1km_m` across all `94` stations and `237` Malegaon Khurd Gats.
3. **Expanded `2025` Official GSDA Dug Wells (`<= 30 km`):** `19` wells (`72` rows) across Baramati, Indapur, Daund, and Purandhar with official `Well Depth, m`.

---

## Verified Accuracy Results

- **Task A — Known-Well Forecasting (`MahaJal_Groundwater_Depth_Intelligence_Corrected.ipynb`):**
  - `Ridge Regression` (with quarterly lags, `2015–21 -> 2022–24`): **`Test MAE = 0.623 m, RMSE = 0.792 m, R² = +0.949`**
  - Temporal Dug Wells without lags (`2014–21 -> 2022–24`, `XGBoost`): **`Test MAE = 0.670 m, RMSE = 0.795 m, R² = +0.943`**
- **Task B — Unmonitored Parcel Prediction (`Groundwater_Depth_Train_Test_Forecast_2027_Corrected.ipynb`):**
  - **Core Baramati `25` Dug Wells Spatial `GroupKFold` (`Blend: Ridge + XGBoost`):** **`MAE = 1.507 m, RMSE = 2.038 m, R² = +0.656` (`80% / 95% Empirical HW = ±2.11 m / ±3.71 m`)** *(improved from `1.629 m / R² = +0.626`)*
  - **Unseen Malegaon Khurd (`CGWB_MH_PUN_01`, External `32` Dug Wells):** `LightGBM` **`MAE = 0.856 m, RMSE = 0.988 m, R² = +0.756`** (`XGBoost MAE = 1.051 m, R² = +0.657`)
  - **Expanded `33` Dug Wells `<= 30 km` (`Blend`):** **`MAE = 1.656 m, RMSE = 2.149 m, R² = +0.625`**
  - **Screened Shallow `2014–2026` (`65` stns, `Blend`):** **`MAE = 2.054 m, R² = +0.454`**
  - **All `94` Mixed Stations (`Ridge`):** `MAE = 2.560 m, R² = +0.245`

---

## 2027 Malegaon Khurd Forecast & SoilPilot Integration (`237` Gats)

- **Dec 2026 Baseline:** `4.73 m (15.5 ft)`
- **May 2027 Peak Summer:** `7.55 m (24.8 ft)` | **Nov 2027 Post-Monsoon Peak:** `2.94 m (9.6 ft)`
- **SoilPilot Join:** `206/237` unambiguous matches keyed strictly on `polygon_id` in [Forecasts_2027/malegaon_khurd_237_gats_integrated.csv](Forecasts_2027/malegaon_khurd_237_gats_integrated.csv).
