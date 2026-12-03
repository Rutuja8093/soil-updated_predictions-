import requests

def test_api():
    base_url = "http://127.0.0.1:8000"
    
    # 1. Test Field Report endpoint
    r = requests.get(f"{base_url}/api/v1/soil-health/field/demo-field-gat-18")
    assert r.status_code == 200, f"Status code: {r.status_code}"
    data = r.json()
    params = data.get("parameters", [])
    keys = [p["key"] for p in params]
    
    print(f"Total parameters returned: {len(params)}")
    for p in params:
        print(f"  {p['sr_no']}. {p['key']} ({p['name']}): {p['value']} {p['unit']} [{p['source']}]")
    
    assert "exchangeable_sodium" not in keys, "exchangeable_sodium still present!"
    assert "esp" not in keys, "esp still present!"
    assert "boron" not in keys, "boron still present!"
    assert "available_boron" not in keys, "available_boron still present!"
    
    # Verify sequential sr_no
    sr_nos = [p["sr_no"] for p in params]
    assert sr_nos == list(range(1, len(params) + 1)), f"sr_nos not sequential: {sr_nos}"
    
    # 2. Test Soil Health Card PDF generation
    r_pdf = requests.get(f"{base_url}/api/v1/reports/demo-field-gat-18/soil-health-card/pdf")
    assert r_pdf.status_code == 200, f"PDF generation failed: {r_pdf.status_code}"
    assert len(r_pdf.content) > 1000, f"PDF too small: {len(r_pdf.content)} bytes"
    print(f"Soil Health Card PDF generated successfully: {len(r_pdf.content)} bytes")

    # 3. Test Detailed Report PDF generation
    r_det = requests.get(f"{base_url}/api/v1/reports/demo-field-gat-18/detailed/pdf")
    assert r_det.status_code == 200, f"Detailed PDF generation failed: {r_det.status_code}"
    assert len(r_det.content) > 1000, f"Detailed PDF too small: {len(r_det.content)} bytes"
    print(f"Detailed Report PDF generated successfully: {len(r_det.content)} bytes")

    # 4. Test Gat 104 (Predicted parcel)
    r104 = requests.get(f"{base_url}/api/v1/soil-health/field/demo-field-gat-104")
    assert r104.status_code == 200
    params104 = r104.json().get("parameters", [])
    keys104 = [p["key"] for p in params104]
    assert "exchangeable_sodium" not in keys104
    assert "esp" not in keys104
    assert "boron" not in keys104
    assert "available_boron" not in keys104
    print("Gat 104 verification passed.")

    # 5. Test Frontend dev server
    r_fe = requests.get("http://localhost:3000/soil-health-card?gat=18")
    assert r_fe.status_code in [200, 307, 308], f"Frontend response: {r_fe.status_code}"
    print(f"Frontend server responding: {r_fe.status_code}")

    print("\nALL VERIFICATIONS PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    test_api()
