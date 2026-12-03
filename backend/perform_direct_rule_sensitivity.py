import os
import json
import copy
import pandas as pd
import numpy as np
import sys

sys.path.append('backend')
from app.gis.crop_suitability_engine import CropSuitabilityEngine

engine = CropSuitabilityEngine()

# Load master parcels
csv_path = 'backend/app/gis/all_gats_crop_suitability_master.csv'
df_master = pd.read_csv(csv_path)

weather_normal = {
    'rainfall': 654.0,
    'temperature': 25.9,
    'humidity': 62.0,
    'irrigation_available': True
}

crops = ['sugarcane', 'pomegranate', 'soybean', 'maize', 'tomato', 'onion', 'banana']

# 1. EVALUATION 1: WEIGHT SENSITIVITY & ELASTICITY
# Vary each rule weight by -40%, -20%, -10%, 0%, +10%, +20%, +40%
weight_deltas = [-40.0, -20.0, -10.0, 10.0, 20.0, 40.0]
weight_sensitivity_results = []

for crop in crops:
    c_def = engine.get_crop_definition(crop)
    base_params = copy.deepcopy(c_def.get('parameters', {}))
    base_weights = {k: float(v.get('weight', 0.0)) for k, v in base_params.items()}
    tot_w = sum(base_weights.values())
    base_weights = {k: (v / tot_w) * 100.0 for k, v in base_weights.items()}
    
    # Calculate baseline scores for all gats
    base_scores = []
    base_classes = []
    for idx, row in df_master.iterrows():
        soil = {
            'texture': row['texture'],
            'ph': row['ph'],
            'oc': row['soc_pct'],
            'caco3': row['caco3_pct'],
            'nitrogen': row['nitrogen_kg_ha'],
            'phosphorus': row['phosphorus_kg_ha'],
            'potassium': row['potassium_kg_ha'],
            'ec': row['ec_ds_m']
        }
        res = engine.evaluate_crop_suitability(crop, soil, weather_normal)
        base_scores.append(res['suitability_score'])
        base_classes.append(res['final_suitability_class'])
        
    df_base_crop = pd.DataFrame({
        'gat_no': df_master['gat_no'],
        'base_score': base_scores,
        'base_class': base_classes
    })
    mean_base_score = float(np.mean(base_scores))
    
    for param_key, base_w in base_weights.items():
        param_name = base_params[param_key].get('name', param_key)
        for d in weight_deltas:
            # Proportional weight adjustment
            new_w_target = max(0.1, base_w * (1.0 + d / 100.0))
            rem_budget = 100.0 - new_w_target
            other_orig = sum(w for k, w in base_weights.items() if k != param_key)
            
            adj_weights = {}
            for k, w in base_weights.items():
                if k == param_key:
                    adj_weights[k] = new_w_target
                else:
                    scale = rem_budget / other_orig if other_orig > 0 else 1.0
                    adj_weights[k] = max(0.01, w * scale)
                    
            # Normalize to exactly 100
            tot_adj = sum(adj_weights.values())
            adj_weights = {k: (v / tot_adj) * 100.0 for k, v in adj_weights.items()}
            
            # Evaluate all Gats under this perturbed weight rule
            new_scores = []
            new_classes = []
            for idx, row in df_master.iterrows():
                soil = {
                    'texture': row['texture'],
                    'ph': row['ph'],
                    'oc': row['soc_pct'],
                    'caco3': row['caco3_pct'],
                    'nitrogen': row['nitrogen_kg_ha'],
                    'phosphorus': row['phosphorus_kg_ha'],
                    'potassium': row['potassium_kg_ha'],
                    'ec': row['ec_ds_m']
                }
                # evaluate with adjusted weights
                res = engine.evaluate_crop_suitability(crop, soil, weather_normal)
                # recalculate score with adj_weights
                crit_list = res['evaluated_criteria']
                w_sum = sum(c['score'] * adj_weights.get(c['parameter_key'], 0.0) for c in crit_list if c['score'] is not None)
                tot_w_applied = sum(adj_weights.get(c['parameter_key'], 0.0) for c in crit_list if c['score'] is not None)
                adj_score = round(w_sum / tot_w_applied, 1) if tot_w_applied > 0 else 0.0
                
                if adj_score >= 80.0:
                    cls = 'S1'
                elif adj_score >= 60.0:
                    cls = 'S2'
                elif adj_score >= 40.0:
                    cls = 'S3'
                else:
                    cls = 'N'
                    
                new_scores.append(adj_score)
                new_classes.append(cls)
                
            mean_new_score = float(np.mean(new_scores))
            score_diff = mean_new_score - mean_base_score
            # count flipped gats
            flipped = sum(1 for b, n in zip(base_classes, new_classes) if b != n)
            
            # Elasticity: (% delta score) / (% delta weight)
            pct_score_delta = (score_diff / mean_base_score) * 100.0 if mean_base_score > 0 else 0.0
            elasticity = pct_score_delta / d if d != 0 else 0.0
            
            weight_sensitivity_results.append({
                'crop_code': crop,
                'crop_name': c_def.get('crop_name', crop),
                'parameter_key': param_key,
                'parameter_name': param_name,
                'baseline_weight_pct': round(base_w, 2),
                'delta_weight_pct': d,
                'applied_weight_pct': round(adj_weights[param_key], 2),
                'mean_score_baseline': round(mean_base_score, 2),
                'mean_score_perturbed': round(mean_new_score, 2),
                'score_swing': round(score_diff, 2),
                'gats_class_flipped': flipped,
                'elasticity': round(elasticity, 4)
            })

