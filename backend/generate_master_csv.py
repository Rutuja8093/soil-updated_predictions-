import csv
from pathlib import Path
from app.gis.gat_soil_extractor import gat_soil_extractor
from app.gis.crop_suitability_engine import crop_suitability_engine
from app.gis.weather_processor import weather_processor

soils = gat_soil_extractor.extract_all_gat_soil_indicators()
weather = weather_processor.compute_climatological_normals()['historical_30yr']
w_indicators = {
    'annual_rainfall': weather['annual_rainfall_mm'],
    'kharif_rainfall': weather['kharif_rainfall_mm'],
    'rabi_rainfall': weather['rabi_rainfall_mm'],
    'mean_temperature': weather['mean_temperature_c'],
    'relative_humidity': weather['relative_humidity_pct'],
}

crops = ['sugarcane', 'pomegranate', 'soybean', 'maize', 'tomato', 'onion', 'banana']
csv_rows = []

for gno, sdata in sorted(soils.items(), key=lambda x: int(x[0]) if x[0].isdigit() else 9999):
    s_opt = dict(sdata)
    s_opt['irrigation_available'] = True
    
    row = {
        'gat_no': gno,
        'area_acres': sdata.get('area_acres'),
        'area_ha': sdata.get('area_ha'),
        'texture': sdata.get('texture'),
        'clay_pct': sdata.get('clay'),
        'ph': sdata.get('ph'),
        'soc_pct': sdata.get('soc'),
        'caco3_pct': sdata.get('caco3'),
        'nitrogen_kg_ha': sdata.get('nitrogen'),
        'phosphorus_kg_ha': sdata.get('phosphorus'),
        'potassium_kg_ha': sdata.get('potassium'),
        'ec_ds_m': sdata.get('ec'),
    }
    
    limiters_set = set()
    for c in crops:
        ev = crop_suitability_engine.evaluate_crop_suitability(c, s_opt, w_indicators, gno)
        row[f'{c}_score'] = ev['suitability_score']
        row[f'{c}_class'] = ev['final_suitability_class']
        for lf in ev['limiting_factors']:
            if lf['class'] in ['N', 'S3']:
                limiters_set.add(lf['parameter'])
                
    row['primary_limiting_factors'] = "; ".join(sorted(limiters_set))
    csv_rows.append(row)

# Write to backend GIS data
output_path = Path("app/gis/all_gats_crop_suitability_master.csv")
with open(output_path, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys()))
    writer.writeheader()
    writer.writerows(csv_rows)

print(f"Generated CSV with {len(csv_rows)} Gats at {output_path.resolve()}")

# Also copy to frontend public directory so user can download directly from frontend
frontend_public = Path("../frontend/public/data/all_gats_crop_suitability_master.csv")
frontend_public.parent.mkdir(parents=True, exist_ok=True)
with open(frontend_public, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys()))
    writer.writeheader()
    writer.writerows(csv_rows)

print(f"Copied CSV to frontend public at {frontend_public.resolve()}")
