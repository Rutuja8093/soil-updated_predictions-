"""Automated Unit & Integration Test Suite for Crop Sensitivity Analysis Module.
Tests weight validation, proportional redistribution, OAT perturbation,
Multi-scenario models, Monte Carlo Dirichlet simulations, transition matrices, and API endpoints.
"""

import pytest
import numpy as np
from fastapi.testclient import TestClient
from app.main import app
from app.gis.crop_sensitivity_engine import CropSensitivityEngine, SUPPORTED_CROPS

client = TestClient(app)

@pytest.fixture
def engine():
    return CropSensitivityEngine()

# -----------------------------------------------------------------------------
# 1. Weight Validation & Proportional Redistribution Tests
# -----------------------------------------------------------------------------
def test_baseline_weights_sum_to_100(engine):
    for crop in ["sugarcane", "soybean", "pomegranate", "maize"]:
        weights = engine.get_baseline_weights(crop)
        assert len(weights) > 0
        total_w = sum(weights.values())
        assert abs(total_w - 100.0) < 1e-2, f"Baseline weights for {crop} must sum to 100.0, got {total_w}"

def test_oat_proportional_redistribution(engine):
    base_w = engine.get_baseline_weights("sugarcane")
    target_key = "texture"

    for delta_pp in [-20.0, -15.0, -10.0, -5.0, 5.0, 10.0, 15.0, 20.0]:
        adj_w = engine.adjust_weights_oat(base_w, target_key, delta_pp, is_percentage_points=True)
        # Check sum is 100%
        assert abs(sum(adj_w.values()) - 100.0) < 1e-2
        # Check target changed in correct direction
        if delta_pp > 0:
            assert adj_w[target_key] > base_w[target_key]
        elif delta_pp < 0:
            assert adj_w[target_key] < base_w[target_key]
        # Check all weights remain positive
        for k, v in adj_w.items():
            assert v > 0.0

# -----------------------------------------------------------------------------
# 2. Multi-Scenario Generator Tests
# -----------------------------------------------------------------------------
def test_multi_scenario_generation(engine):
    from app.gis.gat_soil_extractor import gat_soil_extractor
    from app.gis.weather_processor import weather_processor

    all_soils = gat_soil_extractor.extract_all_gat_soil_indicators()
    weather = weather_processor.compute_climatological_normals().get("historical_30yr", {})

    res = engine.generate_multi_scenarios("sugarcane", all_soils, weather)
    assert res["crop_code"] == "sugarcane"
    assert res["total_scenarios"] >= 7

    sc_names = [s["scenario_id"] for s in res["scenarios"]]
    assert "baseline" in sc_names
    assert "equal" in sc_names
    assert "soil_dominant" in sc_names
    assert "water_dominant" in sc_names

    for sc in res["scenarios"]:
        # Verify weight conservation
        assert abs(sum(sc["weights"].values()) - 100.0) < 1e-2
        # Verify transition matrix structure
        trans = sc["transition"]
        assert "counts" in trans
        assert trans["total_gats"] == len(all_soils)

# -----------------------------------------------------------------------------
# 3. Vectorized Monte Carlo Dirichlet Simulation Tests
# -----------------------------------------------------------------------------
def test_monte_carlo_dirichlet_simulation(engine):
    from app.gis.gat_soil_extractor import gat_soil_extractor
    from app.gis.weather_processor import weather_processor

    all_soils = gat_soil_extractor.extract_all_gat_soil_indicators()
    weather = weather_processor.compute_climatological_normals().get("historical_30yr", {})

    num_sims = 100  # fast test
    df_sim_runs, df_gat_stats, corrs = engine.run_monte_carlo_analysis(
        crop_code="sugarcane",
        all_soils=all_soils,
        weather_indicators=weather,
        num_simulations=num_sims,
        uncertainty_cv=0.20,
        random_seed=42
    )

    assert len(df_sim_runs) == num_sims
    assert len(df_gat_stats) == len(all_soils)

    # Check SSI metric
    assert "ssi_pct" in df_gat_stats.columns
    assert (df_gat_stats["ssi_pct"] >= 0.0).all()
    assert (df_gat_stats["ssi_pct"] <= 100.0).all()

    # Check Spearman correlations dict
    assert "texture" in corrs
    assert -1.0 <= corrs["texture"]["spearman_rho"] <= 1.0

# -----------------------------------------------------------------------------
# 4. API Endpoints Integration Tests
# -----------------------------------------------------------------------------
def test_api_sensitivity_overview():
    response = client.get("/api/v1/crop-sensitivity/overview")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["total_gats"] == 217

def test_api_crop_oat():
    response = client.get("/api/v1/crop-sensitivity/crops/sugarcane/oat")
    assert response.status_code == 200
    data = response.json()
    assert data["crop_code"] == "sugarcane"
    assert len(data["variations"]) > 0

def test_api_crop_multi_scenarios():
    response = client.get("/api/v1/crop-sensitivity/crops/sugarcane/multi-scenarios")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["data"]["total_scenarios"] >= 7

def test_api_crop_criterion_ranking():
    response = client.get("/api/v1/crop-sensitivity/crops/sugarcane/ranking")
    assert response.status_code == 200
    data = response.json()
    assert len(data["criteria_rankings"]) > 0

def test_api_gat_sensitivity():
    response = client.get("/api/v1/crop-sensitivity/gat/104")
    assert response.status_code == 200
    data = response.json()
    assert data["gat_no"] == "104"
    assert len(data["crop_evaluations"]) > 0

def test_api_simulate_custom():
    payload = {"texture": 35.0, "ph": 15.0, "rainfall": 20.0}
    response = client.post("/api/v1/crop-sensitivity/simulate?crop_code=sugarcane", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert "class_summary" in data
    assert "transition_matrix" in data

def test_api_monte_carlo_run():
    response = client.post("/api/v1/crop-sensitivity/crops/sugarcane/monte-carlo-run?num_simulations=100&uncertainty_cv=0.20")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert "stability_summary" in data
    assert "class_frequencies" in data
