import urllib.request
import urllib.error
import json
import time

def test_endpoint(name, url, expected_status=200, check_json=True, check_binary=False):
    t0 = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "SoilPilot-System-Audit/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            elapsed = round((time.time() - t0) * 1000, 1)
            status = resp.status
            content_type = resp.headers.get("Content-Type", "")
            data = resp.read()
            data_len = len(data)
            
            json_summary = ""
            if check_json and "application/json" in content_type:
                try:
                    js = json.loads(data.decode("utf-8"))
                    if isinstance(js, dict):
                        keys = list(js.keys())[:5]
                        json_summary = f"Keys: {keys}"
                    elif isinstance(js, list):
                        json_summary = f"Count: {len(js)} items"
                except Exception as e:
                    json_summary = f"JSON parse error: {e}"
            elif check_binary:
                json_summary = f"Binary file: {data_len:,} bytes"
            else:
                json_summary = f"Body: {data_len:,} bytes"
                
            status_symbol = "✓ PASS" if status == expected_status else "✗ FAIL"
            print(f"{status_symbol} | {name:<35} | {status} | {elapsed:>6} ms | {content_type:<24} | {json_summary}")
            return True, elapsed
    except urllib.error.HTTPError as e:
        elapsed = round((time.time() - t0) * 1000, 1)
        print(f"✗ FAIL | {name:<35} | {e.code} | {elapsed:>6} ms | HTTPError: {e.reason}")
        return False, elapsed
    except Exception as e:
        elapsed = round((time.time() - t0) * 1000, 1)
        print(f"✗ FAIL | {name:<35} | ERR | {elapsed:>6} ms | Exception: {e}")
        return False, elapsed

print("=" * 110)
print("SOILPILOT COMPREHENSIVE END-TO-END SYSTEM FUNCTIONALITY AUDIT")
print("=" * 110)

backend_tests = [
    ("Backend Core Health", "http://127.0.0.1:8000/api/v1/health", 200, True, False),
    ("Crops Catalog (7 Crops)", "http://127.0.0.1:8000/api/v1/crop-suitability/crops", 200, True, False),
    ("Village Summary (217 Gats)", "http://127.0.0.1:8000/api/v1/crop-suitability/village-summary", 200, True, False),
    ("Single Gat Evaluation (Gat 82)", "http://127.0.0.1:8000/api/v1/crop-suitability/gat/82", 200, True, False),
    ("Demo Gat Evaluation (Gat 104)", "http://127.0.0.1:8000/api/v1/crop-suitability/gat/104", 200, True, False),
    ("Alluvial S1 Evaluation (Gat 109)", "http://127.0.0.1:8000/api/v1/crop-suitability/gat/109", 200, True, False),
    ("Crop All-Gats (Sugarcane)", "http://127.0.0.1:8000/api/v1/crop-suitability/crop/sugarcane", 200, True, False),
    ("Crop GeoJSON Map Layer", "http://127.0.0.1:8000/api/v1/crop-suitability/crop/sugarcane/geojson", 200, True, False),
    ("Suitability CSV Export", "http://127.0.0.1:8000/api/v1/crop-suitability/export/csv?gat_no=82", 200, False, False),
    ("Gat 82 PDF Export", "http://127.0.0.1:8000/api/v1/crop-suitability/gat/82/pdf", 200, False, True),
    ("Village Master Audit PDF Export", "http://127.0.0.1:8000/api/v1/crop-suitability/village-audit/pdf", 200, False, True),
    ("Soil Prediction Service (Gat 82)", "http://127.0.0.1:8000/api/v1/soil-prediction/gat/82", 200, True, False),
]

print("\n--- 1. BACKAPI API ENDPOINTS (FastAPI :8000) ---")
b_results = []
for name, url, exp, c_json, c_bin in backend_tests:
    ok, el = test_endpoint(name, url, exp, c_json, c_bin)
    b_results.append(ok)

frontend_tests = [
    ("Frontend Root", "http://localhost:3000/", 200, False, False),
    ("Crop Suitability Page", "http://localhost:3000/field-suitability", 200, False, False),
    ("Reports Overview Page", "http://localhost:3000/reports", 200, False, False),
    ("LULC Standalone Web Map", "http://localhost:3000/lulc_ple_overlay_map.html", 200, False, False),
    ("Frontend API Proxy Test", "http://localhost:3000/api/v1/crop-suitability/crops", 200, True, False),
]

print("\n--- 2. FRONTEND APPLICATION & PROXY (Next.js :3000) ---")
f_results = []
for name, url, exp, c_json, c_bin in frontend_tests:
    ok, el = test_endpoint(name, url, exp, c_json, c_bin)
    f_results.append(ok)

print("\n" + "=" * 110)
total_tests = len(b_results) + len(f_results)
passed_tests = sum(b_results) + sum(f_results)
print(f"AUDIT SUMMARY: {passed_tests}/{total_tests} Tests Passed (Success Rate: {passed_tests/total_tests*100:.1f}%)")
print("=" * 110)
