# SoilPilot: Comprehensive Crop Suitability Calculation Methodology & Data Inventory Report

**Project:** SoilPilot Multi-Criteria Cadastral Crop Suitability System  
**Location:** Malegaon Khurd, Taluka Baramati, District Pune, Maharashtra  
**Release:** 26 November 2026 Champion SCORPAN + Kriging Integration  
**Methodology:** FAO Framework for Land Evaluation + AHP Multi-Criteria Decision Analysis  

---

## 1. Executive Summary & Purpose

The **SoilPilot Crop Suitability Evaluation Engine** evaluates land and soil compatibility across all 237 cadastral survey parcels (Gats) of Malegaon Khurd. The calculation links high-resolution Digital Soil Mapping (DSM), 30-year climatological baselines, canal irrigation infrastructure, and expert Multi-Criteria Decision Analysis (MCDA).

---

## 2. Complete Inventory of Data Sources Used

| Data Category | Primary Source | Spatial / Temporal Scale | Key Parameters Ingested |
| :--- | :--- | :--- | :--- |
| **Digital Soil Mapping (DSM)** | 26 Nov 2026 SCORPAN + Hybrid Residual Kriging Package | Cadastral Gat Level (237 Gats) | pH, EC, OC %, CaCO3 %, Sand %, Silt %, Clay %, USDA Textural Class, Bulk Density, N, P, K, Zn, Fe, Cu, Mn |
| **Historical Climatology** | Open-Meteo ERA5 / ERA5-Land Reanalysis | 30-Year Baseline (1991–2020 WMO Normal, 10,958 days) | Annual Rainfall (654 mm), Kharif Rainfall (602 mm), Rabi Rainfall (102 mm), Mean Temp (25.9°C), Relative Humidity (57.3%), Reference ET0 (1880 mm) |
| **Terrain & Topography** | SRTM 30m Digital Elevation Model (DEM) & FABDEM | 30-meter raster grid | Elevation (535–558 m AMSL), Slope % (0.5%–3.5%, flat to gently undulating plains) |
| **Hydrology & Irrigation** | Maharashtra WRD Cadastral Canal Maps & Field Surveys | Cadastral Gat scale | Nira Left Bank Canal command, lift irrigation schemes, effective irrigation allocation (1550 mm/yr for perennial cash crops) |
| **Agronomic Tolerance Matrices** | MPKV Rahuri, ICAR-NBSS&LUP, VSI Pune, ICAR-DOGR, ICAR-IIPR | Regional Deccan Plateau Agro-Ecological Zone | S1, S2, S3, N threshold matrices, nutrient sufficiency levels, salinity limits |

---

## 3. Step-by-Step Calculation Methodology

```mermaid
flowchart TD
    Gat[Cadastral Gat Selected] --> DSM[26 Nov DSM Soil Predictor: 15 Properties]
    Gat --> Climate[Open-Meteo 30-Yr Normals & Canal Irrigation]
    DSM --> Engine[Crop Suitability Evaluation Engine]
    Climate --> Engine
    Rules[crop_suitability_rules.json - MPKV/ICAR/VSI Benchmarks] --> Engine
    
    subgraph Step1[Step 1: Individual Criterion Matching]
        Engine --> C1[Textural Class: S1/S2/S3/N]
        Engine --> C2[Soil pH: S1/S2/S3/N]
        Engine --> C3[Organic Carbon: S1/S2/S3/N]
        Engine --> C4[CaCO3 Lime: S1/S2/S3/N]
        Engine --> C5[Salinity EC: S1/S2/S3/N]
        Engine --> C6[Nutrients N, P, K: S1/S2/S3/N]
        Engine --> C7[Climate Temp, Rain, RH: S1/S2/S3/N]
    end
    
    subgraph Step2[Step 2: Scoring Conversion]
        C1 & C2 & C3 & C4 & C5 & C6 & C7 --> Scores["S1 = 100 pts | S2 = 75 pts | S3 = 50 pts | N = 20 pts"]
    end
    
    subgraph Step3[Step 3: AHP Weighted Composite Aggregation]
        Scores --> Sum["Composite Score = Sum(Score_i * Weight_i) / Sum(Weight_i)"]
    end
    
    subgraph Step4[Step 4: Classification & Advisory]
        Sum --> Classify["Score >= 80% : S1 (Highly Suitable)
60-80% : S2 (Moderately Suitable)
40-60% : S3 (Marginally Suitable)
< 40% : N (Not Suitable)"]
        Classify --> Limiting["Flag Limiting Factors (Liebig's Law of Minimum)
Generate Targeted Soil Amendment Advisory"]
    end
```

