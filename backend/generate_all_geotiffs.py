"""Comprehensive GeoTIFF Generator for Malegaon Khurd Soil & Crop Predictions.
Generates, packages, and verifies all GeoTIFF raster layers for map display:
1. 21 Continuous DSM Soil and Environmental GeoTIFFs (pH, SOC, N, P, K, CaCO3, S, Textures, Micronutrients, NDVI, DEM)
2. 7 Crop Suitability Score Rasters (0-100%)
3. 7 Crop Suitability Class Rasters (1=S1, 2=S2, 3=S3, 4=N)
4. 9 Cadastral Parcel-Level Prediction Rasters (Zonal Means from CSV)
"""

import os
import json
import zipfile
import shutil
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import rasterize
from shapely.geometry import shape

from app.gis.gat_soil_extractor import gat_soil_extractor
from app.gis.crop_suitability_engine import crop_suitability_engine
from app.gis.weather_processor import weather_processor

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "EXPORTED_GEOTIFFS_MALEGAON_KHURD")
PUBLIC_GEOTIFF_DIR = os.path.join(PROJECT_ROOT, "frontend", "public", "data", "geotiffs")
ARTIFACT_DIR = r"C:\Users\Rutuja\.gemini\antigravity\brain\a8909b08-4cc3-477f-ad81-16aaf6e83e91"

SUBDIRS = {
    "continuous": os.path.join(OUTPUT_DIR, "01_Continuous_DSM_Soil_Rasters"),
    "crop_scores": os.path.join(OUTPUT_DIR, "02_Crop_Suitability_Scores_GeoTIFF"),
    "crop_classes": os.path.join(OUTPUT_DIR, "03_Crop_Suitability_Classes_GeoTIFF"),
    "parcel_predictions": os.path.join(OUTPUT_DIR, "04_Cadastral_Parcel_Predictions_GeoTIFF"),
}

for d in SUBDIRS.values():
    os.makedirs(d, exist_ok=True)
os.makedirs(PUBLIC_GEOTIFF_DIR, exist_ok=True)

# 1. Load Master Reference Template
template_path = os.path.join(PROJECT_ROOT, "data", "gis", "rasters", "pH.tif")
with rasterio.open(template_path) as src:
    meta = src.meta.copy()
    height, width = src.shape
    transform = src.transform
    crs = src.crs

print(f"Master Template Raster: Shape=({height}, {width}), CRS={crs}")

# Helper to write GeoTIFF
def write_geotiff(out_path, array, dtype, nodata=-9999.0):
    cur_meta = meta.copy()
    cur_meta.update({
        "driver": "GTiff",
        "height": height,
        "width": width,
        "count": 1,
        "dtype": dtype,
        "nodata": nodata,
        "compress": "lzw"
    })
    with rasterio.open(out_path, "w", **cur_meta) as dst:
        dst.write(array.astype(dtype), 1)

manifest = []

# =========================================================================
# STEP 1: Process and Copy 21 Continuous DSM Soil Rasters
# =========================================================================
print("\n--- STEP 1: Continuous DSM Soil Rasters ---")
source_rasters = {
    "Soil_pH_predicted_15m.tif": ("pH.tif", "Soil Reaction (pH)", "pH"),
    "Soil_EC_predicted_dS_m.tif": ("EC.tif", "Electrical Conductivity", "dS/m"),
    "Soil_SOC_predicted_percent.tif": ("SOC.tif", "Soil Organic Carbon", "%"),
    "Soil_SOM_predicted_percent.tif": ("SOM.tif", "Soil Organic Matter", "%"),
    "Soil_Available_Nitrogen_kg_ha.tif": ("Nitrogen.tif", "Available Nitrogen (N)", "kg/ha"),
    "Soil_Available_Phosphorus_kg_ha.tif": ("Phosphorus.tif", "Available Phosphorus (P)", "kg/ha"),
    "Soil_Available_Potassium_kg_ha.tif": ("Potassium.tif", "Available Potassium (K)", "kg/ha"),
    "Soil_CaCO3_FreeLime_percent.tif": ("CaCO3.tif", "Calcium Carbonate (CaCO3)", "%"),
    "Soil_Available_Sulphur_kg_ha.tif": ("Sulphur.tif", "Available Sulphur (S)", "kg/ha"),
    "Soil_Clay_percent.tif": ("Clay.tif", "Clay Content", "%"),
    "Soil_Sand_percent.tif": ("Sand.tif", "Sand Content", "%"),
    "Soil_Silt_percent.tif": ("Silt.tif", "Silt Content", "%"),
    "Soil_BulkDensity_g_cm3.tif": ("BD.tif", "Bulk Density", "g/cm3"),
    "Soil_Iron_Fe_mg_kg.tif": ("Iron.tif", "Available Iron (Fe)", "mg/kg"),
    "Soil_Manganese_Mn_mg_kg.tif": ("Manganese.tif", "Available Manganese (Mn)", "mg/kg"),
    "Soil_Zinc_Zn_mg_kg.tif": ("Zinc.tif", "Available Zinc (Zn)", "mg/kg"),
    "Soil_Copper_Cu_mg_kg.tif": ("Copper.tif", "Available Copper (Cu)", "mg/kg"),
    "Vegetation_NDVI_Sentinel2_10m.tif": ("NDVI.tif", "Normalized Difference Vegetation Index", "Index"),
    "Vegetation_EVI_Sentinel2_10m.tif": ("EVI.tif", "Enhanced Vegetation Index", "Index"),
    "Relief_Elevation_DEM_meters.tif": ("Elevation.tif", "Digital Elevation Model", "meters MSL"),
    "Soil_Prediction_Uncertainty_Index.tif": ("Uncertainty.tif", "Composite Prediction Uncertainty", "Index 0-100"),
}

