import shutil
import os
from pathlib import Path

repo_root = Path("d:/soilpilot-final-0.3-main")
drive_d = Path("D:/")
archive_dir = drive_d / "soilpilot_earlier_predictions_archive"
archive_dir.mkdir(parents=True, exist_ok=True)

# 1. Copy LULC package to D:/LULC_MAPS_AND_PLE_OVERLAY_PACKAGE
lulc_src = repo_root / "LULC_MAPS_AND_PLE_OVERLAY_PACKAGE"
lulc_dest = drive_d / "LULC_MAPS_AND_PLE_OVERLAY_PACKAGE"
if lulc_src.exists():
    shutil.copytree(str(lulc_src), str(lulc_dest), dirs_exist_ok=True)
    print("Copied LULC maps to:", lulc_dest)
    # Safely remove unlocked files from src
    for root, dirs, files in os.walk(str(lulc_src), topdown=False):
        for f in files:
            p = os.path.join(root, f)
            try:
                os.remove(p)
            except Exception as e:
                print(f"Skipping locked file {f}: {e}")
        for d in dirs:
            p = os.path.join(root, d)
            try:
                os.rmdir(p)
            except Exception:
                pass
    try:
        os.rmdir(str(lulc_src))
        print("Removed LULC source folder from repo.")
    except Exception:
        print("Note: LULC folder remains with only currently open/locked file(s). All contents backed up to D:/LULC_MAPS_AND_PLE_OVERLAY_PACKAGE.")

# 2. Move earlier prediction folders to archive on drive D
old_folders = [
    "ALL_FINAL_DSM_RESULTS",
    "FINAL_COMBINED_PREDICTION_SYSTEM",
    "MALEGAON_SOIL_PREDICTION_PRODUCTION_PACKAGE",
    "STANDALONE_SOIL_PREDICTION_ENGINE_FOR_EXTERNAL_PROJECT",
    "MalegaonKh_DSM_Project_2026",
    "EXPORTED_GEOTIFFS_MALEGAON_KHURD",
    "weather data_crop suitability",
    ".pytest_cache",
]

for f in old_folders:
    src_f = repo_root / f
    dest_f = archive_dir / f
    if src_f.exists():
        try:
            if dest_f.exists():
                shutil.rmtree(dest_f)
            shutil.move(str(src_f), str(dest_f))
            print("Archived old prediction folder to Drive D:", f)
        except Exception as e:
            print(f"Move failed for {f}, attempting copy + clean: {e}")
            shutil.copytree(str(src_f), str(dest_f), dirs_exist_ok=True)
            for root, dirs, files in os.walk(str(src_f), topdown=False):
                for file in files:
                    try:
                        os.remove(os.path.join(root, file))
                    except Exception:
                        pass
                for d in dirs:
                    try:
                        os.rmdir(os.path.join(root, d))
                    except Exception:
                        pass
            try:
                os.rmdir(str(src_f))
            except Exception:
                pass

# 3. Clean up root temporary files/scratch scripts
temp_root_files = [
    "s1_gats_summary.json",
]
for tf in temp_root_files:
    p = repo_root / tf
    if p.exists():
        try:
            shutil.move(str(p), str(archive_dir / tf))
            print("Moved temporary file to archive:", tf)
        except Exception:
            pass

# Clean up temporary scripts in backend root
temp_backend_scripts = [
    "generate_65_points_map.py",
    "generate_enhanced_location_maps.py",
    "generate_lulc_figure.py",
    "generate_lulc_map_viewer.py",
    "overlay_ple_lulc.py",
    "package_lulc_deliverables.py",
    "integrate_26_nov_predictions.py",
    "generate_suitability_report_doc.py",
    "generate_detailed_suitability_calculation_report.py",
]
backend_archive = archive_dir / "backend_temp_scripts"
backend_archive.mkdir(parents=True, exist_ok=True)
for bs in temp_backend_scripts:
    bp = repo_root / "backend" / bs
    if bp.exists():
        try:
            shutil.move(str(bp), str(backend_archive / bs))
            print("Moved temporary backend script to archive:", bs)
        except Exception:
            pass

print("Cleanup process finished.")
