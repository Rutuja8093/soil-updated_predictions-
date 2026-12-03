"""Groundwater Depth & Hydrological Forecast API endpoints (MahaJal).

Serves precomputed groundwater depth measurements, 2027 Normal/Drought/Surplus
forecasts, seasonal drawdown calculations, empirical 95% prediction intervals,
and 12-month scenarios directly from the `MahaJal` folder.
"""

import csv
import io
import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

router = APIRouter(prefix="/groundwater", tags=["Groundwater Depth"])

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent.parent
MAHAJAL_DIR = PROJECT_ROOT / "MahaJal"
FORECASTS_DIR = MAHAJAL_DIR / "Forecasts_2027"
PROCESSED_DIR = MAHAJAL_DIR / "Processed_Data"
INPUT_SOURCES_DIR = PROCESSED_DIR / "input_sources"

_CACHE: Dict[str, Any] = {}


def _to_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.lower() in ("nan", "none", "null"):
        return None
    try:
        return round(float(s), 4)
    except ValueError:
        return None


def _read_csv(filename: str, base_dir: Path = FORECASTS_DIR) -> List[Dict[str, str]]:
    path = base_dir / filename
    if not path.exists():
        return []
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return list(csv.DictReader(f))


def _normalize_gat(val: str) -> str:
    s = str(val or "").strip()
    s = re.sub(r"^gat\s*", "", s, flags=re.IGNORECASE).strip()
    return s


def _stress_color(stress: str) -> str:
    s = (stress or "").lower()
    if "safe" in s or "adequate" in s or "low" in s:
        return "#0284c7"
    if "moderate" in s:
        return "#f59e0b"
    if "high" in s or "critical" in s or "severe" in s:
        return "#dc2626"
    return "#0284c7"


def _month_status(depth_m: Optional[float]) -> str:
    if depth_m is None:
        return "Unknown"
    if depth_m < 5.0:
        return "Good"
    if depth_m < 7.0:
        return "Moderate"
    return "High Stress"


