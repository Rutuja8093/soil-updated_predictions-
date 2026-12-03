"""Crop Suitability Sensitivity and Uncertainty API Endpoints.
SoilPilot GIS-Based Multi-Criteria Sensitivity Assessment Module.
Provides interactive scenario querying, OAT sensitivity curves, Multi-Scenario comparisons,
Monte Carlo simulation results, criterion ranking, and Gat-level parcel stability metrics.
"""

import json
from pathlib import Path
from typing import List, Dict, Any, Optional
from fastapi import APIRouter, HTTPException, status, Query, Body, Response
from fastapi.responses import FileResponse
import pandas as pd

from app.gis.crop_sensitivity_engine import (
    CropSensitivityEngine,
    SUPPORTED_CROPS,
    DEFAULT_ACTIVE_CROPS,
)
from app.gis.gat_soil_extractor import gat_soil_extractor
from app.gis.weather_processor import weather_processor

router = APIRouter(prefix="/crop-sensitivity", tags=["Crop Suitability Sensitivity & Uncertainty"])

DATA_DIR = Path("D:/sensitivity").resolve()
engine = CropSensitivityEngine()

@router.get("/overview")
def get_sensitivity_overview():
    """Returns top-level metadata, crop stability summary, and simulation parameters."""
    config_file = DATA_DIR / "sensitivity_config.json"
    freq_file = DATA_DIR / "suitability_class_frequency.csv"
    stab_file = DATA_DIR / "crop_ranking_stability.csv"
    
    config = {}
    if config_file.exists():
        with open(config_file, "r", encoding="utf-8") as f:
            config = json.load(f)

    crops_summary = []
    if freq_file.exists():
        df_freq = pd.read_csv(freq_file)
        crops_summary = df_freq.to_dict(orient="records")

    crops_ranking = []
    if stab_file.exists():
        df_stab = pd.read_csv(stab_file)
        crops_ranking = df_stab.to_dict(orient="records")

    return {
        "status": "success",
        "project": "Malegaon Khurd, Baramati, Pune",
        "total_area_ha": 1135.40,
        "total_gats": 217,
        "config": config,
        "crops_evaluated": crops_summary,
        "crops_ranking": crops_ranking,
    }

@router.get("/crops/{crop_code}/oat")
def get_crop_oat_sensitivity(
    crop_code: str,
    recalculate: bool = Query(False, description="Whether to recalculate live or use cached results")
):
    """Returns One-At-A-Time (OAT) sensitivity results across all parameter variations for a crop."""
    clean_code = crop_code.lower().strip()
    if clean_code not in engine.get_supported_crops():
        raise HTTPException(status_code=400, detail=f"Unsupported crop: '{crop_code}'")

    if recalculate:
        all_soils = gat_soil_extractor.extract_all_gat_soil_indicators()
        weather = weather_processor.compute_climatological_normals().get("historical_30yr", {})
        df_oat, base_summary = engine.run_oat_analysis(
            clean_code, all_soils, weather,
            deltas=[-20.0, -15.0, -10.0, -5.0, 0.0, 5.0, 10.0, 15.0, 20.0],
            is_percentage_points=True
        )
        return {
            "crop_code": clean_code,
            "total_runs": len(df_oat),
            "baseline_summary": base_summary,
            "variations": df_oat.to_dict(orient="records")
        }

    oat_file = DATA_DIR / "oat_sensitivity_results.csv"
    if not oat_file.exists():
        raise HTTPException(status_code=404, detail="OAT results dataset not found.")

    df_oat = pd.read_csv(oat_file)
    crop_oat = df_oat[df_oat["crop_code"] == clean_code]
    if crop_oat.empty:
        raise HTTPException(status_code=404, detail=f"No OAT data for crop '{crop_code}'")

    return {
        "crop_code": clean_code,
        "total_runs": len(crop_oat),
        "variations": crop_oat.to_dict(orient="records")
    }

@router.get("/crops/{crop_code}/multi-scenarios")
def get_crop_multi_scenarios(crop_code: str):
    """
    Computes and compares all 7 standard multi-scenario models:
    Equal Weight, Baseline AHP, Soil-Dominant, Terrain-Dominant, Water-Dominant,
    Climate-Dominant, and Environmental-Dominant scenarios with full transition matrices.
    """
    clean_code = crop_code.lower().strip()
    if clean_code not in engine.get_supported_crops():
        raise HTTPException(status_code=400, detail=f"Unsupported crop: '{crop_code}'")

    all_soils = gat_soil_extractor.extract_all_gat_soil_indicators()
    weather = weather_processor.compute_climatological_normals().get("historical_30yr", {})

    multi_results = engine.generate_multi_scenarios(clean_code, all_soils, weather)
    return {
        "status": "success",
        "crop_code": clean_code,
        "data": multi_results
    }

