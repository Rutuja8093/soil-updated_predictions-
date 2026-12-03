import csv

with open('../frontend/public/data/all_gats_soil_texture_table.csv', encoding='utf-8') as f:
    rows = list(csv.DictReader(f))

with open('all_gats_table_display.txt', 'w', encoding='utf-8') as out:
    for r in rows:
        ac = round(float(r['area_acres']), 2) if r['area_acres'] else '-'
        s = r['sand_pct']
        si = r['silt_pct']
        c = r['clay_pct']
        tot = r['total_pct']
        cls = r['calculated_usda_class']
        typ = r['icar_soil_type']
        rate = r['textural_suitability'].split(' ')[0]
        pts = "(20 pts)" if rate == 'N' else ("(75 pts)" if rate == 'S2' else "(100 pts)")
        out.write(f"| {r['gat_no']} | {ac} | {s}% | {si}% | {c}% | {tot}% | {cls} | {typ} | {rate} {pts} |\n")

print(f"Generated {len(rows)} rows in all_gats_table_display.txt")
