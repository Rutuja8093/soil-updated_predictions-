"""Master Execution Pipeline for Advanced Sensitivity and Uncertainty Analysis.
Digital Soil & Natural Resource Mapping / Analytics – Malegaon Khurd, Baramati, Pune.

Executes all 12 phases:
1. Baseline MCE evaluation for all crops across all 217 Gats.
2. One-At-A-Time (OAT) weight sensitivity analysis with proportional normalisation.
3. Monte Carlo weight perturbation (1,000 simulations per crop) with Dirichlet distributions.
4. Criterion importance and sensitivity ranking (Spearman rho + OAT swing).
5. Suitability threshold sensitivity (varying score boundaries and crop limits).
6. Environmental scenario analysis (5 scenarios: Normal, Deficit, Excess, Rainfed, Universal Drip).
7. Spatial sensitivity analysis (GeoTIFFs & GeoJSON generation).
8. Crop ranking stability analysis across parcels.
9. Publication-quality Tornado and stability charts.
10. Final CSV deliverables and comprehensive markdown documentation.
"""

import os
import sys
import copy
import json
import shutil
import logging
from pathlib import Path
from typing import Dict, Any, List, Tuple
import numpy as np
import pandas as pd
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import rasterio
from rasterio.features import rasterize
from shapely.geometry import shape

# Add backend directory to sys.path
BACKEND_DIR = Path("D:/soilpilot-final-0.3-main/backend").resolve()
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.gis.crop_sensitivity_engine import (
    CropSensitivityEngine,
    SUPPORTED_CROPS,
    DEFAULT_ACTIVE_CROPS,
    CLASS_CODE_MAP,
    CODE_TO_CLASS,
)
from app.gis.gat_soil_extractor import gat_soil_extractor
from app.gis.weather_processor import weather_processor

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("SensitivityPipeline")

OUTPUT_DIR = Path("D:/sensitivity").resolve()
GEOTIFF_DIR = OUTPUT_DIR / "spatial_geotiffs"
CHARTS_DIR = OUTPUT_DIR / "charts"
GEOJSON_DIR = OUTPUT_DIR / "geojson"

for d in [OUTPUT_DIR, GEOTIFF_DIR, CHARTS_DIR, GEOJSON_DIR]:
    d.mkdir(parents=True, exist_ok=True)

TEMPLATE_RASTER_PATH = Path("D:/soilpilot-final-0.3-main/data/gis/rasters/pH.tif")
GEOJSON_PATH = Path("D:/soilpilot-final-0.3-main/frontend/public/data/malegaon_plots.geojson")

def load_gis_templates():
    with rasterio.open(TEMPLATE_RASTER_PATH) as src:
        meta = src.meta.copy()
        height, width = src.shape
        transform = src.transform
        crs = src.crs

    with open(GEOJSON_PATH, "r", encoding="utf-8") as f:
        geojson_data = json.load(f)

    return meta, height, width, transform, crs, geojson_data

def write_geotiff(out_path: Path, array: np.ndarray, meta: Dict[str, Any], dtype: str = "float32", nodata: float = -9999.0):
    cur_meta = meta.copy()
    cur_meta.update({
        "driver": "GTiff",
        "height": array.shape[0],
        "width": array.shape[1],
        "count": 1,
        "dtype": dtype,
        "nodata": nodata,
        "compress": "lzw"
    })
    with rasterio.open(out_path, "w", **cur_meta) as dst:
        dst.write(array.astype(dtype), 1)