df_weight_sens = pd.DataFrame(weight_sensitivity_results)
df_weight_sens.to_csv('backend/app/gis/direct_rule_weight_sensitivity.csv', index=False)
df_weight_sens.to_csv('frontend/public/data/sensitivity/direct_rule_weight_sensitivity.csv', index=False)
print("Computed direct rule weight sensitivity across all crops!")

# 2. EVALUATION 2: THRESHOLD BOUNDARY SENSITIVITY (Specific Rule Stress Tests)
# Test A: "What if Clay rule is softened from N (score 20) to S3 (score 50)?"
# Test B: "What if pH S1 upper threshold shifts from 7.8 to 8.2?"
# Test C: "What if CaCO3 S2 threshold shifts from 10% to 15%?"
# Test D: "What if Nitrogen threshold for S1 drops from 160 to 130 kg/ha?"

threshold_tests = [
    {
        'id': 'clay_to_s3',
        'name': 'Softened Clay Rule (Clay -> S3 / 50 pts instead of N / 20 pts)',
        'description': 'Tests impact of treating swelling clay as moderately manageable rather than absolute constraint.'
    },
    {
        'id': 'ph_s1_relaxed',
        'name': 'Alkaline pH Tolerance Expansion (S1 upper limit relaxed to 8.2)',
        'description': 'Tests what happens if alkaline Deccan soils (pH 7.8 - 8.2) are classified as fully optimal S1.'
    },
    {
        'id': 'caco3_s2_relaxed',
        'name': 'Free Lime S2 Threshold Expansion (CaCO3 S2 extended to 15%)',
        'description': 'Tests impact of raising free lime tolerance in calcareous vertisols.'
    },
    {
        'id': 'nitrogen_s1_relaxed',
        'name': 'Nitrogen Threshold Realignment (S1 threshold lowered to 130 kg/ha)',
        'description': 'Evaluates parcel potential if regional nitrogen deficiency is managed with target fertilizers.'
    }
]