### Detailed Mathematical Formulation

1. **Criterion Scoring:**
   For every criterion $i \in [1, 11]$:
   $$\text{Score}_i = \begin{cases} 100.0 & \text{if condition meets S1 (Optimal)} \\ 75.0 & \text{if condition meets S2 (Moderate)} \\ 50.0 & \text{if condition meets S3 (Marginal)} \\ 20.0 & \text{if condition meets N (Unsuitable)} \end{cases}$$

2. **Weighted Composite Aggregation (AHP):**
   $$\text{Composite Suitability Score (\%)} = \frac{\sum_{i=1}^{11} (\text{Score}_i \times W_i)}{\sum_{i=1}^{11} W_i}$$
   where $\sum_{i=1}^{11} W_i = 100.0\%$.

3. **FAO Suitability Class Mapping:**
   - **S1 (Highly Suitable):** $\text{Score} \ge 80.0\%$
   - **S2 (Moderately Suitable):** $60.0\% \le \text{Score} < 80.0\%$
   - **S3 (Marginally Suitable):** $40.0\% \le \text{Score} < 60.0\%$
   - **N (Not Suitable):** $\text{Score} < 40.0\%$

---

## 4. AHP Weight Distribution Across All 7 Crops (%)

| Parameter | Sugarcane | Pomegranate | Soybean | Maize | Tomato | Onion | Banana |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Textural Class** | 27.68% | 28.37% | 29.97% | 30.33% | 30.57% | 37.65% | 28.00% |
| **Soil pH** | 18.26% | 17.18% | 16.74% | 15.31% | 15.78% | 14.44% | 16.00% |
| **Organic Carbon (OC)** | 13.78% | 13.10% | 10.98% | 10.21% | 10.44% | 9.24% | 12.00% |
| **CaCO3 (Free Lime)** | 10.68% | 9.58% | 8.24% | 7.17% | 7.54% | 6.72% | 8.00% |
| **Rainfall / Irrig.** | 8.26% | 7.40% | 9.28% | 8.19% | 8.56% | 7.58% | 14.00% |
| **Mean Temperature** | 6.26% | 5.81% | 6.53% | 6.74% | 6.59% | 5.86% | 8.00% |
| **Relative Humidity** | 4.86% | 4.24% | 5.28% | 5.71% | 4.66% | 4.10% | 5.00% |
| **Salinity (EC)** | 3.62% | 4.15% | 4.73% | 4.62% | 4.65% | 4.02% | 3.00% |
| **Available Nitrogen (N)** | 2.77% | 3.53% | 3.04% | 4.23% | 3.93% | 3.65% | 3.00% |
| **Available Phosphorus (P)**| 2.15% | 3.24% | 2.87% | 4.02% | 3.55% | 3.28% | 2.00% |
| **Available Potassium (K)** | 1.68% | 3.40% | 2.34% | 3.47% | 3.73% | 3.46% | 1.00% |
| **Total Weight** | **100.0%** | **100.0%** | **100.0%** | **100.0%** | **100.0%** | **100.0%** | **100.0%** |

---

## 5. Cadastral High-Suitability (S1) Parcels Summary

