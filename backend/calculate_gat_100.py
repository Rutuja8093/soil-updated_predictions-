import json
from app.gis.gat_soil_extractor import gat_soil_extractor
from app.gis.crop_suitability_engine import crop_suitability_engine
from app.gis.weather_processor import weather_processor

soil = gat_soil_extractor.get_soil_indicators_for_gat('100')
weather_full = weather_processor.compute_climatological_normals()
weather = weather_full.get('historical_30yr', {})

print("="*80)
print("GAT 100 - BASIC PROFILE & SOIL INDICATORS")
print("="*80)
print(f"Gat Number: {soil.get('gat_no')}")
print(f"Village: {soil.get('village')}")
print(f"Area: {soil.get('area_ha')} ha ({soil.get('area_acres')} Acres)")
print(f"Centroid: {soil.get('centroid')}")
print(f"Soil Texture: {soil.get('texture')}")
print(f"Soil pH: {soil.get('ph')}")
print(f"Soil Organic Carbon (SOC): {soil.get('soc')}%")
print(f"Clay: {soil.get('clay')}% | Sand: {soil.get('sand')}% | Silt: {soil.get('silt')}%")
print(f"CaCO3 (Free Lime): {soil.get('caco3')}%")
print(f"Available Nitrogen (N): {soil.get('nitrogen')} kg/ha")
print(f"Available Phosphorus (P): {soil.get('phosphorus')} kg/ha")
print(f"Available Potassium (K): {soil.get('potassium')} kg/ha")
print(f"Electrical Conductivity (EC): {soil.get('ec')} dS/m")
print(f"Bulk Density (BD): {soil.get('bd')} g/cm3")
print(f"Slope: {soil.get('slope')}%")

print("\n" + "="*80)
print("WEATHER / CLIMATIC NORMALS (30-Year Baseline)")
print("="*80)
print(f"Annual Rainfall: {weather.get('annual_rainfall_mm')} mm")
print(f"Kharif Rainfall: {weather.get('kharif_rainfall_mm')} mm")
print(f"Rabi Rainfall: {weather.get('rabi_rainfall_mm')} mm")
print(f"Mean Temperature: {weather.get('mean_temperature_c')} deg C")
print(f"Relative Humidity: {weather.get('relative_humidity_pct')}%")

crops = ['sugarcane', 'soybean', 'maize', 'onion', 'tomato', 'pomegranate', 'banana']

for crop_code in crops:
    res = crop_suitability_engine.evaluate_crop_suitability(
        crop_code=crop_code,
        soil_indicators={**soil, 'irrigation_available': True},
        weather_indicators=weather,
        gat_no='100'
    )
    print("\n" + "="*80)
    print(f"CROP SUITABILITY CALCULATION: {res['crop_name'].upper()} ({res['crop_name_mr']})")
    print(f"Final Class: {res['final_suitability_class']} ({res['class_title']} / {res['class_title_mr']})")
    print(f"Total Suitability Score: {res['suitability_score']}%")
    print("="*80)
    
    print(f"{'Parameter':<28} | {'Value':<12} | {'S1 Range':<16} | {'Class':<5} | {'Score':<5} | {'Weight':<6} | {'Weighted Pts'}")
    print("-" * 95)
    
    c_def = crop_suitability_engine.get_crop_definition(crop_code)
    p_defs = c_def.get('parameters', {})
    
    total_weighted = 0.0
    total_weights = 0.0
    for crit in res['evaluated_criteria']:
        pk = crit['parameter_key']
        pdef = p_defs.get(pk, {})
        s1_fmt = str(pdef.get('s1', 'N/A'))
        val_fmt = f"{crit['value']} {crit['unit']}" if crit['value'] is not None else "N/A"
        sc = crit['score'] if crit['score'] is not None else 0
        w = crit['weight']
        weighted_val = (sc * w) / 100.0
        total_weighted += (sc * w)
        total_weights += w
        print(f"{crit['parameter_name']:<28} | {val_fmt:<12} | {s1_fmt:<16} | {crit['suitability_class']:<5} | {sc:<5} | {w:<6.1f}% | {weighted_val:.2f}")
    
    print("-" * 95)
    calc_final = total_weighted / total_weights if total_weights > 0 else 0
    print(f"Total Weights: {total_weights:.1f}% | Weighted Sum: {total_weighted:.1f} | Calculated Score: {calc_final:.1f}%")
    print(f"Limiting Factors ({len(res['limiting_factors'])}):")
    for lf in res['limiting_factors']:
        print(f"  * {lf['parameter']}: {lf['value']} {lf['unit']} -> Class {lf['class']} ({lf['explanation']})")