def _load_data() -> Dict[str, Any]:
    if _CACHE.get("loaded"):
        return _CACHE

    integrated_rows = _read_csv("malegaon_khurd_237_gats_integrated.csv", FORECASTS_DIR)
    monthly_by_poly: Dict[str, List[Dict[str, Any]]] = {}
    for r in _read_csv("forecast_2027_all_237_gats_monthly.csv", FORECASTS_DIR):
        pid = r["polygon_id"]
        norm_m = _to_float(r.get("normal_depth_m"))
        monthly_by_poly.setdefault(pid, []).append(
            {
                "month": r.get("month", ""),
                "season": r.get("season", ""),
                "normal_depth_m": norm_m,
                "normal_depth_ft": round(norm_m * 3.28084, 1) if norm_m is not None else None,
                "drought_depth_m": _to_float(r.get("drought_depth_m")),
                "surplus_depth_m": _to_float(r.get("surplus_depth_m")),
                "pi95_lower_m": _to_float(r.get("pi95_lower_m")),
                "pi95_upper_m": _to_float(r.get("pi95_upper_m")),
                "status": _month_status(norm_m),
            }
        )

    parcels: List[Dict[str, Any]] = []
    by_polygon: Dict[str, Dict[str, Any]] = {}
    by_gat: Dict[str, List[Dict[str, Any]]] = {}

    for r in integrated_rows:
        pid = r["polygon_id"]
        display_label = r.get("display_label") or pid
        gat_no = str(r.get("gat_no") or _normalize_gat(display_label))

        dem_m = _to_float(r.get("surface_elev_m"))
        dec_m = _to_float(r.get("current_dec_2026_depth_m"))
        dec_ft = _to_float(r.get("current_dec_2026_depth_ft"))
        may27_m = _to_float(r.get("may_2027_normal_m"))
        may27_ft = _to_float(r.get("may_2027_normal_ft"))
        nov27_m = _to_float(r.get("nov_2027_normal_m"))
        nov27_ft = _to_float(r.get("nov_2027_normal_ft"))
        seasonal_drop_m = _to_float(r.get("seasonal_change_m"))
        if seasonal_drop_m is None and may27_m is not None and nov27_m is not None:
            seasonal_drop_m = round(may27_m - nov27_m, 2)

        stress_cat = r.get("groundwater_stress_category", "")
        short_status = _month_status(dec_m)
        water_table_elev_dec26 = round(dem_m - dec_m, 2) if (dem_m is not None and dec_m is not None) else None
        water_table_elev_may27 = round(dem_m - may27_m, 2) if (dem_m is not None and may27_m is not None) else None
        dec_to_may_drawdown_m = round(may27_m - dec_m, 2) if (may27_m is not None and dec_m is not None) else None

        record = {
            "polygon_id": pid,
            "display_label": display_label,
            "gat_no": gat_no,
            "centroid_lat": _to_float(r.get("latitude")),
            "centroid_lon": _to_float(r.get("longitude")),
            "dem_elevation_m_amsl": dem_m,
            "twi": _to_float(r.get("twi")),
            "slope_deg": _to_float(r.get("slope_deg")),
            "om_slope_deg": _to_float(r.get("om_slope_deg")),
            "om_tpi_1km_m": _to_float(r.get("om_tpi_1km_m")),
            "rainfall_2026_mm": None,
            "current": {
                "nov_2026_depth_m": nov27_m,
                "nov_2026_depth_ft": nov27_ft,
                "dec_2026_depth_m": dec_m,
                "dec_2026_depth_ft": dec_ft,
                "status_dec_2026": short_status,
                "water_table_elevation_dec26_m_amsl": water_table_elev_dec26,
                "water_table_elevation_nov26_m_amsl": round(dem_m - nov27_m, 2) if (dem_m is not None and nov27_m is not None) else None,
            },
            "forecasts": {
                "lgbm_may_2027_m": may27_m,
                "lgbm_may_2027_ft": may27_ft,
                "may_2027_drought_m": _to_float(r.get("may_2027_drought_m")),
                "may_2027_surplus_m": _to_float(r.get("may_2027_surplus_m")),
                "lgbm_nov_2027_m": nov27_m,
                "lgbm_nov_2027_ft": nov27_ft,
                "nov_2027_drought_m": _to_float(r.get("nov_2027_drought_m")),
                "nov_2027_surplus_m": _to_float(r.get("nov_2027_surplus_m")),
                "water_table_elevation_may27_m_amsl": water_table_elev_may27,
            },
            "calculations": {
                "seasonal_drop_m": seasonal_drop_m,
                "seasonal_drop_ft": round(seasonal_drop_m * 3.28084, 2) if seasonal_drop_m is not None else None,
                "dec_to_may_drawdown_m": dec_to_may_drawdown_m,
                "water_status": stress_cat or short_status,
                "status_color": _stress_color(stress_cat),
                "pi_80_half_width_m": _to_float(r.get("spatial_pi80_empirical_hw_m")),
                "pi_95_half_width_m": _to_float(r.get("spatial_pi95_empirical_hw_m")),
                "pi_95_lower_m": _to_float(r.get("may27_pi95_lower_m")),
                "pi_95_upper_m": _to_float(r.get("may27_pi95_upper_m")),
                "distance_to_core_station_km": _to_float(r.get("dist_to_core_well_km")),
                "spatial_reliability": "MahaJal Corrected Ensemble",
            },
            "soil_context": {
                "texture": r.get("soil_texture", ""),
                "ph": _to_float(r.get("soil_ph")),
                "soc_pct": _to_float(r.get("soil_soc_pct")),
                "nitrogen_kg_ha": _to_float(r.get("soil_nitrogen_kg_ha")),
                "phosphorus_kg_ha": _to_float(r.get("soil_phosphorus_kg_ha")),
                "potassium_kg_ha": _to_float(r.get("soil_potassium_kg_ha")),
            },
            "monthly_2027": monthly_by_poly.get(pid, []),
        }

        parcels.append(record)
        by_polygon[pid] = record
        key = _normalize_gat(gat_no).lower()
        by_gat.setdefault(key, []).append(record)
        base_num = re.match(r"^(\d+)", key)
        if base_num and base_num.group(1) != key:
            by_gat.setdefault(base_num.group(1), []).append(record)

    metrics = _read_csv("nb1_all_validation_metrics.csv", PROCESSED_DIR)
    village_monthly = _read_csv("forecast_2027_village_monthly_summary.csv", FORECASTS_DIR)

    dec_depths = [p["current"]["dec_2026_depth_m"] for p in parcels if p["current"]["dec_2026_depth_m"] is not None]
    may_depths = [p["forecasts"]["lgbm_may_2027_m"] for p in parcels if p["forecasts"]["lgbm_may_2027_m"] is not None]
    status_counts: Dict[str, int] = {}
    for p in parcels:
        st = p["current"]["status_dec_2026"] or "Unknown"
        status_counts[st] = status_counts.get(st, 0) + 1

    _CACHE.update(
        {
            "loaded": True,
            "source": "MahaJal",
            "parcels": parcels,
            "by_polygon": by_polygon,
            "by_gat": by_gat,
            "village_stats": {
                "total_polygons": len(parcels),
                "dec_2026_mean_m": round(sum(dec_depths) / len(dec_depths), 2) if dec_depths else None,
                "dec_2026_min_m": round(min(dec_depths), 2) if dec_depths else None,
                "dec_2026_max_m": round(max(dec_depths), 2) if dec_depths else None,
                "may_2027_mean_m": round(sum(may_depths) / len(may_depths), 2) if may_depths else None,
                "status_counts_dec_2026": status_counts,
            },
            "model_metrics": metrics,
            "village_monthly_2027": village_monthly,
        }
    )
    return _CACHE


