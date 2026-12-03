import csv
import io
import json
import urllib.request
from pathlib import Path
import pandas as pd

OUT_DIR = Path(r"D:\groundwater\Groundwater_Depth_Complete_Package\01_Input_Datasets\real_2025_2026")
OUT_DIR.mkdir(parents=True, exist_ok=True)

def stream_filter_csv(url, out_path, district_col_idx=None, year_filter=("2025", "2026"), match_text=("pune", "baramati")):
    print(f"Streaming: {url.split('/')[-1]} ...")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    kept = 0
    total = 0
    with urllib.request.urlopen(req, timeout=180) as resp, open(out_path, "w", encoding="utf-8", newline="") as fout:
        header = resp.readline().decode("utf-8", errors="replace")
        fout.write(header)
        for raw_line in resp:
            total += 1
            line = raw_line.decode("utf-8", errors="replace")
            low = line.lower()
            if ("pune" in low or "baramati" in low) and any(y in line for y in year_filter):
                fout.write(line)
                kept += 1
    print(f"  Done: scanned {total:,} lines -> kept {kept:,} Pune/Baramati 2025-2026 rows -> {out_path.name}")
    return kept

# 1. CGWB Maharashtra Manual Quarterly (2021-2025) - 1.75 MB (also keep full Pune/Baramati 2021-2025 & 2025 subset)
cgwb_2025_url = "https://nwdp.nwic.gov.in/dataset/956add67-cba9-41a5-9d5c-96d73db44aef/resource/073029e8-492d-416c-9857-3ad3e27c69a6/download/gwl_manual_quarterly_cgwb_mh_2021_2025.csv"
stream_filter_csv(cgwb_2025_url, OUT_DIR / "cgwb_pune_baramati_2025.csv", year_filter=("2025", "2026"))

# 2. GSDA Maharashtra Manual Quarterly (1970-2025) - 91 MB -> filter Pune/Baramati 2025
gsda_2025_url = "https://nwdp.nwic.gov.in/dataset/aab57261-b0d1-487b-8f9f-7ae2fb16637a/resource/bb185a88-c7c3-483f-b06e-784ce5322ff8/download/ground_water_level_manual_quarterly_maharashtra_1970_2025.csv"
stream_filter_csv(gsda_2025_url, OUT_DIR / "gsda_pune_baramati_2025.csv", year_filter=("2025", "2026"))

# 3. Maharashtra GW Telemetry 6-Hourly (2026-2030) - 151 MB -> filter Pune/Baramati 2026
tel_2026_url = "https://nwdp.nwic.gov.in/dataset/3e0f97ab-5bf6-498f-96c5-7b23dfdb9a70/resource/7a821ef4-b73b-4243-9a42-4f1a6f300230/download/gwl_tel_6_hourly_maharashtra_gw_mh_2026_2030.csv"
stream_filter_csv(tel_2026_url, OUT_DIR / "maharashtra_gw_telemetry_pune_2026.csv", year_filter=("2026",))

# 4. Open-Meteo Real 2025-2026 Rainfall for Malegaon Khurd / Baramati (18.1558N, 74.5028E)
rain_url = "https://archive-api.open-meteo.com/v1/archive?latitude=18.1558&longitude=74.5028&start_date=2025-01-01&end_date=2026-11-30&daily=precipitation_sum&timezone=Asia/Kolkata"
req = urllib.request.Request(rain_url, headers={"User-Agent": "Mozilla/5.0"})
with urllib.request.urlopen(req, timeout=30) as r:
    rj = json.loads(r.read().decode("utf-8"))
df_daily = pd.DataFrame({"date": rj["daily"]["time"], "rain_mm": rj["daily"]["precipitation_sum"]})
df_daily["date"] = pd.to_datetime(df_daily["date"])
df_daily["Year"] = df_daily["date"].dt.year
df_daily["Month"] = df_daily["date"].dt.month
df_daily["Year_Month"] = df_daily["date"].dt.strftime("%Y-%m")
df_daily["is_rainy"] = (df_daily["rain_mm"] >= 2.5).astype(int)
df_monthly = df_daily.groupby(["Year", "Month", "Year_Month"], as_index=False).agg(
    Rainfall_mm=("rain_mm", "sum"),
    Rainy_Days_count=("is_rainy", "sum")
)
df_monthly["Rainfall_mm"] = df_monthly["Rainfall_mm"].round(1)
df_monthly.to_csv(OUT_DIR / "baramati_rainfall_2025_2026_monthly.csv", index=False)
print(f"Saved 2025-2026 monthly rainfall ({len(df_monthly)} months) -> baramati_rainfall_2025_2026_monthly.csv")