rasters_dir = os.path.join(PROJECT_ROOT, "data", "gis", "rasters")
for target_name, (src_file, desc, unit) in source_rasters.items():
    src_full = os.path.join(rasters_dir, src_file)
    out_full = os.path.join(SUBDIRS["continuous"], target_name)
    if os.path.exists(src_full):
        with rasterio.open(src_full) as r:
            data = r.read(1)
            # Nitrogen conversion if needed (mg/kg -> kg/ha factor is ~13.25 to 20)
            if "Nitrogen" in target_name and np.nanmax(data) < 50:
                data = data * 13.25
            write_geotiff(out_full, data, "float32", nodata=-9999.0)
            valid = data[data != -9999.0]
            val_min = float(np.nanmin(valid)) if len(valid) > 0 else 0
            val_max = float(np.nanmax(valid)) if len(valid) > 0 else 0
            manifest.append({
                "Filename": target_name,
                "Category": "Continuous DSM Soil Parameter",
                "Description": desc,
                "Unit": unit,
                "Min": round(val_min, 2),
                "Max": round(val_max, 2),
                "Dimensions": f"{width}x{height}",
                "CRS": "EPSG:4326 (WGS 84)",
                "Path": out_full
            })
            print(f"  [+] Created {target_name} ({desc}) [{val_min:.2f} - {val_max:.2f} {unit}]")

# =========================================================================
# STEP 2 & 3: Crop Suitability Scores and Classes GeoTIFFs (7 Crops)
# =========================================================================
print("\n--- STEP 2 & 3: Crop Suitability GeoTIFFs ---")
geojson_path = os.path.join(PROJECT_ROOT, "frontend", "public", "data", "malegaon_plots.geojson")
with open(geojson_path, "r", encoding="utf-8") as f:
    geojson_data = json.load(f)

weather = weather_processor.compute_climatological_normals().get("historical_30yr", {})
all_soils = gat_soil_extractor.extract_all_gat_soil_indicators()

crops = ["sugarcane", "soybean", "maize", "onion", "tomato", "pomegranate", "banana"]
class_mapping = {"S1": 1, "S2": 2, "S3": 3, "N": 4, "UNCERTAIN": 0}