@router.get("/summary")
async def get_groundwater_summary() -> Dict[str, Any]:
    """Return village-level MahaJal groundwater summary, model metrics, and compact Gat index."""
    data = _load_data()
    compact_gats = [
        {
            "polygon_id": p["polygon_id"],
            "gat_no": p["gat_no"],
            "display_label": p["display_label"],
            "dem_elevation_m_amsl": p["dem_elevation_m_amsl"],
            "twi": p["twi"],
            "dec_2026_depth_m": p["current"]["dec_2026_depth_m"],
            "dec_2026_depth_ft": p["current"]["dec_2026_depth_ft"],
            "lgbm_may_2027_m": p["forecasts"]["lgbm_may_2027_m"],
            "lgbm_nov_2027_m": p["forecasts"]["lgbm_nov_2027_m"],
            "seasonal_drop_m": p["calculations"]["seasonal_drop_m"],
            "status_dec_2026": p["current"]["status_dec_2026"],
            "water_status": p["calculations"]["water_status"],
            "pi_80_half_width_m": p["calculations"]["pi_80_half_width_m"],
            "pi_95_half_width_m": p["calculations"]["pi_95_half_width_m"],
            "pi_95_lower_m": p["calculations"]["pi_95_lower_m"],
            "pi_95_upper_m": p["calculations"]["pi_95_upper_m"],
            "distance_to_core_station_km": p["calculations"]["distance_to_core_station_km"],
        }
        for p in data["parcels"]
    ]
    return {
        "source": "MahaJal",
        "village": "Malegaon Khurd",
        "taluka": "Baramati",
        "district": "Pune",
        "village_stats": data["village_stats"],
        "model_metrics": data["model_metrics"],
        "village_monthly_2027": data["village_monthly_2027"],
        "gats": compact_gats,
    }


@router.get("/gat/{gat_no}")
async def get_gat_groundwater(gat_no: str) -> Dict[str, Any]:
    """Return full MahaJal groundwater depth, calculations, and 12-month forecast for a Gat."""
    data = _load_data()
    if gat_no in data["by_polygon"]:
        primary = data["by_polygon"][gat_no]
        return {"source": "MahaJal", "gat_no": primary["gat_no"], "primary": primary, "variants": [primary]}

    key = _normalize_gat(gat_no).lower()
    matches = data["by_gat"].get(key)
    if not matches:
        raise HTTPException(status_code=404, detail=f"MahaJal groundwater data not found for Gat '{gat_no}'")

    return {
        "source": "MahaJal",
        "gat_no": matches[0]["gat_no"],
        "primary": matches[0],
        "variants": matches,
    }


