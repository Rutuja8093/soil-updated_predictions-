import os
import json
import numpy as np
import rasterio
import geopandas as gpd
from shapely.geometry import Point

points = [
    {"name": "Vikram", "lat": 18.1464, "lon": 74.5251},
    {"name": "Chandrakant", "lat": 18.1509, "lon": 74.5213},
    {"name": "Rohan", "lat": 18.1457, "lon": 74.5282},
    {"name": "Gajanan", "lat": 18.1525, "lon": 74.5297},
    {"name": "Ramchandra", "lat": 18.1637, "lon": 74.5044},
    {"name": "Shobha", "lat": 18.1479, "lon": 74.5023}
]

# Function to determine USDA Soil Texture Class
def get_usda_texture_class(clay, sand, silt):
    # Normalize if slightly off 100
    total = clay + sand + silt
    if total > 0:
        clay = (clay / total) * 100
        sand = (sand / total) * 100
        silt = (silt / total) * 100
    
    if silt + 1.5 * clay < 15:
        return "Sand"
    elif silt + 2 * clay < 30:
        return "Loamy Sand"
    elif (clay >= 7 and clay < 20 and sand > 52 and (silt + 2 * clay) >= 30) or (clay < 7 and silt < 50 and (silt + 2 * clay) >= 30):
        return "Sandy Loam"
    elif clay >= 7 and clay < 27 and silt >= 28 and silt < 50 and sand <= 52:
        return "Loam"
    elif (silt >= 50 and clay >= 12 and clay < 27) or (silt >= 50 and silt < 80 and clay < 12):
        return "Silt Loam"
    elif silt >= 80 and clay < 12:
        return "Silt"
    elif clay >= 20 and clay < 35 and sand > 45 and silt < 28:
        return "Sandy Clay Loam"
    elif clay >= 27 and clay < 40 and sand > 20 and sand <= 45:
        return "Clay Loam"
    elif clay >= 27 and clay < 40 and sand <= 20:
        return "Silty Clay Loam"
    elif clay >= 35 and sand > 45:
        return "Sandy Clay"
    elif clay >= 40 and silt >= 40:
        return "Silty Clay"
    elif clay >= 40 and sand <= 45 and silt < 40:
        if clay > 60:
            return "Heavy Clay / Very Heavy Clay"
        return "Clay"
    else:
        if clay >= 40:
            return "Clay"
        return "Loam"

# Load plots geojson to find Gat numbers
plots_geojson_path = "frontend/public/data/malegaon_plots.geojson"
gdf_plots = None
if os.path.exists(plots_geojson_path):
    gdf_plots = gpd.read_file(plots_geojson_path)

# Rasters to sample
raster_dir = "EXPORTED_GEOTIFFS_MALEGAON_KHURD"
c_dir = os.path.join(raster_dir, "01_Continuous_DSM_Soil_Rasters")

raster_files = {
    "clay": os.path.join(c_dir, "Soil_Clay_percent.tif"),
    "sand": os.path.join(c_dir, "Soil_Sand_percent.tif"),
    "silt": os.path.join(c_dir, "Soil_Silt_percent.tif"),
    "pH": os.path.join(c_dir, "Soil_pH_predicted_15m.tif"),
    "EC": os.path.join(c_dir, "Soil_EC_predicted_dS_m.tif"),
    "OC": os.path.join(c_dir, "Soil_SOC_predicted_percent.tif"),
    "SOM": os.path.join(c_dir, "Soil_SOM_predicted_percent.tif"),
    "N": os.path.join(c_dir, "Soil_Available_Nitrogen_kg_ha.tif"),
    "P": os.path.join(c_dir, "Soil_Available_Phosphorus_kg_ha.tif"),
    "K": os.path.join(c_dir, "Soil_Available_Potassium_kg_ha.tif"),
    "CaCO3": os.path.join(c_dir, "Soil_CaCO3_FreeLime_percent.tif"),
    "S": os.path.join(c_dir, "Soil_Available_Sulphur_kg_ha.tif"),
    "Fe": os.path.join(c_dir, "Soil_Iron_Fe_mg_kg.tif"),
    "Mn": os.path.join(c_dir, "Soil_Manganese_Mn_mg_kg.tif"),
    "Zn": os.path.join(c_dir, "Soil_Zinc_Zn_mg_kg.tif"),
    "Cu": os.path.join(c_dir, "Soil_Copper_Cu_mg_kg.tif"),
    "BD": os.path.join(c_dir, "Soil_BulkDensity_g_cm3.tif"),
}

results = []
for pt in points:
    lat = pt["lat"]
    lon = pt["lon"]
    geom_pt = Point(lon, lat)
    
    # Identify Gat
    gat_no = None
    if gdf_plots is not None:
        match = gdf_plots[gdf_plots.contains(geom_pt)]
        if len(match) > 0:
            row = match.iloc[0]
            gat_no = row.get("Gat_No") or row.get("gat_no") or row.get("id")
        else:
            # Nearest
            distances = gdf_plots.distance(geom_pt)
            min_idx = distances.idxmin()
            row = gdf_plots.loc[min_idx]
            gat_no = f"~{row.get('Gat_No') or row.get('gat_no') or row.get('id')} (edge)"
            
    # Sample rasters
    vals = {}
    coords = [(lon, lat)]
    for key, rpath in raster_files.items():
        if os.path.exists(rpath):
            with rasterio.open(rpath) as src:
                sampled = list(src.sample(coords))
                val = float(sampled[0][0]) if len(sampled) > 0 else np.nan
                vals[key] = val
        else:
            vals[key] = np.nan
            
    clay = vals.get("clay", 0)
    sand = vals.get("sand", 0)
    silt = vals.get("silt", 0)
    tex_class = get_usda_texture_class(clay, sand, silt)
    
    res = {
        "name": pt["name"],
        "lat": lat,
        "lon": lon,
        "gat": gat_no,
        "clay": round(clay, 2),
        "sand": round(sand, 2),
        "silt": round(silt, 2),
        "texture_class": tex_class,
        "all_vals": {k: round(v, 2) for k, v in vals.items()}
    }
    results.append(res)

print(json.dumps(results, indent=2))