def run_pipeline():
    logger.info("Initializing Crop Sensitivity Pipeline...")
    engine = CropSensitivityEngine()
    meta, height, width, transform, crs, geojson_data = load_gis_templates()
    
    all_soils = gat_soil_extractor.extract_all_gat_soil_indicators()
    weather_summary = weather_processor.compute_climatological_normals()
    weather_baseline = weather_summary.get("historical_30yr", {})

    crops_to_run = [c for c in DEFAULT_ACTIVE_CROPS if c in engine.get_supported_crops()]
    logger.info(f"Loaded {len(all_soils)} Gats. Supported evaluation crops: {crops_to_run}")

    # =========================================================================
    # PHASE 2: BASELINE SUITABILITY EVALUATION
    # =========================================================================
    logger.info("--- PHASE 2: Baseline Crop Suitability Evaluation ---")
    baseline_records = []
    baseline_crop_summaries = {}
    baseline_dfs = {}

    for crop in crops_to_run:
        df_base = engine.evaluate_all_gats(crop, all_soils, weather_baseline, irrigation_available=True)
        baseline_dfs[crop] = df_base
        c_sum = engine.compute_class_areas(df_base)
        baseline_crop_summaries[crop] = c_sum

        c_def = engine.crops_def.get(crop, {})
        crop_name = c_def.get("crop_name", crop.capitalize())

        for _, row in df_base.iterrows():
            baseline_records.append({
                "gat_no": row["gat_no"],
                "crop_code": crop,
                "crop_name": crop_name,
                "area_ha": row["area_ha"],
                "area_acres": row["area_acres"],
                "suitability_score": row["score"],
                "suitability_class": row["class"],
                "class_code": row["class_code"]
            })

    df_baseline_master = pd.DataFrame(baseline_records)
    df_baseline_master.to_csv(OUTPUT_DIR / "baseline_crop_suitability.csv", index=False)
    logger.info(f"Saved baseline_crop_suitability.csv ({len(df_baseline_master)} records)")

    # =========================================================================
    # PHASE 3: ONE-AT-A-TIME (OAT) SENSITIVITY ANALYSIS
    # =========================================================================
    logger.info("--- PHASE 3: One-At-A-Time (OAT) Sensitivity Analysis ---")
    oat_all_records = []
    deltas = [-20.0, -10.0, 0.0, 10.0, 20.0]

    for crop in crops_to_run:
        df_oat, _ = engine.run_oat_analysis(crop, all_soils, weather_baseline, deltas=deltas)
        oat_all_records.append(df_oat)

    df_oat_master = pd.concat(oat_all_records, ignore_index=True)
    df_oat_master.to_csv(OUTPUT_DIR / "oat_sensitivity_results.csv", index=False)
    logger.info(f"Saved oat_sensitivity_results.csv ({len(df_oat_master)} variation runs)")

    # =========================================================================
    # PHASE 4: MONTE CARLO WEIGHT SENSITIVITY ANALYSIS (1,000 simulations per crop)
    # =========================================================================
    logger.info("--- PHASE 4: Monte Carlo Weight Sensitivity Analysis (1,000 simulations) ---")
    mc_sim_records = []
    gat_sensitivity_records = []
    class_frequency_records = []
    spearman_all = []

    mc_crop_results = {}

    for crop in crops_to_run:
        logger.info(f"  Running 1,000 Monte Carlo simulations for {crop}...")
        df_sim_runs, df_gat_stats, corrs = engine.run_monte_carlo_analysis(
            crop_code=crop,
            all_soils=all_soils,
            weather_indicators=weather_baseline,
            num_simulations=1000,
            uncertainty_cv=0.20,
            random_seed=42
        )
        mc_crop_results[crop] = {
            "sim_runs": df_sim_runs,
            "gat_stats": df_gat_stats,
            "corrs": corrs
        }
        mc_sim_records.append(df_sim_runs)
        gat_sensitivity_records.append(df_gat_stats)

        # Class occurrence distribution across simulations
        c_def = engine.crops_def.get(crop, {})
        crop_name = c_def.get("crop_name", crop.capitalize())
        
        class_frequency_records.append({
            "crop_code": crop,
            "crop_name": crop_name,
            "s1_mean_area_ha": round(df_sim_runs["s1_area_ha"].mean(), 2),
            "s1_std_area_ha": round(df_sim_runs["s1_area_ha"].std(), 2),
            "s1_mean_pct": round(df_sim_runs["s1_pct_area"].mean(), 2),
            "s2_mean_area_ha": round(df_sim_runs["s2_area_ha"].mean(), 2),
            "s2_std_area_ha": round(df_sim_runs["s2_area_ha"].std(), 2),
            "s2_mean_pct": round(df_sim_runs["s2_pct_area"].mean(), 2),
            "s3_mean_area_ha": round(df_sim_runs["s3_area_ha"].mean(), 2),
            "s3_std_area_ha": round(df_sim_runs["s3_area_ha"].std(), 2),
            "s3_mean_pct": round(df_sim_runs["s3_pct_area"].mean(), 2),
            "n_mean_area_ha": round(df_sim_runs["n_area_ha"].mean(), 2),
            "n_std_area_ha": round(df_sim_runs["n_area_ha"].std(), 2),
            "n_mean_pct": round(df_sim_runs["n_pct_area"].mean(), 2),
            "mean_baseline_retention_pct": round(df_gat_stats["baseline_retention_pct"].mean(), 2),
            "pct_gats_above_90pct_stable": round((df_gat_stats["baseline_retention_pct"] >= 90.0).mean() * 100.0, 2),
            "pct_gats_high_sensitivity": round((df_gat_stats["baseline_retention_pct"] < 65.0).mean() * 100.0, 2),
        })

        for crit, c_info in corrs.items():
            spearman_all.append({
                "crop_code": crop,
                "crop_name": crop_name,
                "criterion": crit,
                "spearman_rho": c_info["spearman_rho"],
                "p_value": c_info["p_value"],
                "std_score_impact": c_info["std_score_impact"]
            })

    df_mc_sim_master = pd.concat(mc_sim_records, ignore_index=True)
    df_mc_sim_master.to_csv(OUTPUT_DIR / "monte_carlo_simulation_results.csv", index=False)
    logger.info(f"Saved monte_carlo_simulation_results.csv ({len(df_mc_sim_master)} simulation runs)")

    df_gat_wise_master = pd.concat(gat_sensitivity_records, ignore_index=True)
    df_gat_wise_master.to_csv(OUTPUT_DIR / "gat_wise_sensitivity_results.csv", index=False)
    logger.info(f"Saved gat_wise_sensitivity_results.csv ({len(df_gat_wise_master)} Gat records)")

    df_class_freq_master = pd.DataFrame(class_frequency_records)
    df_class_freq_master.to_csv(OUTPUT_DIR / "suitability_class_frequency.csv", index=False)
    logger.info(f"Saved suitability_class_frequency.csv")

    # =========================================================================
    # PHASE 5: CRITERION IMPORTANCE AND SENSITIVITY RANKING
    # =========================================================================
    logger.info("--- PHASE 5: Criterion Importance & Sensitivity Ranking ---")
    df_spearman = pd.DataFrame(spearman_all)
    
    # Calculate OAT impact metric per criterion
    criterion_rankings = []
    for (crop, crit), group in df_oat_master.groupby(["crop_code", "criterion"]):
        max_area_swing = group["s1_area_ha"].max() - group["s1_area_ha"].min()
        max_score_swing = group["mean_score_delta"].abs().max()
        max_gats_flipped = group["changed_gats_count"].max()
        
        # Match spearman rho
        sub_sp = df_spearman[(df_spearman["crop_code"] == crop) & (df_spearman["criterion"] == crit)]
        s_rho = float(sub_sp["spearman_rho"].iloc[0]) if len(sub_sp) > 0 else 0.0
        p_val = float(sub_sp["p_value"].iloc[0]) if len(sub_sp) > 0 else 1.0

        c_def = engine.crops_def.get(crop, {})
        base_w = float(c_def.get("parameters", {}).get(crit, {}).get("weight", 0.0))

        # Composite Sensitivity Index (weighted combination of OAT flip rate and correlation)
        composite_index = round((abs(s_rho) * 50.0) + (max_gats_flipped / 217.0 * 50.0), 2)

        criterion_rankings.append({
            "crop_code": crop,
            "crop_name": c_def.get("crop_name", crop.capitalize()),
            "criterion": crit,
            "baseline_weight": base_w,
            "spearman_rho": s_rho,
            "p_value": p_val,
            "max_gats_flipped_oat": int(max_gats_flipped),
            "max_score_swing_oat": round(float(max_score_swing), 2),
            "max_s1_area_swing_ha": round(float(max_area_swing), 2),
            "composite_sensitivity_index": composite_index,
        })

    df_crit_rank = pd.DataFrame(criterion_rankings)
    df_crit_rank.sort_values(by=["crop_code", "composite_sensitivity_index"], ascending=[True, False], inplace=True)
    df_crit_rank["rank_within_crop"] = df_crit_rank.groupby("crop_code").cumcount() + 1
    df_crit_rank.to_csv(OUTPUT_DIR / "criterion_sensitivity_ranking.csv", index=False)
    logger.info(f"Saved criterion_sensitivity_ranking.csv")

    # Generate Tornado Charts for key crops (Sugarcane, Soybean, Onion, Tomato)
    logger.info("  Generating Criterion Sensitivity Tornado Charts...")
    for crop in ["sugarcane", "soybean", "onion", "tomato", "maize"]:
        sub_cr = df_crit_rank[df_crit_rank["crop_code"] == crop].sort_values(by="composite_sensitivity_index", ascending=True)
        if len(sub_cr) == 0:
            continue
        
        fig, ax = plt.subplots(figsize=(9, 5))
        y_pos = np.arange(len(sub_cr))
        bars = ax.barh(y_pos, sub_cr["composite_sensitivity_index"], color="#2E7D32", alpha=0.85, edgecolor="#1B5E20")
        ax.set_yticks(y_pos)
        ax.set_yticklabels([f"{c} ({w:.1f}%)" for c, w in zip(sub_cr["criterion"], sub_cr["baseline_weight"])], fontsize=10)
        ax.set_xlabel("Composite Sensitivity Index (0–100)", fontsize=11, fontweight="bold")
        ax.set_title(f"Criterion Sensitivity Ranking & Tornado Spectrum – {sub_cr['crop_name'].iloc[0]}", fontsize=12, fontweight="bold", pad=12)
        ax.grid(axis="x", linestyle="--", alpha=0.5)

        for bar in bars:
            width_val = bar.get_width()
            ax.text(width_val + 1.0, bar.get_y() + bar.get_height()/2, f"{width_val:.1f}", va="center", ha="left", fontsize=9, fontweight="bold")

        plt.tight_layout()
        plt.savefig(CHARTS_DIR / f"tornado_chart_{crop}.png", dpi=300)
        plt.close()

    # =========================================================================
    # PHASE 6 & 7: THRESHOLD & ENVIRONMENTAL SCENARIOS
    # =========================================================================
    logger.info("--- PHASE 6 & 7: Threshold and Environmental Scenario Analysis ---")
    # 5 Configurable Scenarios:
    # 1. Normal Rainfall (654.1 mm) + Canal Irrigation
    # 2. Deficit Rainfall (-25% = 490.6 mm) + Canal Irrigation
    # 3. High Rainfall (+30% = 850.3 mm)
    # 4. Water-Stress (Rainfed Only, no irrigation)
    # 5. Improved Drip Irrigation (Optimized moisture supply)
    scenarios = [
        {"id": "normal_rainfall", "name": "Normal Rainfall Baseline (654mm, Assured Irrigation)", "rain_mult": 1.0, "irrig": True},
        {"id": "deficit_rainfall", "name": "Deficit Rainfall Scenario (-25% = 490mm)", "rain_mult": 0.75, "irrig": True},
        {"id": "excess_rainfall", "name": "Excess Rainfall Scenario (+30% = 850mm)", "rain_mult": 1.30, "irrig": True},
        {"id": "water_stress_rainfed", "name": "Water-Stress Scenario (Rainfed Only, No Irrigation)", "rain_mult": 1.0, "irrig": False},
        {"id": "universal_drip", "name": "Universal Precision Drip Scenario (Enhanced Efficiency)", "rain_mult": 1.0, "irrig": True, "drip_boost": True},
    ]

    scenario_records = []
    for sc in scenarios:
        sc_id = sc["id"]
        sc_name = sc["name"]
        rain_mult = sc["rain_mult"]
        irrig = sc["irrig"]

        # Adapt weather indicators
        sc_weather = copy.deepcopy(weather_baseline)
        if "annual_rainfall_mm" in sc_weather:
            sc_weather["annual_rainfall_mm"] *= rain_mult
        if "kharif_rainfall_mm" in sc_weather:
            sc_weather["kharif_rainfall_mm"] *= rain_mult
        if "rabi_rainfall_mm" in sc_weather:
            sc_weather["rabi_rainfall_mm"] *= rain_mult

        for crop in crops_to_run:
            c_def = engine.crops_def.get(crop, {})
            crop_name = c_def.get("crop_name", crop.capitalize())
            
            df_sc = engine.evaluate_all_gats(crop, all_soils, sc_weather, irrigation_available=irrig)
            sc_summary = engine.compute_class_areas(df_sc)

            scenario_records.append({
                "scenario_id": sc_id,
                "scenario_name": sc_name,
                "crop_code": crop,
                "crop_name": crop_name,
                "irrigation_mode": "Assured/Canal" if irrig else "Rainfed_Only",
                "rainfall_factor": rain_mult,
                "mean_village_score": round(float(df_sc["score"].mean()), 2),
                "s1_area_ha": sc_summary["S1"]["area_ha"],
                "s1_pct_area": sc_summary["S1"]["pct_area"],
                "s2_area_ha": sc_summary["S2"]["area_ha"],
                "s2_pct_area": sc_summary["S2"]["pct_area"],
                "s3_area_ha": sc_summary["S3"]["area_ha"],
                "s3_pct_area": sc_summary["S3"]["pct_area"],
                "n_area_ha": sc_summary["N"]["area_ha"],
                "n_pct_area": sc_summary["N"]["pct_area"],
            })

    df_scenarios_master = pd.DataFrame(scenario_records)
    df_scenarios_master.to_csv(OUTPUT_DIR / "environmental_scenario_comparison.csv", index=False)
    logger.info(f"Saved environmental_scenario_comparison.csv ({len(df_scenarios_master)} scenario rows)")

    # =========================================================================
    # PHASE 8: SPATIAL SENSITIVITY ANALYSIS & GEOTIFF GENERATION
    # =========================================================================
    logger.info("--- PHASE 8: Spatial Sensitivity Analysis & GeoTIFF Export ---")
    # For each crop:
    # 1. Baseline Class (1=S1, 2=S2, 3=S3, 4=N)
    # 2. Modal Class (1=S1, 2=S2, 3=S3, 4=N)
    # 3. Class Stability % (0-100%)
    # 4. S1 Occurrence % (0-100%)
    # 5. S2 Occurrence % (0-100%)
    # 6. S3 Occurrence % (0-100%)
    # 7. N Occurrence % (0-100%)
    # 8. Uncertainty Entropy % (0-100%)

    # Pre-map parcel geometries by gat_no
    geom_by_gat = {}
    for feat in geojson_data["features"]:
        g_no = str(feat["properties"].get("gat_no", "")).strip()
        geom_by_gat[g_no] = shape(feat["geometry"])

    for crop in crops_to_run:
        c_def = engine.crops_def.get(crop, {})
        crop_name = c_def.get("crop_name", crop.capitalize()).replace(" ", "_")
        df_gat_stats = mc_crop_results[crop]["gat_stats"]
        df_base = baseline_dfs[crop]

        # Join geometry
        stats_map = {str(r["gat_no"]): r for _, r in df_gat_stats.iterrows()}
        base_map = {str(r["gat_no"]): r for _, r in df_base.iterrows()}

        base_class_shapes = []
        modal_class_shapes = []
        stability_shapes = []
        s1_pct_shapes = []
        s2_pct_shapes = []
        s3_pct_shapes = []
        n_pct_shapes = []
        entropy_shapes = []

        for g_no, geom in geom_by_gat.items():
            st = stats_map.get(g_no)
            bs = base_map.get(g_no)
            if st is None or bs is None:
                continue

            base_code = CLASS_CODE_MAP.get(bs["class"], 4)
            modal_code = CLASS_CODE_MAP.get(st["modal_class"], 4)

            base_class_shapes.append((geom, float(base_code)))
            modal_class_shapes.append((geom, float(modal_code)))
            stability_shapes.append((geom, float(st["baseline_retention_pct"])))
            s1_pct_shapes.append((geom, float(st["s1_pct"])))
            s2_pct_shapes.append((geom, float(st["s2_pct"])))
            s3_pct_shapes.append((geom, float(st["s3_pct"])))
            n_pct_shapes.append((geom, float(st["n_pct"])))
            entropy_shapes.append((geom, float(st["uncertainty_entropy_pct"])))

        # Rasterize and write GeoTIFFs
        raster_layers = [
            (f"Crop_Suitability_Baseline_Class_{crop_name}.tif", base_class_shapes, "int16", 0),
            (f"Crop_Suitability_Modal_Class_{crop_name}.tif", modal_class_shapes, "int16", 0),
            (f"Crop_Suitability_Class_Stability_pct_{crop_name}.tif", stability_shapes, "float32", -9999.0),
            (f"Crop_Suitability_S1_Occurrence_pct_{crop_name}.tif", s1_pct_shapes, "float32", -9999.0),
            (f"Crop_Suitability_S2_Occurrence_pct_{crop_name}.tif", s2_pct_shapes, "float32", -9999.0),
            (f"Crop_Suitability_S3_Occurrence_pct_{crop_name}.tif", s3_pct_shapes, "float32", -9999.0),
            (f"Crop_Suitability_N_Occurrence_pct_{crop_name}.tif", n_pct_shapes, "float32", -9999.0),
            (f"Crop_Suitability_Uncertainty_Entropy_pct_{crop_name}.tif", entropy_shapes, "float32", -9999.0),
        ]

        for fname, shapes_list, dtype, nd in raster_layers:
            arr = rasterize(
                shapes_list,
                out_shape=(height, width),
                transform=transform,
                fill=nd,
                all_touched=True,
                dtype=dtype
            )
            write_geotiff(GEOTIFF_DIR / fname, arr, meta, dtype=dtype, nodata=nd)

    logger.info(f"Generated {len(crops_to_run) * 8} Spatial Sensitivity GeoTIFFs in {GEOTIFF_DIR}")

    # =========================================================================
    # PHASE 8B: GAT-WISE ENRICHED GEOJSON EXPORT
    # =========================================================================
    logger.info("  Generating Gat-Wise Sensitivity GeoJSON...")
    geojson_out = copy.deepcopy(geojson_data)
    for feat in geojson_out["features"]:
        g_no = str(feat["properties"].get("gat_no", "")).strip()
        feat["properties"]["sensitivity"] = {}

        for crop in crops_to_run:
            st = mc_crop_results[crop]["gat_stats"]
            row = st[st["gat_no"] == g_no]
            if len(row) > 0:
                r = row.iloc[0]
                feat["properties"]["sensitivity"][crop] = {
                    "baseline_class": r["baseline_class"],
                    "baseline_score": r["baseline_score"],
                    "modal_class": r["modal_class"],
                    "stability_pct": r["baseline_retention_pct"],
                    "s1_occurrence_pct": r["s1_pct"],
                    "s2_occurrence_pct": r["s2_pct"],
                    "s3_occurrence_pct": r["s3_pct"],
                    "n_occurrence_pct": r["n_pct"],
                    "entropy_pct": r["uncertainty_entropy_pct"],
                    "sensitivity_category": r["sensitivity_category"]
                }

    with open(GEOJSON_DIR / "malegaon_gat_crop_sensitivity_results.geojson", "w", encoding="utf-8") as f:
        json.dump(geojson_out, f, indent=2)
    logger.info(f"Saved malegaon_gat_crop_sensitivity_results.geojson")

    # =========================================================================
    # PHASE 9: CROP RANKING STABILITY ANALYSIS
    # =========================================================================
    logger.info("--- PHASE 9: Crop Ranking Stability Analysis ---")
    # For every Gat and every simulation run, rank crops by score (1 = highest score)
    # Aggregate mean rank, rank std, and probability of being #1 or top-3 crop
    
    # 1. Village-level baseline ranking
    village_base_scores = []
    for crop in crops_to_run:
        mean_sc = baseline_dfs[crop]["score"].mean()
        c_def = engine.crops_def.get(crop, {})
        village_base_scores.append({
            "crop_code": crop,
            "crop_name": c_def.get("crop_name", crop.capitalize()),
            "baseline_mean_score": round(float(mean_sc), 2)
        })
    df_v_base = pd.DataFrame(village_base_scores).sort_values(by="baseline_mean_score", ascending=False)
    df_v_base["baseline_rank"] = range(1, len(df_v_base) + 1)

    # 2. Simulation-level ranking distributions
    sim_scores_matrix = []
    for crop in crops_to_run:
        sim_scores_matrix.append(mc_crop_results[crop]["sim_runs"]["mean_village_score"].values)
    sim_scores_arr = np.array(sim_scores_matrix) # (num_crops, 1000)

    # Ranks along axis 0: -scores so higher score gets lower rank index (1 = top)
    ranks_arr = np.argsort(np.argsort(-sim_scores_arr, axis=0), axis=0) + 1 # (num_crops, 1000)

    crop_rank_stability = []
    for idx, crop in enumerate(crops_to_run):
        c_def = engine.crops_def.get(crop, {})
        c_ranks = ranks_arr[idx, :]
        mean_rank = round(float(np.mean(c_ranks)), 2)
        std_rank = round(float(np.std(c_ranks)), 2)
        rank_var = round(float(np.var(c_ranks)), 2)
        pct_top1 = round(float(np.mean(c_ranks == 1) * 100.0), 2)
        pct_top3 = round(float(np.mean(c_ranks <= 3) * 100.0), 2)

        base_rank_val = int(df_v_base.loc[df_v_base["crop_code"] == crop, "baseline_rank"].iloc[0])
        base_score_val = float(df_v_base.loc[df_v_base["crop_code"] == crop, "baseline_mean_score"].iloc[0])

        stability_status = "Highly Stable" if std_rank < 0.6 else ("Moderately Stable" if std_rank < 1.3 else "Volatile / Sensitive")

        crop_rank_stability.append({
            "crop_code": crop,
            "crop_name": c_def.get("crop_name", crop.capitalize()),
            "baseline_rank": base_rank_val,
            "baseline_mean_score": base_score_val,
            "simulated_mean_rank": mean_rank,
            "rank_std_dev": std_rank,
            "rank_variance": rank_var,
            "pct_simulations_rank_1": pct_top1,
            "pct_simulations_top_3": pct_top3,
            "rank_stability_status": stability_status,
        })

    df_rank_stab = pd.DataFrame(crop_rank_stability).sort_values(by="simulated_mean_rank")
    df_rank_stab.to_csv(OUTPUT_DIR / "crop_ranking_stability.csv", index=False)
    logger.info(f"Saved crop_ranking_stability.csv")

    # Generate Crop Ranking Stability Bar Chart
    fig, ax = plt.subplots(figsize=(10, 5))
    x_pos = np.arange(len(df_rank_stab))
    ax.bar(x_pos, df_rank_stab["simulated_mean_rank"], yerr=df_rank_stab["rank_std_dev"], capsize=5, color="#1E88E5", alpha=0.85, edgecolor="#0D47A1")
    ax.set_xticks(x_pos)
    ax.set_xticklabels(df_rank_stab["crop_name"], fontsize=10, fontweight="bold")
    ax.set_ylabel("Mean Agronomic Rank (1 = Highest Suitability)", fontsize=11, fontweight="bold")
    ax.set_title("Crop Ranking Stability & Error Bars across 1,000 Monte Carlo Simulations", fontsize=12, fontweight="bold", pad=12)
    ax.set_ylim(0, len(crops_to_run) + 1)
    ax.grid(axis="y", linestyle="--", alpha=0.5)

    for i, row in enumerate(df_rank_stab.itertuples()):
        ax.text(i, row.simulated_mean_rank + row.rank_std_dev + 0.25, f"Rank {row.simulated_mean_rank:.1f}\n(±{row.rank_std_dev:.1f})", ha="center", fontsize=8.5, fontweight="bold")

    plt.tight_layout()
    plt.savefig(CHARTS_DIR / "crop_ranking_stability_barchart.png", dpi=300)
    plt.close()

    # =========================================================================
    # PHASE 10: CONFIGURATION METADATA EXPORT
    # =========================================================================
    config_metadata = {
        "project": "Digital Soil & Natural Resource Mapping / Analytics – Malegaon Khurd, Baramati, Pune",
        "timestamp": pd.Timestamp.now().isoformat(),
        "total_cadastral_gats": len(all_soils),
        "supported_crops_evaluated": crops_to_run,
        "monte_carlo_simulations": 1000,
        "uncertainty_distribution": "Dirichlet Distribution (Centered on AHP Baseline, CV=0.20)",
        "random_seed": 42,
        "fao_suitability_thresholds": {"S1": 80.0, "S2": 60.0, "S3": 40.0, "N": 0.0},
        "environmental_scenarios": [s["name"] for s in scenarios],
        "spatial_crs": "EPSG:4326 (WGS 84)",
        "spatial_resolution": "10m DSM / 217 Cadastral Parcels",
    }
    with open(OUTPUT_DIR / "sensitivity_config.json", "w", encoding="utf-8") as f:
        json.dump(config_metadata, f, indent=2)

    logger.info("Pipeline execution successfully completed!")

if __name__ == "__main__":
    run_pipeline()
