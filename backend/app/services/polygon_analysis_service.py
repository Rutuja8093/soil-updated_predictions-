# -*- coding: utf-8 -*-
"""Polygon & Gat-Wise Soil, Crop Suitability, and Market Pricing Analysis Service.
Provides dynamic raster zonal extraction for custom drawn farm polygons or cadastral Gats,
evaluates all 7 crops via ICAR/MPKV suitability criteria, and fetches live Pune APMC market pricing.
"""
import math
import json
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timezone, timedelta

import numpy as np
from PIL import Image
import tifffile
from shapely.geometry import Polygon, MultiPolygon, Point, shape
from sqlalchemy.orm import Session
from sqlalchemy import and_, func

from app.gis.gat_soil_extractor import gat_soil_extractor
from app.gis.crop_suitability_engine import crop_suitability_engine
from app.gis.weather_processor import weather_processor
from app.services.soil_model_service import soil_model_service, TARGET_CONFIG
from app.services.soil_interpretation import (
    SOIL_THRESHOLDS,
    interpret_parameter,
    normalize_texture_fractions,
    classify_usda_texture,
)
from app.services.recommendation_engine import (
    get_concise_parameter_recommendation,
    evaluate_parameter_recommendation,
)

logger = logging.getLogger(__name__)
IST = timezone(timedelta(hours=5, minutes=30))

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
GEOTIFF_DIR = PROJECT_ROOT / "frontend" / "public" / "data" / "geotiffs"
GEOJSON_FILE = PROJECT_ROOT / "frontend" / "public" / "data" / "malegaon_plots.geojson"

# Maps SoilModelService target names -> GeoTIFF filenames in public/data/geotiffs
TARGET_GEOTIFF_MAP: Dict[str, Tuple[str, float, float]] = {
    "pH": ("Soil_pH_predicted_15m.tif", 4.5, 9.8),
    "OC_percent": ("Soil_SOC_predicted_percent.tif", 0.15, 2.5),
    "SOM_percent": ("Soil_SOM_predicted_percent.tif", 0.25, 4.3),
    "N_kg_ha": ("Soil_Available_Nitrogen_kg_ha.tif", 50.0, 600.0),
    "P_kg_ha": ("Soil_Available_Phosphorus_kg_ha.tif", 4.0, 80.0),
    "K_kg_ha": ("Soil_Available_Potassium_kg_ha.tif", 80.0, 1500.0),
    "CaCO3_percent": ("Soil_CaCO3_FreeLime_percent.tif", 0.5, 35.0),
    "EC_dS_m": ("Soil_EC_predicted_dS_m.tif", 0.05, 4.0),
    "moisture_bulk_density_g_cm3": ("Soil_BulkDensity_g_cm3.tif", 0.9, 1.85),
    "Fe_mg_kg": ("Soil_Iron_Fe_mg_kg.tif", 0.2, 18.0),
    "Mn_mg_kg": ("Soil_Manganese_Mn_mg_kg.tif", 0.2, 20.0),
    "Zn_mg_kg": ("Soil_Zinc_Zn_mg_kg.tif", 0.1, 5.0),
    "Cu_mg_kg": ("Soil_Copper_Cu_mg_kg.tif", 0.1, 6.0),
    "Sand_percent": ("Soil_Sand_percent.tif", 0.0, 100.0),
    "Silt_percent": ("Soil_Silt_percent.tif", 0.0, 100.0),
    "Clay_percent": ("Soil_Clay_percent.tif", 0.0, 100.0),
}

