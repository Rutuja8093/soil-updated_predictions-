import pandas as pd
from pathlib import Path

df = pd.read_csv('frontend/public/data/ple_120_locations_with_lulc.csv')
out_md = Path(r'C:\Users\Rutuja\.gemini\antigravity\brain\a8909b08-4cc3-477f-ad81-16aaf6e83e91\ple_120_locations_spatial_directory.md')

lines = []
lines.append('# Complete Spatial Location Directory (All 120 PLE Points)')
lines.append('**गाव: माळेगाव खुर्द (Malegaon Khurd) | तालुका: बारामती | जिल्हा: पुणे**\n')
lines.append('This directory provides the exact geographic coordinates, cadastral Gat number, Land Use/Land Cover (LULC) classification, and topographic position for all 120 soil monitoring points.\n')

lines.append('## 1. Summary of Spatial Sampling Tiers\n')
lines.append('| Tier | Sampling Series | Number of Points | Primary Purpose | Geographic Locus |')
lines.append('| :---: | :--- | :---: | :--- | :--- |')
lines.append('| **Tier 1** | **Regional Farm Grid (`MAL 1` to `MAL 65`)** | 65 | Village-wide digital soil mapping (DSM) | Across 45+ Gats (Canal to Southern boundary) |')
lines.append('| **Tier 2** | **Progressive Farmer Benchmarks** | 8 | Real-world farmer management audit | Gats 17, 31, 78, 82, 106, 109, 152 |')
lines.append('| **Tier 3** | **KVK Precision Micro-Grid (`KVK1` & `KVK5`)** | 47 | High-density spatial variability & validation | Intensive 10m x 10m grid in Gats 110 & 112 |')
lines.append('| **Total** | **All Monitoring Locations** | **120** | **Comprehensive Village Characterization** | **Entire 1,141.11 Hectares** |\n')

lines.append('## 2. Complete 120 Locations Master Table\n')
lines.append('| # | Sample ID | Gat No. | Latitude (°N) | Longitude (°E) | LULC Class (Dynamic World) | मराठी वर्ग (Land Use) | NDVI | Soil pH | SOC (%) |')
lines.append('| :---: | :--- | :---: | :---: | :---: | :--- | :--- | :---: | :---: | :---: |')

for idx, r in df.iterrows():
    gat = r['gat_name']
    sid = r['sample_id']
    lat = f"{r['latitude']:.6f}"
    lon = f"{r['longitude']:.6f}"
    cls_en = r['lulc_class']
    cls_mr = r['lulc_class_mr']
    ndvi = f"{r['ndvi']:.2f}"
    ph = f"{r['ph']:.2f}"
    oc = f"{r['oc']:.2f}%"
    lines.append(f"| {idx+1} | **{sid}** | {gat} | {lat} | {lon} | {cls_en} | {cls_mr} | {ndvi} | {ph} | {oc} |")

out_md.write_text('\n'.join(lines), encoding='utf-8')
print(f'Wrote {len(lines)} lines to {out_md}')
