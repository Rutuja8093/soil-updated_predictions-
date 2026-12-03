import urllib.request
import json
import sys

def audit_crop_suitability():
    from app.gis.gat_soil_extractor import gat_soil_extractor
    from app.gis.crop_suitability_engine import crop_suitability_engine
    from app.gis.weather_processor import weather_processor
    
    weather = weather_processor.compute_climatological_normals().get("historical_30yr", {})
    crops = [c for c in crop_suitability_engine.get_supported_crops() if c.get("crop_code") in {"sugarcane", "onion", "pomegranate", "soybean", "tomato", "maize", "banana"}]
    
    all_soils = gat_soil_extractor.extract_all_gat_soil_indicators()
    print(f"Total Gats loaded: {len(all_soils)}")
    
    results_by_crop = {}
    for c in crops:
        code = c["crop_code"]
        name = c["crop_name"]
        name_mr = c["crop_name_mr"]
        
        gat_scores = []
        for gat_no, soil in all_soils.items():
            res = crop_suitability_engine.evaluate_crop_suitability(
                crop_code=code,
                soil_indicators={**soil, "irrigation_available": True},
                weather_indicators=weather,
                gat_no=str(gat_no)
            )
            cls = res.get("final_suitability_class")
            score = res.get("suitability_score", 0)
            limiting = res.get("limiting_factors", [])
            gat_scores.append({
                "gat_no": str(gat_no),
                "class": cls,
                "score": score,
                "limiting_count": len(limiting),
                "limiting_params": [lf["parameter"] for lf in limiting]
            })
        
        # Sort by score descending
        gat_scores.sort(key=lambda x: x["score"], reverse=True)
        results_by_crop[code] = {
            "name": name,
            "name_mr": name_mr,
            "gats": gat_scores
        }

    print("\n" + "="*80)
    print("MALEGAON KHURD - CROP SUITABILITY AUDIT (ALL 217 GATS)")
    print("="*80)
    
    for code, data in results_by_crop.items():
        gats = data["gats"]
        s1 = [g for g in gats if g["class"] == "S1"]
        s2 = [g for g in gats if g["class"] == "S2"]
        s3 = [g for g in gats if g["class"] == "S3"]
        n = [g for g in gats if g["class"] == "N"]
        
        print(f"\n🌾 {data['name'].upper()} ({data['name_mr']}) [{code}]:")
        print(f"   Distribution -> S1 (Highly Suitable): {len(s1)} Gats ({len(s1)*100/len(gats):.1f}%)")
        print(f"                -> S2 (Moderately Suitable): {len(s2)} Gats ({len(s2)*100/len(gats):.1f}%)")
        print(f"                -> S3 (Marginally Suitable): {len(s3)} Gats ({len(s3)*100/len(gats):.1f}%)")
        print(f"                -> N  (Not Suitable):        {len(n)} Gats ({len(n)*100/len(gats):.1f}%)")
        
        top_high = gats[:5]
        top_str = ", ".join([f"Gat {g['gat_no']} ({g['class']}, {g['score']}%)" for g in top_high])
        print(f"   Top 5 High-Suitability Gats: {top_str}")

if __name__ == "__main__":
    audit_crop_suitability()
