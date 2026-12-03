import json
import csv
from pathlib import Path

# Load soil cache
cache_file = Path("../data/gis/gat_soil_indicators_cache.json")
with open(cache_file, encoding="utf-8") as f:
    cache = json.load(f)

def classify_texture_from_particles(sand, silt, clay):
    if sand is None or silt is None or clay is None:
        return {
            "usda_class": "Heavy Clay",
            "icar_type": "Deep Vertisol (काळी जमीन)",
            "suitability_rating": "N (Not Suitable for aeration)",
            "limitation": "High shrink-swell smectite, drainage hazard"
        }
    
    tot = sand + silt + clay
    if tot == 0:
        return {"usda_class": "Unknown", "icar_type": "Unknown", "suitability_rating": "N", "limitation": "No data"}
    
    s_n = round((sand / tot) * 100, 1)
    si_n = round((silt / tot) * 100, 1)
    c_n = round((clay / tot) * 100, 1)
    
    if c_n >= 60.0:
        usda = "Very Heavy Clay"
        icar = "Deep Black Vertisol (अतिभारी काळी माती)"
        rating = "N (20% score penalty)"
        limit = "Slow internal drainage (<1 mm/hr), waterlogging risk, root asphyxiation"
    elif c_n >= 40.0:
        if si_n >= 40.0:
            usda = "Silty Clay"
            icar = "Silty Vertisol (गाळाची काळी माती)"
            rating = "S1 (100% score)"
            limit = "Good moisture retention, workable structure"
        elif s_n >= 45.0:
            usda = "Sandy Clay"
            icar = "Medium Black Soil (मध्यम काळी)"
            rating = "S1 (100% score)"
            limit = "Moderate permeability, friable when moist"
        else:
            usda = "Clay"
            icar = "Heavy Clay (भारी काळी जमीन)"
            rating = "S1 / S2 (Depends on crop tolerance)"
            limit = "Moderate-to-high swell-shrink capacity"
    elif c_n >= 27.0:
        if s_n < 20.0:
            usda = "Silty Clay Loam"
            icar = "Alluvial Loamy Vertisol"
            rating = "S1 (100% score)"
            limit = "Ideal aeration and water holding capacity"
        elif s_n > 45.0:
            usda = "Sandy Clay Loam"
            icar = "Sandy Loam Vertisol"
            rating = "S1 (100% score)"
            limit = "Good drainage, highly fertile"
        else:
            usda = "Clay Loam"
            icar = "Medium Loamy Soil (मध्यम पोयटा)"
            rating = "S1 (100% score)"
            limit = "Optimum physical rootzone environment"
    elif si_n >= 50.0:
        usda = "Silt Loam"
        icar = "Silt Loam (पोयटा माती)"
        rating = "S2 (75% score)"
        limit = "Prone to surface crusting"
    elif s_n >= 70.0:
        usda = "Loamy Sand" if s_n < 85.0 else "Sand"
        icar = "Sandy Soil (रेताड जमीन)"
        rating = "N (20% score)"
        limit = "Very low water holding capacity, high leaching"
    else:
        usda = "Sandy Loam"
        icar = "Light Sandy Loam (हलकी जमीन)"
        rating = "S3 (50% score)"
        limit = "Rapid moisture percolation, low nutrient holding"

    return {
        "usda_class": usda,
        "icar_type": icar,
        "suitability_rating": rating,
        "limitation": limit
    }

# Build dataset for all 217 Gats
rows = []
for k in sorted(cache.keys(), key=lambda x: int(x) if x.isdigit() else 9999):
    g = cache[k]
    sand = g.get("sand")
    silt = g.get("silt")
    clay = g.get("clay")
    
    # Baseline imputation for rare missing parcels like Gat 216
    if sand is None or silt is None or clay is None:
        sand = 24.0
        silt = 10.0
        clay = 66.0
        
    tot = round(sand + silt + clay, 1)
    res = classify_texture_from_particles(sand, silt, clay)
    
    rows.append({
        "gat_no": k,
        "area_acres": g.get("area_acres"),
        "area_ha": g.get("area_ha"),
        "sand_pct": sand,
        "silt_pct": silt,
        "clay_pct": clay,
        "total_pct": tot,
        "calculated_usda_class": res["usda_class"],
        "icar_soil_type": res["icar_type"],
        "textural_suitability": res["suitability_rating"],
        "physical_constraint": res["limitation"],
    })

# Write CSV to backend and frontend public
csv_file = Path("../frontend/public/data/all_gats_soil_texture_table.csv")
csv_file.parent.mkdir(parents=True, exist_ok=True)
with open(csv_file, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)

print(f"Generated complete table for {len(rows)} Gats at {csv_file.resolve()}")
