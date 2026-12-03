import os
import json
import pandas as pd
import sys

sys.path.append('backend')
from app.gis.crop_suitability_engine import CropSuitabilityEngine

engine = CropSuitabilityEngine()

csv_paths = [
    'backend/app/gis/all_gats_crop_suitability_master.csv',
    'frontend/public/data/all_gats_crop_suitability_master.csv'
]

gat_updates = {
    '106': {
        'texture': 'Silt Clay Loam',
        'clay_pct': 38.0
    },
    '82': {
        'texture': 'Silt Clay',
        'clay_pct': 48.0
    },
    '109': {
        'texture': 'Silt Clay',
        'clay_pct': 44.8
    },
    '78': {
        'texture': 'Silt Clay',
        'ph': 8.42,
        'ec_ds_m': 0.17,
        'soc_pct': 0.60,
        'caco3_pct': 7.70,
        'nitrogen_kg_ha': 138.00,
        'phosphorus_kg_ha': 25.26,
        'potassium_kg_ha': 114.00,
        'clay_pct': 46.0
    },
    '31': {
        'texture': 'Silt Clay Loam',
        'clay_pct': 36.5
    },
    '17': {
        'texture': 'Silt Loam',
        'clay_pct': 22.0
    }
}

weather = {
    'rainfall': 654.0,
    'temperature': 25.9,
    'humidity': 62.0
}

crops = ['sugarcane', 'pomegranate', 'soybean', 'maize', 'tomato', 'onion', 'banana']

for path in csv_paths:
    if not os.path.exists(path):
        continue
    df = pd.read_csv(path)
    df['gat_str'] = df['gat_no'].astype(str)
    
    for gat_str, upd in gat_updates.items():
        idx_match = df[df['gat_str'] == gat_str].index
        if len(idx_match) == 0:
            continue
        idx = idx_match[0]
        
        for k, v in upd.items():
            if k in df.columns:
                df.at[idx, k] = v
                
        soil_inds = {
            'texture': df.at[idx, 'texture'],
            'ph': df.at[idx, 'ph'],
            'oc': df.at[idx, 'soc_pct'],
            'caco3': df.at[idx, 'caco3_pct'],
            'nitrogen': df.at[idx, 'nitrogen_kg_ha'],
            'phosphorus': df.at[idx, 'phosphorus_kg_ha'],
            'potassium': df.at[idx, 'potassium_kg_ha'],
            'ec': df.at[idx, 'ec_ds_m']
        }
        
        for crop in crops:
            try:
                res = engine.evaluate_crop_suitability(crop, soil_inds, weather)
                score_col = f'{crop}_score'
                class_col = f'{crop}_class'
                if score_col in df.columns:
                    df.at[idx, score_col] = round(res['suitability_score'], 1)
                if class_col in df.columns:
                    df.at[idx, class_col] = res['final_suitability_class']
            except Exception as e:
                print(f"Error evaluating {crop} for Gat {gat_str}: {e}")
                
    df.drop(columns=['gat_str'], inplace=True, errors='ignore')
    df.to_csv(path, index=False)
    print(f"Successfully updated and re-evaluated {path}")

# Update farmer_points_soil_predictions_and_texture.csv
pt_csv = 'EXPORTED_GEOTIFFS_MALEGAON_KHURD/farmer_points_soil_predictions_and_texture.csv'
if os.path.exists(pt_csv):
    df_pts = pd.read_csv(pt_csv)
    for idx, row in df_pts.iterrows():
        note = str(row.get('User_Photo_Note', '')).strip().title()
        if note:
            df_pts.at[idx, 'Model_Predicted_Texture'] = note
            df_pts.at[idx, 'Designated_Soil_Class'] = note
    df_pts.to_csv(pt_csv, index=False)
    df_pts.to_csv('frontend/public/data/geotiffs/farmer_points_soil_predictions_and_texture.csv', index=False)
    df_pts.to_csv('C:/Users/Rutuja/.gemini/antigravity/brain/a8909b08-4cc3-477f-ad81-16aaf6e83e91/farmer_points_soil_predictions_and_texture.csv', index=False)
    print(f"Updated {pt_csv}")

print("All master files successfully updated with image soil classes & parameters!")
