"""Crop Suitability Sensitivity and Uncertainty Analysis Engine.
Integrated with SoilPilot DSM platform for Malegaon Khurd, Baramati.

Implements:
1. Baseline MCE suitability calculations across all 217 cadastral Gats and rasters.
2. One-At-A-Time (OAT) weight sensitivity analysis with exact proportional weight conservation:
   w_i' = w_i * (1 - w_j') / (1 - w_j) for all i != j, ensuring sum(w') = 1.0.
3. Multi-Scenario Weight Analysis (Equal, Baseline, Soil-Dominant, Terrain-Dominant, Water-Dominant, Climate-Dominant, Environmental-Dominant, Custom).
4. Vectorized Monte Carlo weight perturbation (Dirichlet distribution centered on baseline, sum to 1).
5. Suitability Stability Index (SSI), class transition matrices, and Spearman rank correlations.
6. Spatial sensitivity and uncertainty indicators (modal class, entropy, score std, vulnerability).
"""

import json
import logging
import copy
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple, Union
import numpy as np
import pandas as pd
from scipy import stats

from app.gis.crop_suitability_engine import (
    CropSuitabilityEngine,
    RULES_FILE,
    CLASS_SCORES,
    CLASS_RANKS,
    RANK_TO_CLASS,
    USDA_TEXTURE_NAMES,
)

logger = logging.getLogger(__name__)

SUPPORTED_CROPS = ["sugarcane", "pomegranate", "soybean", "maize", "tomato", "onion", "banana", "chickpea"]
DEFAULT_ACTIVE_CROPS = ["sugarcane", "pomegranate", "soybean", "maize", "tomato", "onion", "banana"]

CLASS_CODE_MAP = {"S1": 1, "S2": 2, "S3": 3, "N": 4, "UNCERTAIN": 0}
CODE_TO_CLASS = {1: "S1", 2: "S2", 3: "S3", 4: "N", 0: "UNCERTAIN"}