CROP_YIELD_AND_COST_BENCHMARKS: Dict[str, Dict[str, Any]] = {
    "sugarcane": {
        "code": "SUGARCANE",
        "name_en": "Sugarcane (Us)",
        "name_mr": "ऊस",
        "yield_range_en": "45–55 Tonnes/Ac",
        "yield_range_mr": "४५–५५ टन/एकर",
        "expected_yield_per_ac": 40.5,  # Tonnes/Ac (100 T/Ha = 40.47 T/Ac)
        "yield_unit": "Tonne",
        "cost_a2fl_per_ac": 47750.0,    # 118,000 Rs/Ha
        "cost_c2_per_ac": 70820.0,      # 175,000 Rs/Ha
        "fallback_price": 3400.0,       # Rs/Tonne (APMC / Mill FRP)
        "price_min": 3150.0,
        "price_max": 3650.0,
        "price_unit": "Ton",
        "price_unit_mr": "टन",
        "price_scale_to_yield": 1.0,    # Price is already per Tonne
    },
    "onion": {
        "code": "ONION",
        "name_en": "Rabi Onion (Kanda)",
        "name_mr": "रब्बी कांदा",
        "yield_range_en": "12–15 Tonnes/Ac",
        "yield_range_mr": "१२–१५ टन/एकर",
        "expected_yield_per_ac": 8.5,   # Tonnes/Ac = 85 Qtl/Ac
        "yield_unit": "Tonne",
        "cost_a2fl_per_ac": 35612.0,    # 88,000 Rs/Ha
        "cost_c2_per_ac": 53418.0,      # 132,000 Rs/Ha
        "fallback_price": 2400.0,       # Rs/Qtl (Pune APMC)
        "price_min": 1000.0,
        "price_max": 3800.0,
        "price_unit": "Qtl",
        "price_unit_mr": "क्विंटल",
        "price_scale_to_yield": 10.0,   # 1 Tonne = 10 Qtl
    },
    "pomegranate": {
        "code": "POMEGRANATE",
        "name_en": "Pomegranate (Dalimb)",
        "name_mr": "डाळिंब",
        "yield_range_en": "7.5–9.0 Tonnes/Ac",
        "yield_range_mr": "७.५–९.० टन/एकर",
        "expected_yield_per_ac": 4.85,  # Tonnes/Ac = 48.5 Qtl/Ac
        "yield_unit": "Tonne",
        "cost_a2fl_per_ac": 58679.0,    # 145,000 Rs/Ha
        "cost_c2_per_ac": 89031.0,      # 220,000 Rs/Ha
        "fallback_price": 6500.0,       # Rs/Qtl (Pune APMC)
        "price_min": 2000.0,
        "price_max": 11000.0,
        "price_unit": "Qtl",
        "price_unit_mr": "क्विंटल",
        "price_scale_to_yield": 10.0,
    },
    "tomato": {
        "code": "TOMATO",
        "name_en": "Tomato (Tomato)",
        "name_mr": "टोमॅटो",
        "yield_range_en": "18–22 Tonnes/Ac",
        "yield_range_mr": "१८–२२ टन/एकर",
        "expected_yield_per_ac": 13.75, # Tonnes/Ac = 137.5 Qtl/Ac
        "yield_unit": "Tonne",
        "cost_a2fl_per_ac": 38445.0,    # 95,000 Rs/Ha
        "cost_c2_per_ac": 57465.0,      # 142,000 Rs/Ha
        "fallback_price": 1000.0,       # Rs/Qtl (Pune APMC)
        "price_min": 600.0,
        "price_max": 1400.0,
        "price_unit": "Qtl",
        "price_unit_mr": "क्विंटल",
        "price_scale_to_yield": 10.0,
    },
    "maize": {
        "code": "MAIZE",
        "name_en": "Maize (Maka)",
        "name_mr": "मका",
        "yield_range_en": "22–26 Quintals/Ac",
        "yield_range_mr": "२२–२६ क्विंटल/एकर",
        "expected_yield_per_ac": 2.1,   # Tonnes/Ac = 21 Qtl/Ac
        "yield_unit": "Tonne",
        "cost_a2fl_per_ac": 12950.0,    # 32,000 Rs/Ha
        "cost_c2_per_ac": 19830.0,      # 49,000 Rs/Ha
        "fallback_price": 1250.0,       # Rs/Qtl (Pune APMC)
        "price_min": 1000.0,
        "price_max": 1500.0,
        "price_unit": "Qtl",
        "price_unit_mr": "क्विंटल",
        "price_scale_to_yield": 10.0,
    },
    "soybean": {
        "code": "SOYBEAN",
        "name_en": "Soybean (Soyabean)",
        "name_mr": "सोयाबीन",
        "yield_range_en": "10–12 Quintals/Ac",
        "yield_range_mr": "१०–१२ क्विंटल/एकर",
        "expected_yield_per_ac": 0.71,  # Tonnes/Ac = 7.1 Qtl/Ac
        "yield_unit": "Tonne",
        "cost_a2fl_per_ac": 11129.0,    # 27,500 Rs/Ha
        "cost_c2_per_ac": 16592.0,      # 41,000 Rs/Ha
        "fallback_price": 4400.0,       # Rs/Qtl (Pune APMC)
        "price_min": 4100.0,
        "price_max": 4700.0,
        "price_unit": "Qtl",
        "price_unit_mr": "क्विंटल",
        "price_scale_to_yield": 10.0,
    },
    "banana": {
        "code": "BANANA",
        "name_en": "Banana (Keli)",
        "name_mr": "केळी",
        "yield_range_en": "32–38 Tonnes/Ac",
        "yield_range_mr": "३२–३८ टन/एकर",
        "expected_yield_per_ac": 26.3,  # Tonnes/Ac = 263 Qtl/Ac
        "yield_unit": "Tonne",
        "cost_a2fl_per_ac": 54632.0,    # 135,000 Rs/Ha
        "cost_c2_per_ac": 78914.0,      # 195,000 Rs/Ha
        "fallback_price": 1250.0,       # Rs/Qtl (Pune APMC)
        "price_min": 500.0,
        "price_max": 2000.0,
        "price_unit": "Qtl",
        "price_unit_mr": "क्विंटल",
        "price_scale_to_yield": 10.0,
    },
}

