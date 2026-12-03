import json
import sys
from app.gis.gat_soil_extractor import gat_soil_extractor
from app.gis.crop_suitability_engine import crop_suitability_engine
from app.gis.weather_processor import weather_processor

with open('../frontend/public/data/gat_farmers.json', 'r', encoding='utf-8') as f:
    farmer_db = json.load(f).get('by_gat', {})

weather = weather_processor.compute_climatological_normals().get('historical_30yr', {})
all_soils = gat_soil_extractor.extract_all_gat_soil_indicators()

crops = ['sugarcane', 'soybean', 'maize', 'onion', 'tomato', 'pomegranate', 'banana']

print("="*80)
print("HIGH CROP SUITABILITY (S1 >= 80% / TOP S2) GAT PARCELS & FARMER NAMES")
print("Malegaon Khurd, Baramati, Pune (217 Total Gats)")
print("="*80)

for crop_code in crops:
    c_def = crop_suitability_engine.get_crop_definition(crop_code)
    crop_name = c_def.get('crop_name')
    crop_name_mr = c_def.get('crop_name_mr')
    
    gat_scores = []
    for gat_no, soil in all_soils.items():
        res = crop_suitability_engine.evaluate_crop_suitability(
            crop_code=crop_code,
            soil_indicators={**soil, 'irrigation_available': True},
            weather_indicators=weather,
            gat_no=str(gat_no)
        )
        cls = res.get('final_suitability_class')
        score = res.get('suitability_score', 0)
        
        farmers = farmer_db.get(str(gat_no), [])
        farmer_names = [f.get('name') for f in farmers if f.get('name')]
        top_farmer = farmer_names[0] if farmer_names else 'शेतकरी नोंद उपलब्ध नाही'
        
        gat_scores.append({
            'gat_no': str(gat_no),
            'class': cls,
            'score': score,
            'primary_farmer': top_farmer,
            'total_farmers': len(farmer_names),
            'area_ha': soil.get('area_ha'),
            'area_acres': soil.get('area_acres'),
        })
    
    gat_scores.sort(key=lambda x: x['score'], reverse=True)
    
    s1_gats = [g for g in gat_scores if g['class'] == 'S1']
    s2_gats = [g for g in gat_scores if g['class'] == 'S2']
    
    print(f"\n--- {crop_name.upper()} ({crop_name_mr}) [{crop_code}] ---")
    if s1_gats:
        print(f"Total S1 Highly Suitable Gats: {len(s1_gats)} Gats (>= 80%)")
        for idx, g in enumerate(s1_gats[:10], 1):
            print(f"  {idx}. Gat {g['gat_no']:>3} | Score: {g['score']:.1f}% ({g['class']}) | Area: {g['area_acres']:.1f} Ac | Farmer: {g['primary_farmer']}")
    else:
        print(f"No S1. Top S2 Moderately Suitable Gats: {len(s2_gats)} Gats")
        for idx, g in enumerate(s2_gats[:10], 1):
            print(f"  {idx}. Gat {g['gat_no']:>3} | Score: {g['score']:.1f}% ({g['class']}) | Area: {g['area_acres']:.1f} Ac | Farmer: {g['primary_farmer']}")
