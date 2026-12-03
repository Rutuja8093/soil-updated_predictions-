from pathlib import Path
from app.services.crop_suitability_pdf_service import crop_suitability_pdf_service

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ARTIFACT_DIR = Path(r"C:\Users\Rutuja\.gemini\antigravity\brain\a8909b08-4cc3-477f-ad81-16aaf6e83e91")
PACKAGE_DIR = PROJECT_ROOT / "LULC_MAPS_AND_PLE_OVERLAY_PACKAGE" / "05_Reports_and_Documentation"
FRONTEND_PUB = PROJECT_ROOT / "frontend" / "public" / "data" / "reports"

PACKAGE_DIR.mkdir(parents=True, exist_ok=True)
FRONTEND_PUB.mkdir(parents=True, exist_ok=True)

# 1. Generate Village-Wide Master Audit PDF
print("Generating Village Master Crop Suitability PDF...")
village_pdf = crop_suitability_pdf_service.generate_village_master_suitability_pdf()

v_files = [
    ARTIFACT_DIR / "SoilPilot_Village_Crop_Suitability_Master_Audit_Malegaon_Khurd.pdf",
    PACKAGE_DIR / "SoilPilot_Village_Crop_Suitability_Master_Audit_Malegaon_Khurd.pdf",
    FRONTEND_PUB / "SoilPilot_Village_Crop_Suitability_Master_Audit_Malegaon_Khurd.pdf",
]
for p in v_files:
    p.write_bytes(village_pdf)
print(f"Saved Village Master PDF ({len(village_pdf)} bytes)")

# 2. Generate Key Representative Gat PDFs
gats_to_generate = [
    ("104", "Demo Farmstead Parcel (Gat 104)"),
    ("109", "Rohan Dipak Taware (Gat 109 - Alluvial S1)"),
    ("110", "KVK Research Plots (Gat 110 - Alluvial S1)"),
    ("1", "North Canal Inlet (Gat 1 - Vertisol)"),
    ("82", "Chandrakant Eknath Kale (Gat 82 - Progressive Farm)"),
    ("152", "Gunwant Kashinath Kate (Gat 152 - Southern Canal)"),
    ("217", "Southern Heavy Vertisol (Gat 217)"),
]

for gat_no, desc in gats_to_generate:
    print(f"Generating PDF for Gat {gat_no} ({desc})...")
    gat_pdf = crop_suitability_pdf_service.generate_gat_crop_suitability_pdf(gat_no)
    fname = f"SoilPilot_Crop_Suitability_Gat_{gat_no}.pdf"
    
    (ARTIFACT_DIR / fname).write_bytes(gat_pdf)
    (PACKAGE_DIR / fname).write_bytes(gat_pdf)
    (FRONTEND_PUB / fname).write_bytes(gat_pdf)
    print(f"Saved {fname} ({len(gat_pdf)} bytes)")

print("All Crop Suitability PDF deliverables generated successfully!")