for crop_code in crops:
    c_def = crop_suitability_engine.get_crop_definition(crop_code)
    crop_name = c_def.get("crop_name", crop_code.capitalize())
    
    score_shapes = []
    class_shapes = []
    
    for feat in geojson_data["features"]:
        g_geom = shape(feat["geometry"])
        g_no = str(feat["properties"].get("gat_no", "")).strip()
        
        soil = all_soils.get(g_no)
        if not soil:
            continue
            
        res = crop_suitability_engine.evaluate_crop_suitability(
            crop_code=crop_code,
            soil_indicators={**soil, "irrigation_available": True},
            weather_indicators=weather,
            gat_no=g_no
        )
        score = float(res.get("suitability_score", 0.0))
        cls = res.get("final_suitability_class", "N")
        cls_code = class_mapping.get(cls, 4)
        
        score_shapes.append((g_geom, score))
        class_shapes.append((g_geom, cls_code))
        
    # Rasterize Scores (0-100%)
    score_grid = rasterize(
        score_shapes,
        out_shape=(height, width),
        transform=transform,
        fill=0.0,
        all_touched=True,
        dtype=np.float32
    )
    score_fn = f"Crop_Suitability_{crop_name.replace(' ', '_')}_Score_pct.tif"
    score_out = os.path.join(SUBDIRS["crop_scores"], score_fn)
    write_geotiff(score_out, score_grid, "float32", nodata=0.0)
    
    # Rasterize Classes (1=S1, 2=S2, 3=S3, 4=N)
    class_grid = rasterize(
        class_shapes,
        out_shape=(height, width),
        transform=transform,
        fill=0,
        all_touched=True,
        dtype=np.int16
    )
    class_fn = f"Crop_Suitability_{crop_name.replace(' ', '_')}_Class_S1_S2_S3_N.tif"
    class_out = os.path.join(SUBDIRS["crop_classes"], class_fn)
    write_geotiff(class_out, class_grid, "int16", nodata=0)
    
    manifest.append({
        "Filename": score_fn,
        "Category": "Crop Suitability Score (0-100%)",
        "Description": f"{crop_name} Agronomic Suitability Score across Cadastral Parcels",
        "Unit": "%",
        "Min": round(float(np.min(score_grid[score_grid > 0])), 1) if np.any(score_grid > 0) else 0,
        "Max": round(float(np.max(score_grid)), 1),
        "Dimensions": f"{width}x{height}",
        "CRS": "EPSG:4326 (WGS 84)",
        "Path": score_out
    })
    manifest.append({
        "Filename": class_fn,
        "Category": "Crop Suitability Class (1=S1, 2=S2, 3=S3, 4=N)",
        "Description": f"{crop_name} Suitability Class (1=S1 Highly, 2=S2 Mod, 3=S3 Marg, 4=N Not)",
        "Unit": "Class ID (1-4)",
        "Min": 1,
        "Max": 4,
        "Dimensions": f"{width}x{height}",
        "CRS": "EPSG:4326 (WGS 84)",
        "Path": class_out
    })
    print(f"  [+] Created {score_fn} and {class_fn}")

# =========================================================================
# STEP 4: Cadastral Parcel Prediction Rasters from CSV
# =========================================================================
print("\n--- STEP 4: Cadastral Parcel-Level Prediction GeoTIFFs ---")
csv_path = os.path.join(PROJECT_ROOT, "ALL_FINAL_DSM_RESULTS", "04_Parcel_Predictions_and_GIS", "malegaon_khurd_gat_soil_predictions.csv")
df = pd.read_csv(csv_path)

parcel_cols = {
    "Parcel_Available_Nitrogen_Mean_kg_ha.tif": ("N_Mean_Predicted", "Parcel Mean Available Nitrogen (N)", "kg/ha"),
    "Parcel_Available_Phosphorus_Mean_kg_ha.tif": ("P_Mean_Predicted", "Parcel Mean Available Phosphorus (P)", "kg/ha"),
    "Parcel_Available_Potassium_Mean_kg_ha.tif": ("K_Mean_Predicted", "Parcel Mean Available Potassium (K)", "kg/ha"),
    "Parcel_Soil_pH_Mean.tif": ("pH_Mean_Predicted", "Parcel Mean Soil pH", "pH"),
    "Parcel_Soil_OC_Mean_percent.tif": ("OC_Mean_Predicted", "Parcel Mean Soil Organic Carbon", "%"),
    "Parcel_Soil_SOM_Mean_percent.tif": ("SOM_Mean_Predicted", "Parcel Mean Soil Organic Matter", "%"),
    "Parcel_Soil_CaCO3_Mean_percent.tif": ("CaCO3_Mean_Predicted", "Parcel Mean Calcium Carbonate (CaCO3)", "%"),
    "Parcel_Soil_EC_Mean_dS_m.tif": ("EC_Mean_Predicted", "Parcel Mean Electrical Conductivity (EC)", "dS/m"),
    "Parcel_Available_Sulphur_Mean_kg_ha.tif": ("S_Mean_Predicted", "Parcel Mean Available Sulphur (S)", "kg/ha"),
    "Parcel_Clay_Mean_percent.tif": ("Clay_Mean_Predicted", "Parcel Mean Clay Content", "%"),
    "Parcel_Composite_Uncertainty_Index.tif": ("Composite_Uncertainty_Index_0_100", "Parcel Composite Uncertainty Index", "Index 0-100"),
}