@router.get("/historical-trend")
async def get_historical_trend() -> Dict[str, Any]:
    """Return 2014-2026 annual Baramati rainfall and groundwater depth trend from MahaJal."""
    if "historical_trend" in _CACHE:
        return _CACHE["historical_trend"]

    rain_by_year: Dict[int, float] = {}
    for r in _read_csv("baramati_rainfall_timeseries.csv", INPUT_SOURCES_DIR):
        try:
            yr = int(float(r["Year"]))
            mm = float(r["Rainfall_mm"])
            rain_by_year[yr] = rain_by_year.get(yr, 0.0) + mm
        except (KeyError, ValueError, TypeError):
            continue

    gw_by_year: Dict[int, List[float]] = {}
    stations_seen: set[str] = set()
    total_gw_records = 0
    for r in _read_csv("unified_groundwater_online_enriched_2014_2026.csv", PROCESSED_DIR):
        try:
            yr = int(float(r["year"]))
            d = float(r["groundwater_depth_m_bgl"])
            gw_by_year.setdefault(yr, []).append(d)
            total_gw_records += 1
            sid = str(r.get("station_id") or "").strip()
            if sid:
                stations_seen.add(sid)
        except (KeyError, ValueError, TypeError):
            continue

    years = sorted(set(rain_by_year) | set(gw_by_year))
    series = []
    for yr in years:
        depths = gw_by_year.get(yr, [])
        series.append(
            {
                "year": yr,
                "rainfall_mm": round(rain_by_year[yr], 1) if yr in rain_by_year else None,
                "mean_depth_m": round(sum(depths) / len(depths), 2) if depths else None,
                "min_depth_m": round(min(depths), 2) if depths else None,
                "max_depth_m": round(max(depths), 2) if depths else None,
                "sample_count": len(depths),
            }
        )

    res = {
        "source": "MahaJal (unified_groundwater_online_enriched_2014_2026.csv)",
        "station": f"Baramati / Malegaon Khurd ({len(stations_seen)} stations)",
        "total_records": total_gw_records,
        "feature_columns": 34,
        "unique_stations": len(stations_seen),
        "series": series,
    }
    _CACHE["historical_trend"] = res
    return res