@router.get("/crops/{crop_code}/ranking")
def get_crop_criterion_ranking(crop_code: str):
    """Returns criterion sensitivity ranking and Spearman correlation coefficients."""
    clean_code = crop_code.lower().strip()
    rank_file = DATA_DIR / "criterion_sensitivity_ranking.csv"
    if not rank_file.exists():
        raise HTTPException(status_code=404, detail="Criterion ranking dataset not found.")

    df_rank = pd.read_csv(rank_file)
    crop_rank = df_rank[df_rank["crop_code"] == clean_code]
    if crop_rank.empty:
        raise HTTPException(status_code=404, detail=f"No criterion ranking for crop '{crop_code}'")

    return {
        "crop_code": clean_code,
        "criteria_rankings": crop_rank.to_dict(orient="records")
    }

@router.get("/crop-ranking-stability")
def get_crop_ranking_stability():
    """Returns multi-crop competition stability, mean rank, and variance across simulations."""
    stab_file = DATA_DIR / "crop_ranking_stability.csv"
    if not stab_file.exists():
        raise HTTPException(status_code=404, detail="Crop ranking stability dataset not found.")

    df_stab = pd.read_csv(stab_file)
    return {
        "total_crops": len(df_stab),
        "rankings": df_stab.to_dict(orient="records")
    }

@router.get("/scenarios")
def get_environmental_scenarios():
    """Returns suitability area comparisons across all 5 climatic/water scenarios."""
    sc_file = DATA_DIR / "environmental_scenario_comparison.csv"
    if not sc_file.exists():
        raise HTTPException(status_code=404, detail="Environmental scenario dataset not found.")

    df_sc = pd.read_csv(sc_file)
    return {
        "total_records": len(df_sc),
        "scenarios": df_sc.to_dict(orient="records")
    }

@router.get("/gat/{gat_no}")
def get_gat_sensitivity(gat_no: str):
    """Returns parcel-specific sensitivity metrics, modal classes, and stability across all crops."""
    gat_file = DATA_DIR / "gat_wise_sensitivity_results.csv"
    if not gat_file.exists():
        raise HTTPException(status_code=404, detail="Gat sensitivity dataset not found.")

    df_gat = pd.read_csv(gat_file)
    clean_gat = str(gat_no).strip().replace("Gat ", "")
    subset = df_gat[df_gat["gat_no"].astype(str) == clean_gat]

    if subset.empty:
        raise HTTPException(status_code=404, detail=f"No sensitivity data found for Gat '{gat_no}'")

    return {
        "gat_no": clean_gat,
        "crop_evaluations": subset.to_dict(orient="records")
    }

@router.post("/simulate")
def run_custom_sensitivity_simulation(
    crop_code: str = Query(..., description="Crop to evaluate"),
    weights: Optional[Dict[str, float]] = Body(None, description="Optional custom criterion weights"),
    s1_cutoff: float = Query(80.0, description="S1 minimum score cutoff"),
    s2_cutoff: float = Query(60.0, description="S2 minimum score cutoff"),
    s3_cutoff: float = Query(40.0, description="S3 minimum score cutoff"),
    irrigation_available: bool = Query(True, description="Irrigation status"),
):
    """Dynamically recalculates crop suitability across all 217 Gats with custom weights/thresholds and transition matrix."""
    clean_code = crop_code.lower().strip()
    all_soils = gat_soil_extractor.extract_all_gat_soil_indicators()
    weather = weather_processor.compute_climatological_normals().get("historical_30yr", {})

    # Evaluate baseline
    df_base = engine.evaluate_all_gats(
        crop_code=clean_code,
        all_soils=all_soils,
        weather_indicators=weather,
        irrigation_available=irrigation_available,
    )
    base_summary = engine.compute_class_areas(df_base)

    # Evaluate scenario
    df_eval = engine.evaluate_all_gats(
        crop_code=clean_code,
        all_soils=all_soils,
        weather_indicators=weather,
        weights_override=weights,
        s1_cutoff=s1_cutoff,
        s2_cutoff=s2_cutoff,
        s3_cutoff=s3_cutoff,
        irrigation_available=irrigation_available,
    )

    class_areas = engine.compute_class_areas(df_eval)
    transition = engine.compute_class_transition_matrix(df_base, df_eval)

    # Score changes
    mean_base = round(float(df_base["score"].mean()), 2)
    mean_sim = round(float(df_eval["score"].mean()), 2)
    score_delta = round(mean_sim - mean_base, 2)

    return {
        "status": "success",
        "crop_code": clean_code,
        "baseline_summary": base_summary,
        "class_summary": class_areas,
        "applied_cutoffs": {"S1": s1_cutoff, "S2": s2_cutoff, "S3": s3_cutoff},
        "mean_baseline_score": mean_base,
        "mean_village_score": mean_sim,
        "score_delta": score_delta,
        "transition_matrix": transition,
    }