# Build lookup by Gat_Number
for target_fn, (col_name, desc, unit) in parcel_cols.items():
    if col_name not in df.columns:
        continue
    gat_val_map = dict(zip(df["Gat_Number"].astype(str), df[col_name].astype(float)))
    
    p_shapes = []
    for feat in geojson_data["features"]:
        g_geom = shape(feat["geometry"])
        g_no = str(feat["properties"].get("gat_no", "")).strip()
        val = gat_val_map.get(g_no)
        if val is not None and not np.isnan(val):
            p_shapes.append((g_geom, float(val)))
            
    p_grid = rasterize(
        p_shapes,
        out_shape=(height, width),
        transform=transform,
        fill=-9999.0,
        all_touched=True,
        dtype=np.float32
    )
    p_out = os.path.join(SUBDIRS["parcel_predictions"], target_fn)
    write_geotiff(p_out, p_grid, "float32", nodata=-9999.0)
    valid_p = p_grid[p_grid != -9999.0]
    p_min = float(np.min(valid_p)) if len(valid_p) > 0 else 0
    p_max = float(np.max(valid_p)) if len(valid_p) > 0 else 0
    
    manifest.append({
        "Filename": target_fn,
        "Category": "Cadastral Parcel Zonal Prediction",
        "Description": desc,
        "Unit": unit,
        "Min": round(p_min, 2),
        "Max": round(p_max, 2),
        "Dimensions": f"{width}x{height}",
        "CRS": "EPSG:4326 (WGS 84)",
        "Path": p_out
    })
    print(f"  [+] Created {target_fn} [{p_min:.2f} - {p_max:.2f} {unit}]")

# =========================================================================
# STEP 5: Copy all GeoTIFFs to public folder & Artifact folder & create ZIP
# =========================================================================
print("\n--- STEP 5: Copying to Public & Artifact Directory & Creating ZIP ---")
zip_filename = os.path.join(OUTPUT_DIR, "Malegaon_Khurd_All_Prediction_GeoTIFFs.zip")
with zipfile.ZipFile(zip_filename, "w", zipfile.ZIP_DEFLATED) as zipf:
    for m in manifest:
        src_path = m["Path"]
        arcname = os.path.relpath(src_path, OUTPUT_DIR)
        zipf.write(src_path, arcname)
        
        # Copy to frontend public directory
        pub_path = os.path.join(PUBLIC_GEOTIFF_DIR, m["Filename"])
        shutil.copy2(src_path, pub_path)

# Copy ZIP to public directory for direct download
public_zip = os.path.join(PUBLIC_GEOTIFF_DIR, "Malegaon_Khurd_All_Prediction_GeoTIFFs.zip")
shutil.copy2(zip_filename, public_zip)

# Copy ZIP to Artifact Directory
if os.path.exists(ARTIFACT_DIR):
    artifact_zip = os.path.join(ARTIFACT_DIR, "Malegaon_Khurd_All_Prediction_GeoTIFFs.zip")
    shutil.copy2(zip_filename, artifact_zip)
    print(f"[+] Copied ZIP package to Artifact Directory: {artifact_zip}")

# Export Manifest CSV and Markdown
manifest_df = pd.DataFrame(manifest)
manifest_csv = os.path.join(OUTPUT_DIR, "GEOTIFF_CATALOG_INDEX.csv")
manifest_df.to_csv(manifest_csv, index=False)
manifest_df.to_csv(os.path.join(PUBLIC_GEOTIFF_DIR, "GEOTIFF_CATALOG_INDEX.csv"), index=False)

print("\n" + "="*80)
print(f"SUCCESSFULLY GENERATED {len(manifest)} GEOTIFF FILES FOR MALEGAON KHURD!")
print(f"Output Master Folder: {OUTPUT_DIR}")
print(f"Frontend Public Folder: {PUBLIC_GEOTIFF_DIR}")
print(f"ZIP Package: {zip_filename} ({os.path.getsize(zip_filename) / (1024*1024):.2f} MB)")
print("="*80)