_RASTER_MEMORY_CACHE: Dict[str, Tuple[np.ndarray, Tuple[float, float, float, float], Tuple[float, float]]] = {}
_GEOJSON_CACHE: Optional[Dict[str, Any]] = None


def calculate_geodesic_area_latlng(lat_lngs: List[List[float]]) -> Dict[str, float]:
    """Calculate polygon geodesic area in sq meters, hectares, acres, and gunthas."""
    if not lat_lngs or len(lat_lngs) < 3:
        return {"sq_m": 0.0, "area_ha": 0.0, "area_acres": 0.0, "area_gunthas": 0.0}

    radius = 6378137.0
    d2r = math.pi / 180.0
    total = 0.0
    n = len(lat_lngs)
    for i in range(n):
        p1 = lat_lngs[i]
        p2 = lat_lngs[(i + 1) % n]
        total += (p2[1] * d2r - p1[1] * d2r) * (
            2.0 + math.sin(p1[0] * d2r) + math.sin(p2[0] * d2r)
        )

    sq_m = abs((total * radius * radius) / 2.0)
    ha = sq_m / 10000.0
    acres = sq_m / 4046.8564224
    gunthas = acres * 40.0
    return {
        "sq_m": round(sq_m, 1),
        "area_ha": round(ha, 3),
        "area_acres": round(acres, 2),
        "area_gunthas": round(gunthas, 1),
    }