@router.post("/crops/{crop_code}/monte-carlo-run")
def trigger_monte_carlo_run(
    crop_code: str,
    num_simulations: int = Query(1000, ge=100, le=10000, description="Simulation count"),
    uncertainty_cv: float = Query(0.20, ge=0.05, le=0.50, description="Variation strength / Coefficient of Variation"),
    random_seed: int = Query(42, description="Random seed for reproducibility")
):
    """Executes on-demand Dirichlet Monte Carlo simulations with configurable count & CV."""
    clean_code = crop_code.lower().strip()
    if clean_code not in engine.get_supported_crops():
        raise HTTPException(status_code=400, detail=f"Unsupported crop: '{crop_code}'")

    all_soils = gat_soil_extractor.extract_all_gat_soil_indicators()
    weather = weather_processor.compute_climatological_normals().get("historical_30yr", {})

    df_sim_runs, df_gat_stats, corrs = engine.run_monte_carlo_analysis(
        crop_code=clean_code,
        all_soils=all_soils,
        weather_indicators=weather,
        num_simulations=num_simulations,
        uncertainty_cv=uncertainty_cv,
        random_seed=random_seed
    )

    # Village-level aggregations
    avg_ssi = round(float(df_gat_stats["ssi_pct"].mean()), 2)
    robust_count = int((df_gat_stats["ssi_pct"] >= 90.0).sum())
    mod_count = int(((df_gat_stats["ssi_pct"] >= 65.0) & (df_gat_stats["ssi_pct"] < 90.0)).sum())
    vuln_count = int((df_gat_stats["ssi_pct"] < 65.0).sum())

    total_gats = len(df_gat_stats)

    return {
        "status": "success",
        "crop_code": clean_code,
        "simulation_parameters": {
            "num_simulations": num_simulations,
            "uncertainty_cv": uncertainty_cv,
            "random_seed": random_seed
        },
        "stability_summary": {
            "mean_stability_index_ssi": avg_ssi,
            "robust_gats_count": robust_count,
            "robust_pct": round((robust_count / max(1, total_gats)) * 100.0, 2),
            "moderate_gats_count": mod_count,
            "moderate_pct": round((mod_count / max(1, total_gats)) * 100.0, 2),
            "vulnerable_gats_count": vuln_count,
            "vulnerable_pct": round((vuln_count / max(1, total_gats)) * 100.0, 2),
        },
        "class_frequencies": {
            "s1_mean_pct": round(float(df_sim_runs["s1_pct_area"].mean()), 2),
            "s2_mean_pct": round(float(df_sim_runs["s2_pct_area"].mean()), 2),
            "s3_mean_pct": round(float(df_sim_runs["s3_pct_area"].mean()), 2),
            "n_mean_pct": round(float(df_sim_runs["n_pct_area"].mean()), 2),
        },
        "spearman_rank_correlations": corrs,
        "sample_gats": df_gat_stats.head(15).to_dict(orient="records")
    }

@router.get("/export/summary-csv")
def export_summary_csv():
    """Exports sensitivity analysis summary CSV."""
    fpath = DATA_DIR / "criterion_sensitivity_ranking.csv"
    if not fpath.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(
        path=str(fpath),
        filename="SoilPilot_Criterion_Sensitivity_Ranking_Malegaon_Khurd.csv",
        media_type="text/csv"
    )

@router.get("/export/geojson")
def export_sensitivity_geojson():
    """Exports parcel sensitivity GeoJSON with SSI and stability categories."""
    fpath = DATA_DIR / "geojson" / "malegaon_gat_crop_sensitivity_results.geojson"
    if not fpath.exists():
        raise HTTPException(status_code=404, detail="GeoJSON not found")
    return FileResponse(
        path=str(fpath),
        filename="malegaon_gat_crop_sensitivity_results.geojson",
        media_type="application/geo+json"
    )

@router.get("/export/pdf")
def export_sensitivity_pdf():
    """Exports the official Publication-Grade Sensitivity Analysis PDF report."""
    fpath = DATA_DIR / "SoilPilot_Crop_Sensitivity_Analysis_Report_Malegaon_Khurd.pdf"
    if not fpath.exists():
        raise HTTPException(status_code=404, detail="PDF report not found")
    return FileResponse(
        path=str(fpath),
        filename="SoilPilot_Crop_Sensitivity_Analysis_Report_Malegaon_Khurd.pdf",
        media_type="application/pdf"
    )