### Universal High Suitability Gats (108 Gats S1 across ALL 7 crops):
> 2, 8, 9, 20, 21, 22, 23, 24, 25, 26, 28, 29, 33, 34, 35, 37, 38, 39, 43, 44, 45, 46, 47, 48, 49, 56, 57, 59, 61, 62, 63, 64, 66, 67, 68, 73, 74, 75, 76, 77, 78, 80, 81, 82, 83, 84, 85, 86, 87, 96, 97, 98, 99, 100, 108, 109, 110, 112, 113, 119, 123, 124, 125, 126, 127, 128, 130, 131, 132, 133, 149, 150, 154, 155, 156, 157, 159, 160, 161, 162, 163, 164, 165, 166, 172, 173, 174, 175, 176, 177, 179, 180, 182, 183, 184, 188, 190, 191, 192, 195, 197, 200, 201, 203, 206, 219, 220, 221

### Crop-by-Crop High Suitability (S1) Gats:
- **Sugarcane (143 Gats):** 2, 4, 5, 6, 7, 8, 9, 20, 21, 22, 23, 24, 25, 26, 28, 29, 33, 34, 35, 37, 38, 39, 43, 44, 45, 46, 47, 48, 49, 56, 57, 59, 61, 62, 63, 64, 66, 67, 68, 73, 74, 75, 76, 77, 78, 80, 81, 82, 83, 84, 85, 86, 87, 88, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100, 108, 109, 110, 112, 113, 119, 120, 121, 122, 123, 124, 125, 126, 127, 128, 130, 131, 132, 133, 136, 137, 138, 149, 150, 154, 155, 156, 157, 159, 160, 161, 162, 163, 164, 165, 166, 169, 170, 171, 172, 173, 174, 175, 176, 177, 179, 180, 181, 182, 183, 184, 186, 187, 188, 189, 190, 191, 192, 193, 194, 195, 197, 198, 200, 201, 202, 203, 204, 206, 207, 208, 209, 211, 213, 214, 215, 219, 220, 221
- **Pomegranate (141 Gats):** 2, 6, 7, 8, 9, 20, 21, 22, 23, 24, 25, 26, 28, 29, 33, 34, 35, 37, 38, 39, 43, 44, 45, 46, 47, 48, 49, 56, 57, 59, 61, 62, 63, 64, 66, 67, 68, 73, 74, 75, 76, 77, 78, 80, 81, 82, 83, 84, 85, 86, 87, 88, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100, 108, 109, 110, 112, 113, 119, 120, 121, 122, 123, 124, 125, 126, 127, 128, 130, 131, 132, 133, 136, 137, 138, 149, 150, 154, 155, 156, 157, 159, 160, 161, 162, 163, 164, 165, 166, 169, 170, 171, 172, 173, 174, 175, 176, 177, 179, 180, 181, 182, 183, 184, 186, 187, 188, 189, 190, 191, 192, 193, 194, 195, 197, 198, 200, 201, 202, 203, 204, 206, 207, 208, 209, 211, 213, 214, 215, 219, 220, 221
- **Soybean (147 Gats):** 2, 6, 7, 8, 9, 20, 21, 22, 23, 24, 25, 26, 28, 29, 33, 34, 35, 37, 38, 39, 43, 44, 45, 46, 47, 48, 49, 56, 57, 59, 61, 62, 63, 64, 66, 67, 68, 73, 74, 75, 76, 77, 78, 80, 81, 82, 83, 84, 85, 86, 87, 88, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100, 104, 106, 107, 108, 109, 110, 111, 112, 113, 115, 117, 119, 120, 121, 122, 123, 124, 125, 126, 127, 128, 130, 131, 132, 133, 136, 137, 138, 149, 150, 154, 155, 156, 157, 159, 160, 161, 162, 163, 164, 165, 166, 169, 170, 171, 172, 173, 174, 175, 176, 177, 179, 180, 181, 182, 183, 184, 186, 187, 188, 189, 190, 191, 192, 193, 194, 195, 197, 198, 200, 201, 202, 203, 204, 206, 207, 208, 209, 211, 213, 214, 215, 219, 220, 221
- **Maize (172 Gats):** 2, 4, 5, 6, 7, 8, 9, 19, 20, 21, 22, 23, 24, 25, 26, 28, 29, 33, 34, 35, 37, 38, 39, 43, 44, 45, 46, 47, 48, 49, 56, 57, 59, 61, 62, 63, 64, 66, 67, 68, 69, 70, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100, 102, 104, 106, 107, 108, 109, 110, 111, 112, 113, 115, 117, 119, 120, 121, 122, 123, 124, 125, 126, 127, 128, 129, 130, 131, 132, 133, 134, 135, 136, 137, 138, 139, 140, 141, 142, 143, 149, 150, 151, 154, 155, 156, 157, 159, 160, 161, 162, 163, 164, 165, 166, 167, 168, 169, 170, 171, 172, 173, 174, 175, 176, 177, 179, 180, 181, 182, 183, 184, 185, 186, 187, 188, 189, 190, 191, 192, 193, 194, 195, 196, 197, 198, 200, 201, 202, 203, 204, 205, 206, 207, 208, 209, 210, 211, 212, 213, 214, 215, 217, 218, 219, 220, 221
- **Tomato (115 Gats):** 2, 8, 9, 20, 21, 22, 23, 24, 25, 26, 28, 29, 33, 34, 35, 37, 38, 39, 41, 43, 44, 45, 46, 47, 48, 49, 56, 57, 59, 61, 62, 63, 64, 66, 67, 68, 72, 73, 74, 75, 76, 77, 78, 80, 81, 82, 83, 84, 85, 86, 87, 96, 97, 98, 99, 100, 108, 109, 110, 112, 113, 119, 123, 124, 125, 126, 127, 128, 130, 131, 132, 133, 149, 150, 154, 155, 156, 157, 159, 160, 161, 162, 163, 164, 165, 166, 172, 173, 174, 175, 176, 177, 179, 180, 181, 182, 183, 184, 186, 187, 188, 189, 190, 191, 192, 193, 195, 197, 200, 201, 203, 206, 219, 220, 221
- **Onion (178 Gats):** 2, 4, 5, 6, 7, 8, 9, 20, 21, 22, 23, 24, 25, 26, 28, 29, 33, 34, 35, 37, 38, 39, 41, 43, 44, 45, 46, 47, 48, 49, 56, 57, 59, 61, 62, 63, 64, 66, 67, 68, 69, 70, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100, 102, 104, 106, 107, 108, 109, 110, 111, 112, 113, 114, 115, 117, 119, 120, 121, 122, 123, 124, 125, 126, 127, 128, 129, 130, 131, 132, 133, 134, 135, 136, 137, 138, 139, 140, 141, 142, 143, 149, 150, 151, 152, 153, 154, 155, 156, 157, 159, 160, 161, 162, 163, 164, 165, 166, 167, 168, 169, 170, 171, 172, 173, 174, 175, 176, 177, 179, 180, 181, 182, 183, 184, 185, 186, 187, 188, 189, 190, 191, 192, 193, 194, 195, 196, 197, 198, 200, 201, 202, 203, 204, 205, 206, 207, 208, 209, 210, 211, 212, 213, 214, 215, 217, 218, 219, 220, 221
- **Banana (113 Gats):** 2, 8, 9, 20, 21, 22, 23, 24, 25, 26, 28, 29, 33, 34, 35, 37, 38, 39, 43, 44, 45, 46, 47, 48, 49, 56, 57, 59, 61, 62, 63, 64, 66, 67, 68, 73, 74, 75, 76, 77, 78, 80, 81, 82, 83, 84, 85, 86, 87, 91, 95, 96, 97, 98, 99, 100, 108, 109, 110, 112, 113, 119, 120, 121, 122, 123, 124, 125, 126, 127, 128, 130, 131, 132, 133, 149, 150, 154, 155, 156, 157, 159, 160, 161, 162, 163, 164, 165, 166, 172, 173, 174, 175, 176, 177, 179, 180, 182, 183, 184, 188, 190, 191, 192, 195, 197, 200, 201, 203, 206, 219, 220, 221