def _load_geotiff(filename: str) -> Optional[Tuple[np.ndarray, Tuple[float, float, float, float], Tuple[float, float]]]:
    """Load an LZW-compressed GeoTIFF using PIL + tifffile georeferencing tags."""
    if filename in _RASTER_MEMORY_CACHE:
        return _RASTER_MEMORY_CACHE[filename]

    fpath = GEOTIFF_DIR / filename
    if not fpath.exists():
        return None

    try:
        with tifffile.TiffFile(fpath) as tif:
            tags = tif.pages[0].tags
            scale = tags["ModelPixelScaleTag"].value
            tie = tags["ModelTiepointTag"].value
        arr = np.array(Image.open(fpath), dtype=np.float32)
        arr[arr < -1000] = np.nan
        west, north = float(tie[3]), float(tie[4])
        sx, sy = float(scale[0]), float(scale[1])
        east = west + arr.shape[1] * sx
        south = north - arr.shape[0] * sy
        entry = (arr, (west, south, east, north), (sx, sy))
        _RASTER_MEMORY_CACHE[filename] = entry
        return entry
    except Exception as e:
        logger.warning(f"Failed loading GeoTIFF {filename}: {e}")
        return None


def _sample_polygon_raster_mean(filename: str, poly: Polygon) -> Optional[float]:
    """Compute zonal mean of valid raster cells inside a Shapely Polygon (fallback to centroid pixel)."""
    loaded = _load_geotiff(filename)
    if not loaded or poly.is_empty:
        return None

    arr, (west, south, east, north), (sx, sy) = loaded
    minx, miny, maxx, maxy = poly.bounds
    if maxx < west or minx > east or maxy < south or miny > north:
        return None

    c_min = max(0, int((minx - west) / sx))
    c_max = min(arr.shape[1], int((maxx - west) / sx) + 1)
    r_min = max(0, int((north - maxy) / sy))
    r_max = min(arr.shape[0], int((north - miny) / sy) + 1)

    vals = []
    for r in range(r_min, r_max):
        py = north - (r + 0.5) * sy
        for c in range(c_min, c_max):
            px = west + (c + 0.5) * sx
            if poly.contains(Point(px, py)):
                v = float(arr[r, c])
                if np.isfinite(v):
                    vals.append(v)

    if vals:
        return float(np.mean(vals))

    # Centroid pixel fallback if drawn polygon is smaller than 15m cell
    cx, cy = poly.centroid.x, poly.centroid.y
    col = int((cx - west) / sx)
    row = int((north - cy) / sy)
    if 0 <= row < arr.shape[0] and 0 <= col < arr.shape[1]:
        v = float(arr[row, col])
        if np.isfinite(v):
            return v
    return None


def get_gat_geojson_feature(gat_no: str) -> Optional[Dict[str, Any]]:
    """Find feature for a Gat number in malegaon_plots.geojson."""
    global _GEOJSON_CACHE
    if _GEOJSON_CACHE is None and GEOJSON_FILE.exists():
        try:
            _GEOJSON_CACHE = json.loads(GEOJSON_FILE.read_text(encoding="utf-8"))
        except Exception as e:
            logger.warning(f"Could not read {GEOJSON_FILE}: {e}")
            _GEOJSON_CACHE = {"features": []}

    clean = str(gat_no).strip().lower().replace("gat", "").strip()
    clean_digits = "".join(c for c in clean if c.isdigit()) or clean

    for f in (_GEOJSON_CACHE or {}).get("features", []):
        p_gat = str(f.get("properties", {}).get("gat_no", "")).strip().lower()
        p_digits = "".join(c for c in p_gat if c.isdigit()) or p_gat
        if p_gat == clean or p_digits == clean_digits:
            return f
    return None


