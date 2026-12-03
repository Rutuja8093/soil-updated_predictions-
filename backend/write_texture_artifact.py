import csv
from pathlib import Path

csv_path = Path("../frontend/public/data/all_gats_soil_texture_table.csv")
artifact_path = Path(r"C:\Users\Rutuja\.gemini\antigravity\brain\a8909b08-4cc3-477f-ad81-16aaf6e83e91\all_gats_textural_class_table.md")

lines = [
    "# All 217 Gats: Sand, Silt, Clay & Calculated Textural Classification Table",
    "**Village:** Malegaon Khurd (माळेगाव खुर्द) | **Total Parcels:** 217 Gats | **Model:** USDA Particle Size Soil Triangle & ICAR-NBSS&LUP",
    "",
    "## 1. Textural Classification Formula & Logic",
    "- **Clay (चिकणमाती, < 0.002 mm):** The finest particles imparting plasticity and water retention.",
    "- **Silt (पोयटा, 0.002 – 0.05 mm):** Intermediate particles providing workable body and siltiness.",
    "- **Sand (वाळू, 0.05 – 2.0 mm):** Coarsest mineral fractions facilitating aeration and drainage.",
    "",
    "### Standard USDA Triangle Criteria:",
    "1. **Very Heavy Clay (Vertisol):** $\\text{Clay} \\ge 60\\%$. Extreme swell-shrink smectite clay. Very low hydraulic conductivity ($< 1\\text{ mm/hr}$). Rated **N** in standard land evaluation.",
    "2. **Clay:** $\\text{Clay} \\ge 40\\%$, $\\text{Sand} < 45\\%$, $\\text{Silt} < 40\\%$. Rated **S1 / S2** depending on crop.",
    "3. **Silty Clay:** $\\text{Clay} \\ge 40\\%$, $\\text{Silt} \\ge 40\\%$. High nutrient exchange, good workable crumb. Rated **S1**.",
    "4. **Clay Loam:** $\\text{Clay } 27\\% - 40\\%$, $\\text{Sand } 20\\% - 45\\%$, $\\text{Silt } 15\\% - 53\\%$. Rated **S1**.",
    "",
    "---",
    "",
    "## 2. Complete 217 Gats Textural Data Table",
    "",
    "| Gat No. | Sand (%) | Silt (%) | Clay (%) | Total (%) | Calculated USDA Class | ICAR Soil Type | Crop Textural Rating |",
    "| :---: | :---: | :---: | :---: | :---: | :--- | :--- | :---: |"
]

with open(csv_path, encoding="utf-8") as f:
    reader = csv.DictReader(f)
    for r in reader:
        rating_color = "green" if "S1" in r["textural_suitability"] else ("orange" if "S2" in r["textural_suitability"] else "red")
        lines.append(f"| **{r['gat_no']}** | {r['sand_pct']}% | {r['silt_pct']}% | {r['clay_pct']}% | {r['total_pct']}% | **{r['calculated_usda_class']}** | {r['icar_soil_type']} | <span style='color:{rating_color}; font-weight:bold;'>{r['textural_suitability']}</span> |")

artifact_path.parent.mkdir(parents=True, exist_ok=True)
with open(artifact_path, "w", encoding="utf-8") as f:
    f.write("\n".join(lines))

print(f"Wrote artifact with {len(lines)} lines to {artifact_path}")
