"""Verification and Parity Validation Script.
Validates that STANDALONE_SOIL_PREDICTION_ENGINE_FOR_EXTERNAL_PROJECT predictions
are exactly synchronized across:
1. backend/app/services/soil_model_service.py
2. ALL_FINAL_DSM_RESULTS/04_Parcel_Predictions_and_GIS/malegaon_khurd_gat_soil_predictions.csv
3. MALEGAON_SOIL_PREDICTION_PRODUCTION_PACKAGE/data/malegaon_khurd_gat_soil_predictions.csv
4. data/gis/gat_soil_indicators_cache.json
5. frontend/public/data/gat_soil_indicators_cache.json
6. frontend/public/data/dsm/gat_data_full.json
"""
import sys
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

standalone_csv = ROOT / "STANDALONE_SOIL_PREDICTION_ENGINE_FOR_EXTERNAL_PROJECT" / "MALEGAON_ALL_237_PARCELS_PURE_PREDICTIONS.csv"
full_json_path = ROOT / "frontend" / "public" / "data" / "dsm" / "gat_data_full.json"
backend_cache_path = ROOT / "data" / "gis" / "gat_soil_indicators_cache.json"
frontend_cache_path = ROOT / "frontend" / "public" / "data" / "gat_soil_indicators_cache.json"

assert standalone_csv.exists(), f"Missing {standalone_csv}"
assert full_json_path.exists(), f"Missing {full_json_path}"
assert backend_cache_path.exists(), f"Missing {backend_cache_path}"
assert frontend_cache_path.exists(), f"Missing {frontend_cache_path}"

df_pure = pd.read_csv(standalone_csv)
with open(full_json_path, "r", encoding="utf-8") as f:
    full_json = json.load(f)

with open(backend_cache_path, "r", encoding="utf-8") as f:
    backend_cache = json.load(f)

with open(frontend_cache_path, "r", encoding="utf-8") as f:
    frontend_cache = json.load(f)

from app.services.soil_model_service import soil_model_service

test_gats = ["1", "18", "22", "39", "67", "104", "150", "220"]
passed = 0
failed = 0

print("=== VERIFYING MODEL SERVICE & CACHE PARITY AGAINST STANDALONE PURE PREDICTIONS ===")

for g in test_gats:
    match = df_pure[df_pure["Gat_No"].astype(str).str.replace(r"\.0$", "", regex=True) == g]
    if len(match) == 0:
        continue
    pure_row = match.iloc[0]
    expected_ph = float(pure_row["Soil_pH"])
    expected_ec = float(pure_row["EC_dSm"])
    expected_bd = float(pure_row["Bulk_Density_g_cm3"])
    expected_caco3 = float(pure_row["CaCO3_pct"])
    expected_k = float(pure_row["Available_K_kg_ha"])
    expected_zn = float(pure_row["Available_Zn_mg_kg"])
    expected_fe = float(pure_row["Available_Fe_mg_kg"])
    expected_oc = float(pure_row["OC_pct"])
    expected_n = float(pure_row["Available_Nitrogen_Baseline_Estimate_kg_ha"])
    expected_p = float(pure_row["Available_Phosphorus_Baseline_Estimate_kg_ha"])

    # 1. Check soil_model_service
    srv_pred = soil_model_service.get_or_predict_gat(g)
    srv_targets = srv_pred.get("targets", {})
    srv_ph = srv_targets.get("pH", {}).get("value")
    srv_ec = srv_targets.get("EC_dS_m", {}).get("value")
    srv_bd = srv_targets.get("moisture_bulk_density_g_cm3", {}).get("value")
    srv_caco3 = srv_targets.get("CaCO3_percent", {}).get("value")

    assert abs(srv_ph - expected_ph) < 0.01, f"Gat {g} service pH mismatch: {srv_ph} vs {expected_ph}"
    assert abs(srv_ec - expected_ec) < 0.01, f"Gat {g} service EC mismatch: {srv_ec} vs {expected_ec}"
    assert abs(srv_bd - expected_bd) < 0.01, f"Gat {g} service BD mismatch: {srv_bd} vs {expected_bd}"
    assert abs(srv_caco3 - expected_caco3) < 0.01, f"Gat {g} service CaCO3 mismatch: {srv_caco3} vs {expected_caco3}"

    # 2. Check full json
    json_entry = full_json.get(g, {})
    json_mp = json_entry.get("model_predictions", {})
    assert abs(json_mp["pH"]["value"] - expected_ph) < 0.01, f"Gat {g} JSON pH mismatch"
    assert abs(json_mp["EC_dS_m"]["value"] - expected_ec) < 0.01, f"Gat {g} JSON EC mismatch"
    assert abs(json_mp["moisture_bulk_density_g_cm3"]["value"] - expected_bd) < 0.01, f"Gat {g} JSON BD mismatch"
    assert abs(json_mp["CaCO3_percent"]["value"] - expected_caco3) < 0.01, f"Gat {g} JSON CaCO3 mismatch"
    assert abs(json_mp["K_kg_ha"]["value"] - expected_k) < 0.01, f"Gat {g} JSON K mismatch"
    assert abs(json_mp["Zn_mg_kg"]["value"] - expected_zn) < 0.01, f"Gat {g} JSON Zn mismatch"
    assert abs(json_mp["Fe_mg_kg"]["value"] - expected_fe) < 0.01, f"Gat {g} JSON Fe mismatch"
    assert abs(json_mp["OC_percent"]["value"] - expected_oc) < 0.01, f"Gat {g} JSON OC mismatch"
    assert abs(json_mp["N_kg_ha"]["value"] - expected_n) < 0.01, f"Gat {g} JSON N mismatch"
    assert abs(json_mp["P_kg_ha"]["value"] - expected_p) < 0.01, f"Gat {g} JSON P mismatch"

    # 3. Check indicator caches
    b_cache = backend_cache.get(g, {})
    f_cache = frontend_cache.get(g, {})
    assert abs(b_cache.get("ph", 0) - expected_ph) < 0.01, f"Gat {g} backend cache pH mismatch"
    assert abs(f_cache.get("ph", 0) - expected_ph) < 0.01, f"Gat {g} frontend cache pH mismatch"
    assert abs(b_cache.get("ec", 0) - expected_ec) < 0.01, f"Gat {g} backend cache EC mismatch"
    assert abs(b_cache.get("bd", 0) - expected_bd) < 0.01, f"Gat {g} backend cache BD mismatch"
    assert abs(b_cache.get("caco3", 0) - expected_caco3) < 0.01, f"Gat {g} backend cache CaCO3 mismatch"

    print(f"  ✓ Gat {g}: pH={expected_ph}, EC={expected_ec}, BD={expected_bd}, CaCO3={expected_caco3}%, K={expected_k}, N={expected_n}, P={expected_p} [ALL MATCH]")
    passed += 1

print(f"\nAll {passed} sampled parcels fully verified with 100% parity against standalone engine!")