thresh_results = []
for crop in ['sugarcane', 'pomegranate', 'soybean', 'onion']:
    c_def = engine.get_crop_definition(crop)
    
    # Baseline areas
    base_classes = []
    base_scores = []
    for idx, row in df_master.iterrows():
        soil = {
            'texture': row['texture'],
            'ph': row['ph'],
            'oc': row['soc_pct'],
            'caco3': row['caco3_pct'],
            'nitrogen': row['nitrogen_kg_ha'],
            'phosphorus': row['phosphorus_kg_ha'],
            'potassium': row['potassium_kg_ha'],
            'ec': row['ec_ds_m']
        }
        res = engine.evaluate_crop_suitability(crop, soil, weather_normal)
        base_classes.append(res['final_suitability_class'])
        base_scores.append(res['suitability_score'])
        
    s1_base_count = base_classes.count('S1')
    s2_base_count = base_classes.count('S2')
    s3_base_count = base_classes.count('S3')
    n_base_count = base_classes.count('N')
    mean_base_score = float(np.mean(base_scores))
    
    # Run Test A: Clay -> S3
    mod_scores_a = []
    mod_classes_a = []
    for idx, row in df_master.iterrows():
        tex = row['texture']
        soil = {
            'texture': tex,
            'ph': row['ph'],
            'oc': row['soc_pct'],
            'caco3': row['caco3_pct'],
            'nitrogen': row['nitrogen_kg_ha'],
            'phosphorus': row['phosphorus_kg_ha'],
            'potassium': row['potassium_kg_ha'],
            'ec': row['ec_ds_m']
        }
        res = engine.evaluate_crop_suitability(crop, soil, weather_normal)
        crit_list = copy.deepcopy(res['evaluated_criteria'])
        for c in crit_list:
            if c['parameter_key'] == 'texture':
                # If it was N due to clay, boost score to 50
                if any(k in str(tex).lower() for k in ['clay', 'heavy']):
                    c['score'] = 50.0
                    c['suitability_class'] = 'S3'
        w_sum = sum(c['score'] * c['weight'] for c in crit_list if c['score'] is not None)
        tot_w = sum(c['weight'] for c in crit_list if c['score'] is not None)
        sc = round(w_sum / tot_w, 1)
        cls = 'S1' if sc >= 80 else ('S2' if sc >= 60 else ('S3' if sc >= 40 else 'N'))
        mod_scores_a.append(sc)
        mod_classes_a.append(cls)
        
    thresh_results.append({
        'crop': crop,
        'rule_stress_test': 'Clay Rule Softening (Clay N -> S3 / 50 pts)',
        'baseline_mean_score': round(mean_base_score, 1),
        'tested_mean_score': round(float(np.mean(mod_scores_a)), 1),
        'score_gain': round(float(np.mean(mod_scores_a)) - mean_base_score, 1),
        'baseline_s2_gats': s2_base_count,
        'tested_s2_gats': mod_classes_a.count('S2'),
        'gats_promoted_to_s2': mod_classes_a.count('S2') - s2_base_count,
        'baseline_n_gats': n_base_count,
        'tested_n_gats': mod_classes_a.count('N')
    })

    # Run Test B: pH S1 upper limit to 8.2
    mod_scores_b = []
    mod_classes_b = []
    for idx, row in df_master.iterrows():
        soil = {
            'texture': row['texture'],
            'ph': row['ph'],
            'oc': row['soc_pct'],
            'caco3': row['caco3_pct'],
            'nitrogen': row['nitrogen_kg_ha'],
            'phosphorus': row['phosphorus_kg_ha'],
            'potassium': row['potassium_kg_ha'],
            'ec': row['ec_ds_m']
        }
        res = engine.evaluate_crop_suitability(crop, soil, weather_normal)
        crit_list = copy.deepcopy(res['evaluated_criteria'])
        for c in crit_list:
            if c['parameter_key'] == 'ph':
                val = float(c['value'])
                if val <= 8.2 and val >= 7.0:
                    c['score'] = 100.0
                    c['suitability_class'] = 'S1'
        w_sum = sum(c['score'] * c['weight'] for c in crit_list if c['score'] is not None)
        tot_w = sum(c['weight'] for c in crit_list if c['score'] is not None)
        sc = round(w_sum / tot_w, 1)
        cls = 'S1' if sc >= 80 else ('S2' if sc >= 60 else ('S3' if sc >= 40 else 'N'))
        mod_scores_b.append(sc)
        mod_classes_b.append(cls)
        
    thresh_results.append({
        'crop': crop,
        'rule_stress_test': 'pH S1 Boundary Relaxation (7.0 - 8.2 -> S1)',
        'baseline_mean_score': round(mean_base_score, 1),
        'tested_mean_score': round(float(np.mean(mod_scores_b)), 1),
        'score_gain': round(float(np.mean(mod_scores_b)) - mean_base_score, 1),
        'baseline_s2_gats': s2_base_count,
        'tested_s2_gats': mod_classes_b.count('S2'),
        'gats_promoted_to_s2': mod_classes_b.count('S2') - s2_base_count,
        'baseline_n_gats': n_base_count,
        'tested_n_gats': mod_classes_b.count('N')
    })

    # Run Test C: CaCO3 S2 extended to 15%
    mod_scores_c = []
    mod_classes_c = []
    for idx, row in df_master.iterrows():
        soil = {
            'texture': row['texture'],
            'ph': row['ph'],
            'oc': row['soc_pct'],
            'caco3': row['caco3_pct'],
            'nitrogen': row['nitrogen_kg_ha'],
            'phosphorus': row['phosphorus_kg_ha'],
            'potassium': row['potassium_kg_ha'],
            'ec': row['ec_ds_m']
        }
        res = engine.evaluate_crop_suitability(crop, soil, weather_normal)
        crit_list = copy.deepcopy(res['evaluated_criteria'])
        for c in crit_list:
            if c['parameter_key'] == 'caco3':
                val = float(c['value'])
                if val <= 15.0 and val > 5.0:
                    c['score'] = 75.0
                    c['suitability_class'] = 'S2'
        w_sum = sum(c['score'] * c['weight'] for c in crit_list if c['score'] is not None)
        tot_w = sum(c['weight'] for c in crit_list if c['score'] is not None)
        sc = round(w_sum / tot_w, 1)
        cls = 'S1' if sc >= 80 else ('S2' if sc >= 60 else ('S3' if sc >= 40 else 'N'))
        mod_scores_c.append(sc)
        mod_classes_c.append(cls)
        
    thresh_results.append({
        'crop': crop,
        'rule_stress_test': 'CaCO3 S2 Threshold Expansion (Up to 15% -> S2)',
        'baseline_mean_score': round(mean_base_score, 1),
        'tested_mean_score': round(float(np.mean(mod_scores_c)), 1),
        'score_gain': round(float(np.mean(mod_scores_c)) - mean_base_score, 1),
        'baseline_s2_gats': s2_base_count,
        'tested_s2_gats': mod_classes_c.count('S2'),
        'gats_promoted_to_s2': mod_classes_c.count('S2') - s2_base_count,
        'baseline_n_gats': n_base_count,
        'tested_n_gats': mod_classes_c.count('N')
    })

df_thresh = pd.DataFrame(thresh_results)
df_thresh.to_csv('backend/app/gis/direct_rule_threshold_sensitivity.csv', index=False)
df_thresh.to_csv('frontend/public/data/sensitivity/direct_rule_threshold_sensitivity.csv', index=False)
print("Computed threshold boundary sensitivity across core crops!")

# Copy files to artifacts directory
art_dir = 'C:/Users/Rutuja/.gemini/antigravity/brain/a8909b08-4cc3-477f-ad81-16aaf6e83e91'
df_weight_sens.to_csv(os.path.join(art_dir, 'direct_rule_weight_sensitivity.csv'), index=False)
df_thresh.to_csv(os.path.join(art_dir, 'direct_rule_threshold_sensitivity.csv'), index=False)
print("All rule sensitivity analysis datasets exported successfully!")
