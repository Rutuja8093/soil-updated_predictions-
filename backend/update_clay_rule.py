import json

def update_rules(path):
    with open(path, 'r', encoding='utf-8') as f:
        d = json.load(f)
        
    for c_code, c_data in d.get('crops', {}).items():
        tex = c_data.get('parameters', {}).get('texture')
        if not tex:
            continue
        # Remove 'Clay' from s1, s2, s3
        tex['s1'] = [x for x in tex.get('s1', []) if x.strip().lower() != 'clay']
        tex['s2'] = [x for x in tex.get('s2', []) if x.strip().lower() != 'clay']
        tex['s3'] = [x for x in tex.get('s3', []) if x.strip().lower() != 'clay']
        
        # Ensure 'Clay' and 'Very Heavy Clay' are in n
        n_list = tex.get('n', [])
        n_lower = [x.strip().lower() for x in n_list]
        if 'clay' not in n_lower:
            n_list.append('Clay')
        if 'very heavy clay' not in n_lower:
            n_list.append('Very Heavy Clay')
        tex['n'] = n_list
        print(f"Updated {c_code}: s1={tex['s1']} | n={tex['n']}")
    
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(d, f, indent=2, ensure_ascii=False)
    print("Successfully wrote:", path)

if __name__ == "__main__":
    update_rules('app/gis/crop_suitability_rules.json')
    update_rules('../frontend/public/data/crop_suitability_rules.json')