class CropSensitivityEngine:
    def __init__(self, rules_path: Optional[Path] = None):
        self.base_engine = CropSuitabilityEngine(rules_path=rules_path)
        self.rules = self.base_engine.rules
        self.crops_def = self.rules.get("crops", {})

    def get_supported_crops(self) -> List[str]:
        return [c for c in SUPPORTED_CROPS if c in self.crops_def]

    def get_crop_criteria(self, crop_code: str) -> Dict[str, Dict[str, Any]]:
        c_def = self.crops_def.get(crop_code.lower())
        if not c_def:
            raise ValueError(f"Unknown crop: {crop_code}")
        return copy.deepcopy(c_def.get("parameters", {}))

    def get_baseline_weights(self, crop_code: str) -> Dict[str, float]:
        params = self.get_crop_criteria(crop_code)
        weights = {p_key: float(p_def.get("weight", 0.0)) for p_key, p_def in params.items()}
        total = sum(weights.values())
        if total > 0:
            return {k: (v / total) * 100.0 for k, v in weights.items()}
        return weights

    @staticmethod
    def adjust_weights_oat_proportional(
        base_weights: Dict[str, float],
        target_criterion: str,
        new_weight_target: float
    ) -> Dict[str, float]:
        """
        Adjusts target criterion to new_weight_target (in percentage, 0-100),
        and redistributes remaining weight proportionally:
        w_i' = w_i * (1 - w_j') / (1 - w_j)
        Ensures sum(w') == 100.0 exactly.
        """
        w_j = base_weights.get(target_criterion, 0.0) / 100.0
        w_j_prime = max(0.001, min(0.999, new_weight_target / 100.0))

        if w_j >= 0.9999 or w_j <= 0.0001:
            # If target has near-total or near-zero weight, distribute uniformly
            other_keys = [k for k in base_weights if k != target_criterion]
            rem_each = (1.0 - w_j_prime) / max(1, len(other_keys))
            res = {k: round(rem_each * 100.0, 4) for k in other_keys}
            res[target_criterion] = round(w_j_prime * 100.0, 4)
            return res

        factor = (1.0 - w_j_prime) / (1.0 - w_j)
        adjusted = {}
        for k, v in base_weights.items():
            if k == target_criterion:
                adjusted[k] = w_j_prime * 100.0
            else:
                w_i = v / 100.0
                adjusted[k] = (w_i * factor) * 100.0

        # Exact conservation normalization
        tot = sum(adjusted.values())
        return {k: round((v / tot) * 100.0, 4) for k, v in adjusted.items()}

    @staticmethod
    def adjust_weights_oat(
        base_weights: Dict[str, float],
        target_criterion: str,
        delta: float,
        is_percentage_points: bool = True
    ) -> Dict[str, float]:
        """
        Perturbs target criterion by delta:
        - If is_percentage_points: delta is in percentage points (e.g. -20, -10, +10 pp).
        - If not: delta is relative percentage of original weight (e.g. -20% of w_orig).
        """
        w0 = base_weights.get(target_criterion, 0.0)
        if w0 <= 0:
            return copy.deepcopy(base_weights)

        if is_percentage_points:
            target_new = max(0.5, min(99.0, w0 + delta))
        else:
            target_new = max(0.5, min(99.0, w0 * (1.0 + delta / 100.0)))

        return CropSensitivityEngine.adjust_weights_oat_proportional(
            base_weights, target_criterion, target_new
        )

    def evaluate_gat_with_custom_weights(
        self,
        crop_code: str,
        soil_indicators: Dict[str, Any],
        weather_indicators: Dict[str, Any],
        weights_override: Optional[Dict[str, float]] = None,
        s1_cutoff: float = 80.0,
        s2_cutoff: float = 60.0,
        s3_cutoff: float = 40.0,
        gat_no: str = "",
        field_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Evaluates a single Gat with optional custom weights and custom class thresholds."""
        clean_code = crop_code.lower().strip()
        crop_def = self.crops_def.get(clean_code)
        if not crop_def:
            raise ValueError(f"Unknown crop: {crop_code}")

        param_defs = crop_def.get("parameters", {})
        active_weights = weights_override or {k: float(v.get("weight", 0.0)) for k, v in param_defs.items()}

        evaluated_criteria = []
        weighted_score_sum = 0.0
        total_active_weights = 0.0

        for p_key, p_def in param_defs.items():
            obs_val = None
            src_label = "AI_MASTER_MODEL"

            if p_key == "nitrogen":
                raw_n = soil_indicators.get("available_nitrogen", soil_indicators.get("nitrogen"))
                if raw_n is not None:
                    obs_val = round(raw_n * 20.0, 1) if raw_n < 50.0 else round(raw_n, 1)
                else:
                    obs_val = 165.0
            elif p_key == "ph":
                obs_val = soil_indicators.get("ph")
            elif p_key == "oc":
                obs_val = soil_indicators.get("soc", soil_indicators.get("organic_carbon", soil_indicators.get("oc")))
            elif p_key == "slope":
                obs_val = soil_indicators.get("slope", 1.5)
            elif p_key == "texture":
                obs_val = soil_indicators.get("texture", "Clay")
            elif p_key in ["caco3", "free_lime"]:
                obs_val = soil_indicators.get("caco3", soil_indicators.get("free_lime", 6.8))
            elif p_key in ["phosphorus", "available_phosphorus"]:
                obs_val = soil_indicators.get("phosphorus", soil_indicators.get("available_phosphorus", 22.5))
            elif p_key in ["potassium", "available_potassium"]:
                obs_val = soil_indicators.get("potassium", soil_indicators.get("available_potassium", 320.0))
            elif p_key == "ec":
                obs_val = soil_indicators.get("ec", 0.85)
            elif p_key == "rainfall":
                r_type = p_def.get("rainfall_type", "annual")
                if r_type == "kharif":
                    obs_val = weather_indicators.get("kharif_rainfall_mm", weather_indicators.get("kharif_rainfall", 520.0))
                elif r_type == "rabi":
                    obs_val = weather_indicators.get("rabi_rainfall_mm", weather_indicators.get("rabi_rainfall", 80.0))
                else:
                    obs_val = weather_indicators.get("annual_rainfall_mm", weather_indicators.get("annual_rainfall", 654.1))

                # Handle irrigation availability
                if p_def.get("notes") and ("irrigation" in p_def.get("notes", "").lower()):
                    if soil_indicators.get("irrigation_available", True) or weather_indicators.get("irrigation_available", True):
                        base_val = obs_val if obs_val is not None else 654.0
                        obs_val = max(base_val, 1550.0)
            elif p_key == "temperature":
                obs_val = weather_indicators.get("mean_temperature_c", weather_indicators.get("mean_temperature", 26.6))
            elif p_key == "humidity":
                obs_val = weather_indicators.get("relative_humidity_pct", weather_indicators.get("relative_humidity", 58.0))
            elif p_key in soil_indicators and soil_indicators[p_key] is not None:
                obs_val = soil_indicators[p_key]

            crit_res = self.base_engine.evaluate_criterion(p_key, p_def, obs_val, data_source=src_label)
            weight = active_weights.get(p_key, float(p_def.get("weight", 0.0)))
            score = crit_res["score"]
            if score is not None:
                weighted_score_sum += (score * weight)
                total_active_weights += weight
            evaluated_criteria.append({**crit_res, "applied_weight": weight})

        if total_active_weights <= 0:
            final_score = 0.0
            final_class = "UNCERTAIN"
        else:
            final_score = round(weighted_score_sum / total_active_weights, 2)
            if final_score >= s1_cutoff:
                final_class = "S1"
            elif final_score >= s2_cutoff:
                final_class = "S2"
            elif final_score >= s3_cutoff:
                final_class = "S3"
            else:
                final_class = "N"

        return {
            "gat_no": str(gat_no),
            "crop_code": clean_code,
            "suitability_score": final_score,
            "suitability_class": final_class,
            "class_code": CLASS_CODE_MAP.get(final_class, 0),
            "evaluated_criteria": evaluated_criteria,
        }

    def evaluate_all_gats(
        self,
        crop_code: str,
        all_soils: Dict[str, Dict[str, Any]],
        weather_indicators: Dict[str, Any],
        weights_override: Optional[Dict[str, float]] = None,
        s1_cutoff: float = 80.0,
        s2_cutoff: float = 60.0,
        s3_cutoff: float = 40.0,
        irrigation_available: bool = True,
    ) -> pd.DataFrame:
        """Evaluates all Gats and returns a DataFrame with scores and classes."""
        rows = []
        w_indicators = {**weather_indicators, "irrigation_available": irrigation_available}
        for gat_no, s_data in all_soils.items():
            soil = {**s_data, "irrigation_available": irrigation_available}
            res = self.evaluate_gat_with_custom_weights(
                crop_code=crop_code,
                soil_indicators=soil,
                weather_indicators=w_indicators,
                weights_override=weights_override,
                s1_cutoff=s1_cutoff,
                s2_cutoff=s2_cutoff,
                s3_cutoff=s3_cutoff,
                gat_no=gat_no,
            )
            rows.append({
                "gat_no": str(gat_no),
                "area_ha": float(s_data.get("area_ha") or 0.0),
                "area_acres": float(s_data.get("area_acres") or 0.0),
                "score": res["suitability_score"],
                "class": res["suitability_class"],
                "class_code": res["class_code"],
            })
        return pd.DataFrame(rows)

    def compute_class_areas(self, df_eval: pd.DataFrame) -> Dict[str, Any]:
        """Calculates area and percentages in S1, S2, S3, N."""
        total_area_ha = df_eval["area_ha"].sum()
        total_gats = len(df_eval)
        summary = {}
        for cls in ["S1", "S2", "S3", "N"]:
            subset = df_eval[df_eval["class"] == cls]
            area_ha = subset["area_ha"].sum()
            count = len(subset)
            summary[cls] = {
                "gat_count": int(count),
                "area_ha": round(float(area_ha), 2),
                "pct_gats": round((count / max(1, total_gats)) * 100.0, 2),
                "pct_area": round((area_ha / max(0.001, total_area_ha)) * 100.0, 2),
            }
        summary["total_area_ha"] = round(float(total_area_ha), 2)
        summary["total_gats"] = int(total_gats)
        return summary

    def compute_class_transition_matrix(
        self,
        df_base: pd.DataFrame,
        df_new: pd.DataFrame
    ) -> Dict[str, Any]:
        """
        Computes 4x4 class transition matrix between baseline and new scenario.
        Returns counts, areas (ha), and percentage transitions.
        """
        merged = df_base[["gat_no", "class", "area_ha"]].merge(
            df_new[["gat_no", "class"]],
            on="gat_no",
            suffixes=("_base", "_new")
        )
        classes = ["S1", "S2", "S3", "N"]
        matrix_counts = {c1: {c2: 0 for c2 in classes} for c1 in classes}
        matrix_area_ha = {c1: {c2: 0.0 for c2 in classes} for c1 in classes}

        for _, row in merged.iterrows():
            c_b = row["class_base"]
            c_n = row["class_new"]
            a = float(row["area_ha"])
            if c_b in classes and c_n in classes:
                matrix_counts[c_b][c_n] += 1
                matrix_area_ha[c_b][c_n] = round(matrix_area_ha[c_b][c_n] + a, 2)

        total_gats = len(merged)
        changed_gats = int((merged["class_base"] != merged["class_new"]).sum())
        changed_area_ha = round(float(merged.loc[merged["class_base"] != merged["class_new"], "area_ha"].sum()), 2)

        return {
            "total_gats": total_gats,
            "changed_gats": changed_gats,
            "changed_pct_gats": round((changed_gats / max(1, total_gats)) * 100.0, 2),
            "changed_area_ha": changed_area_ha,
            "counts": matrix_counts,
            "area_ha": matrix_area_ha,
        }

    def generate_multi_scenarios(
        self,
        crop_code: str,
        all_soils: Dict[str, Dict[str, Any]],
        weather_indicators: Dict[str, Any],
        custom_weights: Optional[Dict[str, float]] = None
    ) -> Dict[str, Any]:
        """
        Generates and compares all multi-scenario weight models requested in Task Section 4:
        1. Equal Weight Scenario
        2. Baseline AHP Scenario
        3. Soil-Dominant Scenario (soil criteria boosted)
        4. Terrain-Dominant Scenario (texture physical aeration boosted)
        5. Water-Dominant Scenario (rainfall & irrigation boosted)
        6. Climate-Dominant Scenario (temp & humidity boosted)
        7. Environmental-Dominant Scenario (balanced climate + soil ecology)
        8. Custom Weight Scenario (optional)
        """
        base_w = self.get_baseline_weights(crop_code)
        crits = list(base_w.keys())
        n = len(crits)

        # 1. Equal weights
        equal_w = {k: round(100.0 / n, 4) for k in crits}

        # Helper to construct and normalize weights
        def build_scenario_weights(boost_keys: List[str], target_boost_total: float = 65.0) -> Dict[str, float]:
            present_boost = [k for k in boost_keys if k in crits]
            other_keys = [k for k in crits if k not in present_boost]
            if not present_boost or not other_keys:
                return copy.deepcopy(base_w)

            boost_per_item = target_boost_total / len(present_boost)
            rem_per_item = (100.0 - target_boost_total) / len(other_keys)

            w = {}
            for k in crits:
                w[k] = boost_per_item if k in present_boost else rem_per_item
            tot = sum(w.values())
            return {k: round((v / tot) * 100.0, 4) for k, v in w.items()}

        # 2. Soil-Dominant (Texture, pH, OC, CaCO3, N, P, K, EC)
        soil_keys = ["texture", "ph", "oc", "caco3", "nitrogen", "phosphorus", "potassium", "ec"]
        soil_w = build_scenario_weights(soil_keys, target_boost_total=75.0)

        # 3. Terrain-Dominant (Texture, Slope, Drainage physical structure)
        terrain_keys = ["texture", "slope", "caco3"]
        terrain_w = build_scenario_weights(terrain_keys, target_boost_total=60.0)

        # 4. Water-Dominant (Rainfall, Irrigation)
        water_keys = ["rainfall"]
        water_w = build_scenario_weights(water_keys, target_boost_total=40.0)

        # 5. Climate-Dominant (Temperature, Humidity, Rainfall)
        climate_keys = ["temperature", "humidity", "rainfall"]
        climate_w = build_scenario_weights(climate_keys, target_boost_total=50.0)

        # 6. Environmental-Dominant (Balanced soil ecology + weather)
        env_keys = ["oc", "ph", "rainfall", "temperature"]
        env_w = build_scenario_weights(env_keys, target_boost_total=60.0)

        scenario_defs = [
            ("baseline", "Existing Baseline Scenario", "Original project AHP expert weights", base_w),
            ("equal", "Equal Weight Scenario", "All parameters assigned uniform weight (1/n)", equal_w),
            ("soil_dominant", "Soil-Dominant Scenario", "Increased weight on physical/chemical soil criteria (75%)", soil_w),
            ("terrain_dominant", "Terrain-Dominant Scenario", "Increased weight on physical soil drainage and relief (60%)", terrain_w),
            ("water_dominant", "Water-Dominant Scenario", "Increased weight on rainfall & water availability (40%)", water_w),
            ("climate_dominant", "Climate-Dominant Scenario", "Increased weight on thermal and moisture climate factors (50%)", climate_w),
            ("environmental_dominant", "Environmental-Dominant Scenario", "Balanced ecological and soil-carbon conservation weighting (60%)", env_w),
        ]

        if custom_weights:
            tot_c = sum(custom_weights.values())
            norm_c = {k: round((v / max(0.001, tot_c)) * 100.0, 4) for k, v in custom_weights.items()}
            scenario_defs.append(("custom", "Custom User Scenario", "User manually defined weight distribution", norm_c))

        # Evaluate baseline first for delta comparisons
        df_base = self.evaluate_all_gats(crop_code, all_soils, weather_indicators, weights_override=base_w)
        base_scores = df_base["score"].values
        base_summary = self.compute_class_areas(df_base)

        results = []
        for s_id, s_name, s_desc, w_dict in scenario_defs:
            df_s = self.evaluate_all_gats(crop_code, all_soils, weather_indicators, weights_override=w_dict)
            s_scores = df_s["score"].values
            s_summary = self.compute_class_areas(df_s)

            # Score changes
            delta_s = s_scores - base_scores
            mean_delta = round(float(np.mean(delta_s)), 2)
            max_delta = round(float(np.max(np.abs(delta_s))), 2)

            # Spearman rank correlation vs baseline
            corr, p_val = stats.spearmanr(base_scores, s_scores)
            spearman_rho = round(float(corr), 4) if not np.isnan(corr) else 1.0

            # Class transition matrix
            transition = self.compute_class_transition_matrix(df_base, df_s)

            results.append({
                "scenario_id": s_id,
                "name": s_name,
                "description": s_desc,
                "weights": w_dict,
                "class_summary": s_summary,
                "mean_score": round(float(np.mean(s_scores)), 2),
                "score_std": round(float(np.std(s_scores)), 2),
                "mean_delta_score": mean_delta,
                "max_delta_score": max_delta,
                "spearman_rho": spearman_rho,
                "spearman_p_value": round(float(p_val), 6) if not np.isnan(p_val) else 0.0,
                "transition": transition,
            })

        return {
            "crop_code": crop_code,
            "total_scenarios": len(results),
            "baseline_summary": base_summary,
            "scenarios": results,
        }

    def run_oat_analysis(
        self,
        crop_code: str,
        all_soils: Dict[str, Dict[str, Any]],
        weather_indicators: Dict[str, Any],
        deltas: List[float] = [-20.0, -15.0, -10.0, -5.0, 0.0, 5.0, 10.0, 15.0, 20.0],
        is_percentage_points: bool = True
    ) -> Tuple[pd.DataFrame, Dict[str, Any]]:
        """
        Executes One-At-A-Time (OAT) Sensitivity Analysis across perturbation levels:
        -20, -15, -10, -5, baseline, +5, +10, +15, +20.
        Uses exact proportional redistribution w_i' = w_i * (1 - w_j') / (1 - w_j).
        """
        base_weights = self.get_baseline_weights(crop_code)
        df_baseline = self.evaluate_all_gats(crop_code, all_soils, weather_indicators, weights_override=base_weights)
        baseline_summary = self.compute_class_areas(df_baseline)
        total_area = baseline_summary["total_area_ha"]
        total_gats = baseline_summary["total_gats"]

        records = []
        for crit, w_orig in base_weights.items():
            for d in deltas:
                adj_weights = self.adjust_weights_oat(
                    base_weights, crit, d, is_percentage_points=is_percentage_points
                )
                df_run = self.evaluate_all_gats(crop_code, all_soils, weather_indicators, weights_override=adj_weights)
                run_summary = self.compute_class_areas(df_run)

                # Parcel-level changes relative to baseline
                merged = df_baseline[["gat_no", "class", "score", "area_ha"]].merge(
                    df_run[["gat_no", "class", "score"]],
                    on="gat_no",
                    suffixes=("_base", "_new")
                )
                changed_mask = merged["class_base"] != merged["class_new"]
                changed_gats = int(changed_mask.sum())
                changed_area_ha = float(merged.loc[changed_mask, "area_ha"].sum())
                pct_area_affected = round((changed_area_ha / max(0.001, total_area)) * 100.0, 2)
                mean_score_delta = round(float((merged["score_new"] - merged["score_base"]).mean()), 2)
                max_score_delta = round(float((merged["score_new"] - merged["score_base"]).abs().max()), 2)

                records.append({
                    "crop_code": crop_code,
                    "criterion": crit,
                    "delta_pp": d if is_percentage_points else round(w_orig * d / 100.0, 2),
                    "original_weight": round(w_orig, 2),
                    "modified_weight": round(adj_weights[crit], 2),
                    "weight_change_abs": round(adj_weights[crit] - w_orig, 2),
                    "s1_area_ha": run_summary["S1"]["area_ha"],
                    "s1_pct_area": run_summary["S1"]["pct_area"],
                    "s2_area_ha": run_summary["S2"]["area_ha"],
                    "s2_pct_area": run_summary["S2"]["pct_area"],
                    "s3_area_ha": run_summary["S3"]["area_ha"],
                    "s3_pct_area": run_summary["S3"]["pct_area"],
                    "n_area_ha": run_summary["N"]["area_ha"],
                    "n_pct_area": run_summary["N"]["pct_area"],
                    "changed_gats_count": changed_gats,
                    "pct_gats_changed": round((changed_gats / max(1, total_gats)) * 100.0, 2),
                    "changed_area_ha": round(changed_area_ha, 2),
                    "pct_area_affected": pct_area_affected,
                    "mean_score_delta": mean_score_delta,
                    "max_score_delta": max_score_delta,
                    "weights_json": json.dumps(adj_weights)
                })

        df_oat = pd.DataFrame(records)
        return df_oat, baseline_summary

    def run_monte_carlo_analysis(
        self,
        crop_code: str,
        all_soils: Dict[str, Dict[str, Any]],
        weather_indicators: Dict[str, Any],
        num_simulations: int = 1000,
        uncertainty_cv: float = 0.20,
        random_seed: int = 42
    ) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
        """
        Executes Monte Carlo Weight Sensitivity Analysis (1,000+ simulations).
        Uses Dirichlet distribution centered on original AHP weights.
        Calculates:
        - Mean suitability score
        - Standard deviation of suitability scores
        - Min and max scores
        - Suitability Stability Index (SSI) = (simulations retaining baseline class / total simulations) * 100
        - Class transitions and Shannon entropy
        """
        np.random.seed(random_seed)
        base_weights = self.get_baseline_weights(crop_code)
        criteria = list(base_weights.keys())
        w0 = np.array([base_weights[k] for k in criteria], dtype=np.float64)
        w0_norm = w0 / np.sum(w0)

        # Calibrate Dirichlet concentration parameter
        mean_w = np.mean(w0_norm)
        concentration = max(20.0, (1.0 - mean_w) / (mean_w * (uncertainty_cv ** 2)))
        alphas = w0_norm * concentration

        simulated_weights = np.random.dirichlet(alphas, size=num_simulations)

        # Baseline evaluation
        df_base = self.evaluate_all_gats(crop_code, all_soils, weather_indicators, weights_override=base_weights)
        gat_nos = df_base["gat_no"].tolist()
        base_classes = df_base["class"].tolist()
        base_scores = df_base["score"].tolist()
        areas_ha = df_base["area_ha"].values

        # Precompute criterion scores for fast matrix multiplication
        num_gats = len(gat_nos)
        num_crits = len(criteria)
        gat_crit_matrix = np.zeros((num_gats, num_crits), dtype=np.float32)

        crop_def = self.crops_def.get(crop_code.lower())
        param_defs = crop_def.get("parameters", {})
        w_indicators = {**weather_indicators, "irrigation_available": True}

        for g_idx, g_no in enumerate(gat_nos):
            soil = {**all_soils[g_no], "irrigation_available": True}
            for c_idx, c_key in enumerate(criteria):
                p_def = param_defs[c_key]
                obs_val = None
                if c_key == "nitrogen":
                    raw_n = soil.get("available_nitrogen", soil.get("nitrogen"))
                    obs_val = round(raw_n * 20.0, 1) if (raw_n is not None and raw_n < 50.0) else (raw_n or 165.0)
                elif c_key == "ph":
                    obs_val = soil.get("ph")
                elif c_key == "oc":
                    obs_val = soil.get("soc", soil.get("organic_carbon", soil.get("oc")))
                elif c_key == "slope":
                    obs_val = soil.get("slope", 1.5)
                elif c_key == "texture":
                    obs_val = soil.get("texture", "Clay")
                elif c_key in ["caco3", "free_lime"]:
                    obs_val = soil.get("caco3", soil.get("free_lime", 6.8))
                elif c_key in ["phosphorus", "available_phosphorus"]:
                    obs_val = soil.get("phosphorus", 22.5)
                elif c_key in ["potassium", "available_potassium"]:
                    obs_val = soil.get("potassium", 320.0)
                elif c_key == "ec":
                    obs_val = soil.get("ec", 0.85)
                elif c_key == "rainfall":
                    obs_val = 1550.0
                elif c_key == "temperature":
                    obs_val = w_indicators.get("mean_temperature_c", 26.6)
                elif c_key == "humidity":
                    obs_val = w_indicators.get("relative_humidity_pct", 58.0)
                else:
                    obs_val = soil.get(c_key)

                crit_res = self.base_engine.evaluate_criterion(c_key, p_def, obs_val)
                gat_crit_matrix[g_idx, c_idx] = crit_res["score"] if crit_res["score"] is not None else 50.0

        # Matrix multiply: scores (num_gats, num_simulations)
        all_sim_scores = np.dot(gat_crit_matrix, simulated_weights.T)

        # Classify into S1 (>=80), S2 (>=60), S3 (>=40), N (<40)
        all_sim_classes = np.where(all_sim_scores >= 80.0, 1,
                           np.where(all_sim_scores >= 60.0, 2,
                           np.where(all_sim_scores >= 40.0, 3, 4)))

        # 1. Simulation Run Summary Records
        sim_records = []
        total_village_area = np.sum(areas_ha)
        for s_idx in range(num_simulations):
            sim_classes_s = all_sim_classes[:, s_idx]
            sim_scores_s = all_sim_scores[:, s_idx]

            s1_area = float(np.sum(areas_ha[sim_classes_s == 1]))
            s2_area = float(np.sum(areas_ha[sim_classes_s == 2]))
            s3_area = float(np.sum(areas_ha[sim_classes_s == 3]))
            n_area = float(np.sum(areas_ha[sim_classes_s == 4]))

            sim_weights = simulated_weights[s_idx]
            sim_records.append({
                "simulation_id": s_idx + 1,
                "crop_code": crop_code,
                "mean_village_score": round(float(np.mean(sim_scores_s)), 2),
                "s1_area_ha": round(s1_area, 2),
                "s1_pct_area": round((s1_area / total_village_area) * 100.0, 2),
                "s2_area_ha": round(s2_area, 2),
                "s2_pct_area": round((s2_area / total_village_area) * 100.0, 2),
                "s3_area_ha": round(s3_area, 2),
                "s3_pct_area": round((s3_area / total_village_area) * 100.0, 2),
                "n_area_ha": round(n_area, 2),
                "n_pct_area": round((n_area / total_village_area) * 100.0, 2),
                **{f"w_{c}": round(float(sim_weights[c_i] * 100.0), 2) for c_i, c in enumerate(criteria)}
            })
        df_sim_runs = pd.DataFrame(sim_records)

        # 2. Gat-Level Sensitivity & Occurrence Statistics (SSI & Transitions)
        gat_records = []
        base_code_arr = np.array([CLASS_CODE_MAP[c] for c in base_classes])

        for g_idx in range(num_gats):
            classes_g = all_sim_classes[g_idx, :]
            scores_g = all_sim_scores[g_idx, :]

            count_s1 = int(np.sum(classes_g == 1))
            count_s2 = int(np.sum(classes_g == 2))
            count_s3 = int(np.sum(classes_g == 3))
            count_n = int(np.sum(classes_g == 4))

            pct_s1 = round((count_s1 / num_simulations) * 100.0, 2)
            pct_s2 = round((count_s2 / num_simulations) * 100.0, 2)
            pct_s3 = round((count_s3 / num_simulations) * 100.0, 2)
            pct_n = round((count_n / num_simulations) * 100.0, 2)

            counts = np.array([count_s1, count_s2, count_s3, count_n])
            modal_code = int(np.argmax(counts) + 1)
            modal_class = CODE_TO_CLASS[modal_code]
            modal_frequency_pct = round((np.max(counts) / num_simulations) * 100.0, 2)

            base_code = base_code_arr[g_idx]
            base_class = base_classes[g_idx]
            
            # Suitability Stability Index (SSI)
            ssi_pct = round((np.sum(classes_g == base_code) / num_simulations) * 100.0, 2)
            class_change_pct = round(100.0 - ssi_pct, 2)

            # Shannon Entropy of suitability class distribution
            probs = counts / float(num_simulations)
            probs = probs[probs > 0]
            entropy = float(-np.sum(probs * np.log2(probs)))
            max_entropy = np.log2(4.0)
            normalized_entropy = round(float((entropy / max_entropy) * 100.0), 2)

            score_mean = round(float(np.mean(scores_g)), 2)
            score_std = round(float(np.std(scores_g)), 2)
            score_min = round(float(np.min(scores_g)), 2)
            score_max = round(float(np.max(scores_g)), 2)

            # Project-defined interpretation categories
            if ssi_pct >= 90.0:
                sens_category = "High Stability (Robust)"
            elif ssi_pct >= 65.0:
                sens_category = "Moderate Stability"
            else:
                sens_category = "Low Stability (Highly Sensitive)"

            gat_records.append({
                "crop_code": crop_code,
                "gat_no": gat_nos[g_idx],
                "area_ha": round(float(areas_ha[g_idx]), 2),
                "baseline_class": base_class,
                "baseline_score": round(float(base_scores[g_idx]), 2),
                "modal_class": modal_class,
                "modal_frequency_pct": modal_frequency_pct,
                "ssi_pct": ssi_pct,
                "baseline_retention_pct": ssi_pct,
                "class_change_pct": class_change_pct,
                "s1_pct": pct_s1,
                "s2_pct": pct_s2,
                "s3_pct": pct_s3,
                "n_pct": pct_n,
                "score_mean": score_mean,
                "score_std": score_std,
                "score_min": score_min,
                "score_max": score_max,
                "uncertainty_entropy_pct": normalized_entropy,
                "sensitivity_category": sens_category,
            })
        df_gat_stats = pd.DataFrame(gat_records)

        # 3. Spearman Rank Correlation
        spearman_corrs = {}
        village_mean_scores = df_sim_runs["mean_village_score"].values
        for c_i, c in enumerate(criteria):
            w_samples = simulated_weights[:, c_i]
            corr, p_val = stats.spearmanr(w_samples, village_mean_scores)
            spearman_corrs[c] = {
                "criterion": c,
                "spearman_rho": round(float(corr), 4) if not np.isnan(corr) else 0.0,
                "p_value": round(float(p_val), 6) if not np.isnan(p_val) else 1.0,
                "std_score_impact": round(float(np.std(gat_crit_matrix[:, c_i])), 2),
            }

        return df_sim_runs, df_gat_stats, spearman_corrs