class PolygonAnalysisService:
    """Computes polygon-wise & Gat-wise Soil Health, Crop Suitability, and Market Pricing."""

    def extract_indicators(
        self,
        gat_no: str,
        polygon_coords: Optional[List[List[float]]] = None,
    ) -> Dict[str, Any]:
        """Extract calibrated soil indicators for a Gat or custom polygon inside the Gat."""
        clean_gat = "".join(c for c in str(gat_no) if c.isdigit()) or str(gat_no).strip()
        gat_feat = get_gat_geojson_feature(clean_gat)
        gat_props = gat_feat.get("properties", {}) if gat_feat else {}

        # Base authoritative soil indicators from Gat extractor (Nov 26 calibrated CSV + GeoJSON)
        gat_soil = gat_soil_extractor.get_soil_indicators_for_gat(clean_gat) or {}
        model_pred = soil_model_service.get_or_predict_gat(clean_gat)
        base_targets = dict(model_pred.get("targets", {}))

        gat_area_ha = float(gat_props.get("area_ha") or gat_soil.get("area_ha") or 3.92)
        gat_area_acres = float(gat_props.get("area_acres") or gat_soil.get("area_acres") or round(gat_area_ha * 2.47105, 2))
        village = str(gat_props.get("village") or gat_soil.get("village") or "Malegaon Kh.")

        is_custom_polygon = bool(polygon_coords and len(polygon_coords) >= 3)
        eval_poly: Optional[Polygon] = None
        gat_poly: Optional[Polygon] = None

        if gat_feat and gat_feat.get("geometry"):
            try:
                g_shape = shape(gat_feat["geometry"])
                if isinstance(g_shape, MultiPolygon):
                    gat_poly = max(g_shape.geoms, key=lambda g: g.area)
                elif isinstance(g_shape, Polygon):
                    gat_poly = g_shape
            except Exception:
                pass

        area_ha = gat_area_ha
        area_acres = gat_area_acres
        area_gunthas = round(area_acres * 40.0, 1)
        centroid = gat_props.get("centroid") or gat_soil.get("centroid")
        bounds = gat_props.get("bounds") or gat_soil.get("bounds")

        if is_custom_polygon:
            try:
                ring = [(float(pt[1]), float(pt[0])) for pt in polygon_coords]  # [lng, lat]
                if ring[0] != ring[-1]:
                    ring.append(ring[0])
                eval_poly = Polygon(ring)
                if not eval_poly.is_valid:
                    from shapely.validation import make_valid
                    eval_poly = make_valid(eval_poly)
                area_info = calculate_geodesic_area_latlng(polygon_coords)
                if area_info["area_ha"] > 0:
                    area_ha = area_info["area_ha"]
                    area_acres = area_info["area_acres"]
                    area_gunthas = area_info["area_gunthas"]
                centroid = [round(eval_poly.centroid.x, 6), round(eval_poly.centroid.y, 6)]
                bounds = list(eval_poly.bounds)
            except Exception as e:
                logger.warning(f"Invalid custom polygon geometry: {e}")
                is_custom_polygon = False
                eval_poly = None

        # Clone base values from Gat calibrated model
        def _base_val(t_key: str, soil_key: str, default_v: float) -> float:
            if t_key in base_targets and base_targets[t_key].get("value") is not None:
                return float(base_targets[t_key]["value"])
            if soil_key in gat_soil and gat_soil[soil_key] is not None:
                return float(gat_soil[soil_key])
            return default_v

        resolved = {
            "pH": _base_val("pH", "ph", 8.19),
            "OC_percent": _base_val("OC_percent", "soc", 0.58),
            "SOM_percent": _base_val("SOM_percent", "som", 1.00),
            "N_kg_ha": _base_val("N_kg_ha", "nitrogen", 202.0),
            "P_kg_ha": _base_val("P_kg_ha", "phosphorus", 28.0),
            "K_kg_ha": _base_val("K_kg_ha", "potassium", 410.0),
            "CaCO3_percent": _base_val("CaCO3_percent", "caco3", 6.5),
            "EC_dS_m": _base_val("EC_dS_m", "ec", 0.55),
            "moisture_bulk_density_g_cm3": _base_val("moisture_bulk_density_g_cm3", "bd", 1.15),
            "Fe_mg_kg": _base_val("Fe_mg_kg", "iron", 4.8),
            "Mn_mg_kg": _base_val("Mn_mg_kg", "manganese", 8.5),
            "Zn_mg_kg": _base_val("Zn_mg_kg", "zinc", 0.78),
            "Cu_mg_kg": _base_val("Cu_mg_kg", "copper", 2.1),
            "Sand_percent": _base_val("Sand_percent", "sand", 68.0),
            "Silt_percent": _base_val("Silt_percent", "silt", 10.5),
            "Clay_percent": _base_val("Clay_percent", "clay", 21.5),
        }

        # Apply true spatial polygon offset relative to enclosing Gat when a custom polygon is provided
        if is_custom_polygon and eval_poly is not None:
            for t_name, (tif_file, min_clamp, max_clamp) in TARGET_GEOTIFF_MAP.items():
                poly_mean = _sample_polygon_raster_mean(tif_file, eval_poly)
                if poly_mean is not None:
                    gat_mean = _sample_polygon_raster_mean(tif_file, gat_poly) if gat_poly is not None else None
                    base_val = resolved.get(t_name, poly_mean)
                    if gat_mean is not None and np.isfinite(gat_mean):
                        adjusted = base_val + (poly_mean - gat_mean)
                    else:
                        adjusted = poly_mean
                    adjusted = float(np.clip(adjusted, min_clamp, max_clamp))
                    resolved[t_name] = round(adjusted, 2)

            # Re-derive SOM & Total Carbon smoothly if OC shifted
            resolved["SOM_percent"] = round(resolved["OC_percent"] * 1.724, 2)

        resolved["total_carbon_percent"] = round(resolved["OC_percent"] * 1.1, 2)

        # Distribute any deviation from 100% equally across Sand, Silt, Clay so total == 100.00%
        s_norm, si_norm, c_norm = normalize_texture_fractions(
            resolved["Sand_percent"], resolved["Silt_percent"], resolved["Clay_percent"], precision=2
        )
        resolved["Sand_percent"] = s_norm
        resolved["Silt_percent"] = si_norm
        resolved["Clay_percent"] = c_norm

        texture_val = classify_usda_texture(s_norm, si_norm, c_norm)

        suitability_indicators = {
            "gat_no": clean_gat,
            "village": village,
            "area_ha": round(area_ha, 2),
            "area_acres": round(area_acres, 2),
            "area_gunthas": round(area_gunthas, 1),
            "centroid": centroid,
            "bounds": bounds,
            "ph": resolved["pH"],
            "soc": resolved["OC_percent"],
            "som": resolved["SOM_percent"],
            "nitrogen": resolved["N_kg_ha"],
            "phosphorus": resolved["P_kg_ha"],
            "potassium": resolved["K_kg_ha"],
            "caco3": resolved["CaCO3_percent"],
            "ec": resolved["EC_dS_m"],
            "bd": resolved["moisture_bulk_density_g_cm3"],
            "iron": resolved["Fe_mg_kg"],
            "manganese": resolved["Mn_mg_kg"],
            "zinc": resolved["Zn_mg_kg"],
            "copper": resolved["Cu_mg_kg"],
            "sand": resolved["Sand_percent"],
            "silt": resolved["Silt_percent"],
            "clay": resolved["Clay_percent"],
            "slope": float(gat_soil.get("slope", 1.5)),
            "texture": texture_val,
            "is_custom_polygon": is_custom_polygon,
        }

        return {
            "gat_no": clean_gat,
            "village": village,
            "is_custom_polygon": is_custom_polygon,
            "polygon_coords": polygon_coords if is_custom_polygon else None,
            "area_ha": round(area_ha, 2),
            "area_acres": round(area_acres, 2),
            "area_gunthas": round(area_gunthas, 1),
            "centroid": centroid,
            "bounds": bounds,
            "texture": texture_val,
            "resolved_targets": resolved,
            "suitability_indicators": suitability_indicators,
        }

    def evaluate_7_crops(
        self,
        gat_no: str,
        suitability_indicators: Dict[str, Any],
        irrigation_available: bool = True,
    ) -> List[Dict[str, Any]]:
        """Evaluate all 7 official crops against polygon/Gat indicators."""
        weather_normals = weather_processor.compute_climatological_normals()["historical_30yr"]
        weather_indicators = {
            "annual_rainfall": weather_normals["annual_rainfall_mm"],
            "kharif_rainfall": weather_normals["kharif_rainfall_mm"],
            "rabi_rainfall": weather_normals["rabi_rainfall_mm"],
            "mean_temperature": weather_normals["mean_temperature_c"],
            "relative_humidity": weather_normals["relative_humidity_pct"],
        }

        soil_with_opts = dict(suitability_indicators)
        soil_with_opts["irrigation_available"] = irrigation_available

        allowed_codes = ["sugarcane", "soybean", "maize", "onion", "pomegranate", "tomato", "banana"]
        evaluations = []
        for code in allowed_codes:
            res = crop_suitability_engine.evaluate_crop_suitability(
                crop_code=code,
                soil_indicators=soil_with_opts,
                weather_indicators=weather_indicators,
                gat_no=gat_no,
            )
            bench = CROP_YIELD_AND_COST_BENCHMARKS[code]
            lim_factors = res.get("limiting_factors", [])
            if lim_factors:
                lim_text_en = ", ".join([f"{f.get('parameter')} ({f.get('class')})" for f in lim_factors[:2]])
            else:
                lim_text_en = "None (Highly Favorable)"

            s_class = res.get("final_suitability_class", "S2")
            class_label_en = {
                "S1": "S1 (Highly Suitable)",
                "S2": "S2 (Moderately Suitable)",
                "S3": "S3 (Marginally Suitable)",
                "N": "N (Not Suitable)",
            }.get(s_class, s_class)
            class_label_mr = {
                "S1": "S1 (अत्यंत अनुकूल)",
                "S2": "S2 (मध्यम अनुकूल)",
                "S3": "S3 (किमान अनुकूल)",
                "N": "N (अनुकूल नाही)",
            }.get(s_class, s_class)

            evaluations.append({
                "crop_code": code,
                "crop_name": bench["name_en"],
                "crop_name_mr": bench["name_mr"],
                "suitability_class": s_class,
                "class_label_en": class_label_en,
                "class_label_mr": class_label_mr,
                "suitability_score": round(float(res.get("suitability_score", 0.0)), 1),
                "limiting_factors": lim_factors,
                "limiting_factors_text_en": lim_text_en,
                "yield_potential_en": bench["yield_range_en"],
                "yield_potential_mr": bench["yield_range_mr"],
            })

        evaluations.sort(key=lambda x: x["suitability_score"], reverse=True)
        return evaluations

    def get_live_market_pricing(
        self,
        db: Optional[Session],
        area_acres: float,
        evaluations: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Fetch live Pune APMC daily auction prices & compute parcel economics for all 7 crops."""
        live_rows: Dict[str, Dict[str, Any]] = {}
        latest_date_str = datetime.now(IST).strftime("%Y-%m-%d")

        if db is not None:
            try:
                from app.models.market_intelligence import ApmcDailyMarketPrice
                from app.services.pune_apmc_crawler import TARGET_ALLOWED_CROPS

                latest_sub = (
                    db.query(
                        ApmcDailyMarketPrice.commodity_code,
                        func.max(ApmcDailyMarketPrice.market_date).label("max_date"),
                    )
                    .filter(ApmcDailyMarketPrice.commodity_code.in_(TARGET_ALLOWED_CROPS))
                    .group_by(ApmcDailyMarketPrice.commodity_code)
                    .subquery()
                )
                rows = (
                    db.query(ApmcDailyMarketPrice)
                    .join(
                        latest_sub,
                        and_(
                            ApmcDailyMarketPrice.commodity_code == latest_sub.c.commodity_code,
                            ApmcDailyMarketPrice.market_date == latest_sub.c.max_date,
                        ),
                    )
                    .all()
                )
                # Prioritize Gultekdi main market
                rows.sort(key=lambda r: (0 if "Gultekdi" in (r.market_name or "") or "main" in (r.market_section or "") else 1))
                for r in rows:
                    c_code = (r.commodity_code or "").upper()
                    if c_code and c_code not in live_rows:
                        live_rows[c_code] = {
                            "average_price": float(r.average_price) if r.average_price else None,
                            "min_price": float(r.minimum_price) if r.minimum_price else None,
                            "max_price": float(r.maximum_price) if r.maximum_price else None,
                            "market_name": r.market_name or "Pune APMC (Gultekdi)",
                            "market_date": r.market_date.isoformat() if r.market_date else latest_date_str,
                        }
                        if r.market_date:
                            latest_date_str = r.market_date.isoformat()
            except Exception as e:
                logger.warning(f"Could not query APMC DB prices, using verified benchmarks: {e}")

        # Order crops to match crop suitability ranking if provided
        crop_order = [ev["crop_code"] for ev in evaluations] if evaluations else [
            "sugarcane", "soybean", "maize", "onion", "pomegranate", "tomato", "banana"
        ]
        suit_map = {ev["crop_code"]: ev for ev in (evaluations or [])}

        items = []
        for c_key in crop_order:
            bench = CROP_YIELD_AND_COST_BENCHMARKS.get(c_key)
            if not bench:
                continue
            upper_code = bench["code"]
            apmc = live_rows.get(upper_code, {})

            avg_p = apmc.get("average_price") or bench["fallback_price"]
            min_p = apmc.get("min_price") or bench["price_min"]
            max_p = apmc.get("max_price") or bench["price_max"]
            mkt_name = apmc.get("market_name") or "Pune APMC (Gultekdi)"
            mkt_date = apmc.get("market_date") or latest_date_str

            cost_a2fl = bench["cost_a2fl_per_ac"]
            cost_c2 = bench["cost_c2_per_ac"]
            exp_yield_ac = bench["expected_yield_per_ac"]
            gross_per_ac = exp_yield_ac * bench["price_scale_to_yield"] * avg_p
            net_return_per_ac = round(gross_per_ac - cost_a2fl)
            parcel_net_return = round(net_return_per_ac * area_acres)

            suit_ev = suit_map.get(c_key, {})

            items.append({
                "crop_code": c_key,
                "crop_name": bench["name_en"],
                "crop_name_en": bench["name_en"],
                "crop_name_mr": bench["name_mr"],
                "suitability_class": suit_ev.get("suitability_class", "S1"),
                "suitability_score": suit_ev.get("suitability_score"),
                "observed_price": round(avg_p),
                "min_price": round(min_p),
                "max_price": round(max_p),
                "price_unit": bench["price_unit"],
                "price_unit_mr": bench["price_unit_mr"],
                "market_name": mkt_name,
                "market_date": mkt_date,
                "expected_yield_per_ac": bench["yield_range_en"],
                "expected_yield_per_ac_mr": bench["yield_range_mr"],
                "expected_yield_num": round(exp_yield_ac, 1),
                "yield_unit": bench["yield_unit"],
                "cost_a2fl_per_ac": round(cost_a2fl),
                "cost_c2_per_ac": round(cost_c2),
                "net_return_per_ac": net_return_per_ac,
                "parcel_area_acres": round(area_acres, 2),
                "parcel_net_return": parcel_net_return,
            })

        return {
            "reference_market": "Pune APMC (Gultekdi) & CACP Benchmarks",
            "reference_market_mr": "पुणे कृषी उत्पन्न बाजार समिती (गुलटेकडी) व CACP मानक",
            "market_date": latest_date_str,
            "area_acres": round(area_acres, 2),
            "items": items,
        }


polygon_analysis_service = PolygonAnalysisService()
