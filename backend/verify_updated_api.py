import urllib.request
import json

def test():
    req = urllib.request.urlopen("http://localhost:3000/api/v1/crop-suitability/gat/100")
    d = json.loads(req.read().decode("utf-8"))
    print("=== LIVE FRONTEND PROXY /gat/100 RESULTS ===")
    for ev in d.get("evaluations", []):
        crop = ev["crop_name"]
        cls = ev["final_suitability_class"]
        score = ev["suitability_score"]
        tex_limits = [lf for lf in ev["limiting_factors"] if "textur" in lf["parameter"].lower() or "clay" in str(lf.get("value","")).lower()]
        tex_status = f"Textural Class = {tex_limits[0]['class']}" if tex_limits else "OK"
        print(f"  * {crop:<12}: Class {cls} ({score}%) | {tex_status}")

if __name__ == "__main__":
    test()