@router.get("/gat/{gat_no}/pdf")
async def get_gat_groundwater_pdf(gat_no: str) -> StreamingResponse:
    """Generate a downloadable MahaJal Groundwater Depth & 2027 Forecast PDF report for a Gat."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    data = _load_data()
    if gat_no in data["by_polygon"]:
        p = data["by_polygon"][gat_no]
    else:
        key = _normalize_gat(gat_no).lower()
        matches = data["by_gat"].get(key)
        if not matches:
            raise HTTPException(status_code=404, detail=f"MahaJal groundwater data not found for Gat '{gat_no}'")
        p = matches[0]

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    story: List[Any] = []

    story.append(Paragraph(f"<b>MahaJal — Groundwater Depth & 2027 Forecast ({p['display_label']})</b>", styles["Title"]))
    story.append(Paragraph("Malegaon Khurd, Taluka Baramati, District Pune, Maharashtra", styles["Normal"]))
    story.append(Spacer(1, 12))

    cur = p["current"]
    fc = p["forecasts"]
    calc = p["calculations"]

    summary_rows = [
        ["Metric", "Value", "Metric", "Value"],
        ["Dec 2026 Current Depth", f"{cur['dec_2026_depth_m']} m ({cur['dec_2026_depth_ft']} ft)", "Stress Category", str(calc["water_status"])],
        ["May 2027 Peak Summer", f"{fc['lgbm_may_2027_m']} m ({fc['lgbm_may_2027_ft']} ft)", "Nov 2027 Post-Monsoon", f"{fc['lgbm_nov_2027_m']} m ({fc['lgbm_nov_2027_ft']} ft)"],
        ["May 2027 Drought / Surplus", f"{fc['may_2027_drought_m']} m / {fc['may_2027_surplus_m']} m", "Seasonal Change", f"+{calc['seasonal_drop_m']} m (+{calc['seasonal_drop_ft']} ft)"],
        ["DEM Elevation", f"{p['dem_elevation_m_amsl']} m AMSL", "Water Table Elev. (Dec 26)", f"{cur['water_table_elevation_dec26_m_amsl']} m AMSL"],
        ["May 2027 95% PI", f"{calc['pi_95_lower_m']} – {calc['pi_95_upper_m']} m", "TWI / Slope", f"{p['twi']} / {p['slope_deg']} deg"],
    ]
    t1 = Table(summary_rows, colWidths=[135, 130, 135, 120])
    t1.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B4D2B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#F8FAF9")),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(t1)
    story.append(Spacer(1, 14))

    if p["monthly_2027"]:
        story.append(Paragraph("<b>2027 Monthly Groundwater Scenarios (Normal / Drought / Surplus)</b>", styles["Heading2"]))
        m_rows = [["Month", "Season", "Normal (m / ft)", "Drought (m)", "Surplus (m)", "Status"]]
        for m in p["monthly_2027"]:
            m_rows.append([
                m["month"],
                m["season"],
                f"{m['normal_depth_m']} m ({m['normal_depth_ft']} ft)",
                f"{m['drought_depth_m']} m",
                f"{m['surplus_depth_m']} m",
                m["status"],
            ])
        t2 = Table(m_rows, colWidths=[75, 95, 115, 75, 75, 85])
        t2.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#214F3F")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(t2)

    doc.build(story)
    buf.seek(0)
    filename = f"MahaJal_Groundwater_Gat_{p['gat_no']}.pdf"
    return StreamingResponse(
        buf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/soil-uncertainty")
async def get_soil_uncertainty() -> Dict[str, Any]:
    """Return per-Gat soil prediction uncertainty (%) from GeoTIFF and distance to nearest 120 ground cores."""
    if "soil_uncertainty" in _CACHE:
        return _CACHE["soil_uncertainty"]

    import numpy as np
    import tifffile

    geo_path = PROJECT_ROOT / "frontend" / "public" / "data" / "malegaon_plots.geojson"
    tif_path = PROJECT_ROOT / "frontend" / "public" / "data" / "geotiffs" / "Soil_Prediction_Uncertainty_Index.tif"
    cores_path = (
        PROJECT_ROOT
        / "final soil predictions 26 nov"
        / "03_INPUT_DATASET"
        / "01_MALEGAON_KHURD_120_GROUND_CORES_FEATURE_MATRIX_CORRECTED.csv"
    )
    scorecard_path = (
        PROJECT_ROOT
        / "final soil predictions 26 nov"
        / "04_ACTUAL_VS_PREDICTED_RESULTS"
        / "02_MASTER_15_SOIL_PROPERTIES_CHAMPION_ACCURACY_SCORECARD.csv"
    )

    with open(geo_path, "r", encoding="utf-8") as f:
        geo = json.load(f)

    core_pts: List[tuple] = []
    if cores_path.exists():
        with open(cores_path, "r", encoding="utf-8", errors="ignore") as f:
            for r in csv.DictReader(f):
                try:
                    core_pts.append((float(r["lat"]), float(r["lon"])))
                except (KeyError, ValueError, TypeError):
                    continue

    arr = None
    tp = None
    sc = None
    if tif_path.exists():
        with tifffile.TiffFile(tif_path) as tif:
            page = tif.pages[0]
            tie = page.tags.get("ModelTiepointTag")
            scale = page.tags.get("ModelPixelScaleTag")
            if tie and scale:
                arr = page.asarray().astype(float)
                tp = tie.value
                sc = scale.value

    def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        r_earth = 6371000.0
        p1, p2 = math.radians(lat1), math.radians(lat2)
        dp = math.radians(lat2 - lat1)
        dl = math.radians(lon2 - lon1)
        a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
        return 2 * r_earth * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    gats_out = []
    for feat in geo.get("features", []):
        props = feat.get("properties", {})
        gno = str(props.get("gat_no", "")).strip()
        cent = props.get("centroid") or [74.513, 18.151]
        lon, lat = float(cent[0]), float(cent[1])

        unc_pct = 7.98
        if arr is not None and tp is not None and sc is not None:
            col = int(round((lon - tp[3]) / sc[0] + tp[0]))
            row = int(round((tp[4] - lat) / sc[1] + tp[1]))
            if 0 <= row < arr.shape[0] and 0 <= col < arr.shape[1]:
                v = float(arr[row, col])
                if np.isfinite(v) and 0 < v < 100:
                    unc_pct = round(v, 2)

        dist_m = min((haversine_m(lat, lon, clat, clon) for clat, clon in core_pts), default=0.0)
        gats_out.append(
            {
                "gat_no": gno,
                "display_label": f"Gat {gno}",
                "lat": round(lat, 6),
                "lon": round(lon, 6),
                "soil_uncertainty_pct": unc_pct,
                "dist_to_sample_m": round(dist_m, 1),
            }
        )

    scorecard = []
    if scorecard_path.exists():
        with open(scorecard_path, "r", encoding="utf-8", errors="ignore") as f:
            scorecard = list(csv.DictReader(f))

    res = {"gats": gats_out, "scorecard": scorecard}
    _CACHE["soil_uncertainty"] = res
    return res
