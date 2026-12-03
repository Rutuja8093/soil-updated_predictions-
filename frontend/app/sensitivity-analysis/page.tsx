"use client";

import React, { useState, useEffect, useMemo } from "react";
import { useI18n } from "@/i18n/useI18n";
import {
  SlidersHorizontal,
  Layers,
  BarChart3,
  RefreshCw,
  Download,
  FileText,
  AlertTriangle,
  CheckCircle2,
  TrendingDown,
  TrendingUp,
  Search,
  MapPin,
  Info,
  Compass,
  ArrowRight,
  ShieldCheck,
  ShieldAlert,
  Play
} from "lucide-react";
import {
  cropSensitivityService,
  SensitivityOverviewResponse,
  OATRecord,
  CriterionRankingRecord,
  ScenarioResult,
  MonteCarloRunResponse
} from "@/services/cropSensitivityService";

export default function SensitivityAnalysisPage() {
  const { language } = useI18n();
  const isMr = language === "mr";

  // State
  const [selectedCrop, setSelectedCrop] = useState<string>("sugarcane");
  const [activeTab, setActiveTab] = useState<"oat" | "scenarios" | "monte_carlo" | "spatial_gat" | "charts" | "exports">("oat");
  const [isLoading, setIsLoading] = useState<boolean>(true);

  // Data states
  const [overview, setOverview] = useState<SensitivityOverviewResponse | null>(null);
  const [oatRecords, setOatRecords] = useState<OATRecord[]>([]);
  const [rankingRecords, setRankingRecords] = useState<CriterionRankingRecord[]>([]);
  const [scenariosData, setScenariosData] = useState<ScenarioResult[]>([]);
  const [selectedScenarioId, setSelectedScenarioId] = useState<string>("soil_dominant");
  const [selectedCriterion, setSelectedCriterion] = useState<string>("texture");
  const [selectedDelta, setSelectedDelta] = useState<number>(0);
  const [selectedGat, setSelectedGat] = useState<string>("104");
  const [gatData, setGatData] = useState<any>(null);

  // Monte Carlo controls
  const [mcCount, setMcCount] = useState<number>(1000);
  const [mcCv, setMcCv] = useState<number>(0.20);
  const [isSimulatingMc, setIsSimulatingMc] = useState<boolean>(false);
  const [mcResult, setMcResult] = useState<MonteCarloRunResponse | null>(null);

  // Custom simulation slider states
  const [customWeights, setCustomWeights] = useState<Record<string, number>>({});
  const [customSimResult, setCustomSimResult] = useState<any>(null);

  // Load Overview on mount
  useEffect(() => {
    async function loadInitial() {
      try {
        setIsLoading(true);
        const ov = await cropSensitivityService.getOverview();
        setOverview(ov);
      } catch (err) {
        console.error("Failed to load overview:", err);
      } finally {
        setIsLoading(false);
      }
    }
    loadInitial();
  }, []);

  // Load crop-specific data when selectedCrop changes
  useEffect(() => {
    async function loadCropData() {
      try {
        setIsLoading(true);
        const [oatRes, rankRes, scRes, mcRes] = await Promise.all([
          cropSensitivityService.getOAT(selectedCrop),
          cropSensitivityService.getRanking(selectedCrop),
          cropSensitivityService.getMultiScenarios(selectedCrop),
          cropSensitivityService.runMonteCarlo({ cropCode: selectedCrop, numSimulations: 1000, uncertaintyCv: 0.20 }),
        ]);

        setOatRecords(oatRes.variations || []);
        setRankingRecords(rankRes.criteria_rankings || []);
        setScenariosData(scRes.data.scenarios || []);
        setMcResult(mcRes);

        // Prepopulate baseline weights for sliders
        if (rankRes.criteria_rankings && rankRes.criteria_rankings.length > 0) {
          const wMap: Record<string, number> = {};
          rankRes.criteria_rankings.forEach((r) => {
            wMap[r.criterion] = r.baseline_weight;
          });
          setCustomWeights(wMap);
        }
      } catch (err) {
        console.error("Failed to load crop sensitivity data:", err);
      } finally {
        setIsLoading(false);
      }
    }
    loadCropData();
  }, [selectedCrop]);

  // Load Gat details when selectedGat changes
  useEffect(() => {
    async function loadGat() {
      if (!selectedGat) return;
      try {
        const res = await cropSensitivityService.getGatSensitivity(selectedGat);
        setGatData(res);
      } catch (err) {
        console.error("Failed to load Gat sensitivity:", err);
        setGatData(null);
      }
    }
    loadGat();
  }, [selectedGat]);

  // Trigger on-demand Monte Carlo
  const handleRunMonteCarlo = async () => {
    try {
      setIsSimulatingMc(true);
      const res = await cropSensitivityService.runMonteCarlo({
        cropCode: selectedCrop,
        numSimulations: mcCount,
        uncertaintyCv: mcCv,
      });
      setMcResult(res);
    } catch (err) {
      console.error("Monte Carlo run failed:", err);
    } finally {
      setIsSimulatingMc(false);
    }
  };

  // Filter current OAT record
  const currentOat = useMemo(() => {
    return oatRecords.find(
      (r) => r.criterion === selectedCriterion && (r.delta_pp === selectedDelta || r.delta_pct === selectedDelta)
    ) || oatRecords[0];
  }, [oatRecords, selectedCriterion, selectedDelta]);

  // Selected multi-scenario
  const currentScenario = useMemo(() => {
    return scenariosData.find((s) => s.scenario_id === selectedScenarioId) || scenariosData[0];
  }, [scenariosData, selectedScenarioId]);

  const cropsList = [
    { code: "sugarcane", name: "Sugarcane (ऊस)" },
    { code: "pomegranate", name: "Pomegranate (डाळिंब)" },
    { code: "soybean", name: "Soybean (सोयाबीन)" },
    { code: "maize", name: "Maize (मका)" },
    { code: "tomato", name: "Tomato (टोमॅटो)" },
    { code: "onion", name: "Rabi Onion (कांदा)" },
    { code: "banana", name: "Banana (केळी)" },
  ];

  const criteriaList = [
    { key: "texture", name: "Soil Texture (Clay %)" },
    { key: "ph", name: "Soil pH (Alkalinity)" },
    { key: "oc", name: "Organic Carbon (OC %)" },
    { key: "caco3", name: "Calcium Carbonate (CaCO3)" },
    { key: "rainfall", name: "Rainfall & Irrigation" },
    { key: "temperature", name: "Mean Temperature" },
    { key: "ec", name: "Electrical Conductivity (EC)" },
    { key: "nitrogen", name: "Available Nitrogen (N)" },
    { key: "phosphorus", name: "Available Phosphorus (P)" },
    { key: "potassium", name: "Available Potassium (K)" },
    { key: "humidity", name: "Relative Humidity" },
  ];

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800 pb-16">
      {/* Top Banner */}
      <div className="bg-[#0B4D2B] text-white pt-8 pb-10 px-6 shadow-md border-b border-[#176B38]">
        <div className="max-w-7xl mx-auto">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div>
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/10 text-emerald-300 text-xs font-semibold uppercase tracking-wider mb-2">
                <SlidersHorizontal className="w-3.5 h-3.5" />
                {isMr ? "संवेदनशीलता व अनिश्चितता विश्लेषण प्रणाली" : "Sensitivity & Uncertainty Analysis Engine"}
              </div>
              <h1 className="text-2xl md:text-3xl font-extrabold tracking-tight">
                {isMr ? "मृदा व पीक उपयुक्तता संवेदनशीलता विश्लेषण" : "Crop Suitability Weight Sensitivity & Robustness"}
              </h1>
              <p className="text-emerald-100 text-sm mt-1 max-w-3xl">
                Malegaon Khurd, Baramati, Pune (1,135.40 ha across 217 validated cadastral Gats) •
                ICAR-NBSS&LUP & MPKV Rahuri Agro-Pedological Benchmarks
              </p>
            </div>

            {/* Quick Export Actions */}
            <div className="flex items-center gap-2.5">
              <a
                href={cropSensitivityService.getPdfUrl()}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-2 px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white rounded-xl text-xs font-semibold transition-all shadow-sm"
              >
                <FileText className="w-4 h-4" />
                {isMr ? "पीडीएफ अहवाल" : "Download PDF Report"}
              </a>
              <a
                href={cropSensitivityService.getSummaryCsvUrl()}
                className="inline-flex items-center gap-2 px-3.5 py-2 bg-white/10 hover:bg-white/20 text-white rounded-xl text-xs font-semibold transition-all border border-white/20"
              >
                <Download className="w-3.5 h-3.5" />
                CSV
              </a>
              <a
                href={cropSensitivityService.getGeoJsonUrl()}
                className="inline-flex items-center gap-2 px-3.5 py-2 bg-white/10 hover:bg-white/20 text-white rounded-xl text-xs font-semibold transition-all border border-white/20"
              >
                <Download className="w-3.5 h-3.5" />
                GeoJSON
              </a>
            </div>
          </div>

          {/* KPI Cards Row */}
          <div className="grid grid-cols-2 md:grid-cols-6 gap-3 mt-6 pt-6 border-t border-white/15">
            <div className="bg-white/10 rounded-xl p-3 border border-white/10">
              <span className="text-[11px] text-emerald-200 uppercase font-medium">Parameters Analysed</span>
              <p className="text-xl font-bold mt-0.5">11 Criteria</p>
            </div>
            <div className="bg-white/10 rounded-xl p-3 border border-white/10">
              <span className="text-[11px] text-emerald-200 uppercase font-medium">Cadastral Parcels</span>
              <p className="text-xl font-bold mt-0.5">217 Gats</p>
            </div>
            <div className="bg-white/10 rounded-xl p-3 border border-white/10">
              <span className="text-[11px] text-emerald-200 uppercase font-medium">Evaluated Area</span>
              <p className="text-xl font-bold mt-0.5">1,135.40 ha</p>
            </div>
            <div className="bg-white/10 rounded-xl p-3 border border-white/10">
              <span className="text-[11px] text-emerald-200 uppercase font-medium">Monte Carlo Runs</span>
              <p className="text-xl font-bold mt-0.5">{mcCount.toLocaleString()} Runs</p>
            </div>
            <div className="bg-white/10 rounded-xl p-3 border border-white/10">
              <span className="text-[11px] text-emerald-200 uppercase font-medium">Mean Stability (SSI)</span>
              <p className="text-xl font-bold mt-0.5 text-emerald-300">
                {mcResult?.stability_summary?.mean_stability_index_ssi ?? 74.2}%
              </p>
            </div>
            <div className="bg-white/10 rounded-xl p-3 border border-white/10">
              <span className="text-[11px] text-emerald-200 uppercase font-medium">Robust Gats (&ge;90%)</span>
              <p className="text-xl font-bold mt-0.5 text-amber-300">
                {mcResult?.stability_summary?.robust_gats_count ?? 118} Gats
              </p>
            </div>
          </div>
        </div>
      </div>

      {/* Main Content Area */}
      <div className="max-w-7xl mx-auto px-6 mt-6">
        {/* Crop Selector Toolbar */}
        <div className="bg-white p-3.5 rounded-2xl shadow-xs border border-slate-200 flex flex-wrap items-center justify-between gap-3 mb-6">
          <div className="flex items-center gap-2">
            <span className="text-xs font-bold text-slate-500 uppercase tracking-wider">Select Crop:</span>
            <div className="flex flex-wrap gap-1.5">
              {cropsList.map((c) => (
                <button
                  key={c.code}
                  onClick={() => setSelectedCrop(c.code)}
                  className={`px-3 py-1.5 rounded-xl text-xs font-semibold transition-all ${
                    selectedCrop === c.code
                      ? "bg-[#0B4D2B] text-white shadow-xs"
                      : "bg-slate-100 hover:bg-slate-200 text-slate-700"
                  }`}
                >
                  {c.name}
                </button>
              ))}
            </div>
          </div>

          <div className="text-xs text-slate-500">
            Selected: <span className="font-bold text-emerald-700 uppercase">{selectedCrop}</span>
          </div>
        </div>

        {/* Navigation Tabs */}
        <div className="flex border-b border-slate-200 mb-6 space-x-1 overflow-x-auto">
          {[
            { id: "oat", label: "1. Parameter Weight (OAT)", icon: SlidersHorizontal },
            { id: "scenarios", label: "2. Multi-Scenario Comparison", icon: Layers },
            { id: "monte_carlo", label: "3. Monte Carlo Stability", icon: RefreshCw },
            { id: "spatial_gat", label: "4. Spatial Gat Inspection", icon: MapPin },
            { id: "charts", label: "5. Tornado & Rankings", icon: BarChart3 },
            { id: "exports", label: "6. Reports & Downloads", icon: FileText },
          ].map((tab) => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id as any)}
                className={`flex items-center gap-2 py-3 px-4 font-semibold text-xs transition-all border-b-2 whitespace-nowrap ${
                  isActive
                    ? "border-emerald-700 text-emerald-800 bg-white rounded-t-xl shadow-2xs"
                    : "border-transparent text-slate-500 hover:text-slate-800 hover:bg-slate-100/50"
                }`}
              >
                <Icon className={`w-4 h-4 ${isActive ? "text-emerald-700" : "text-slate-400"}`} />
                {tab.label}
              </button>
            );
          })}
        </div>

        {/* TAB 1: ONE-AT-A-TIME (OAT) WEIGHT SENSITIVITY */}
        {activeTab === "oat" && (
          <div className="space-y-6">
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              {/* Controls Column */}
              <div className="bg-white p-5 rounded-2xl shadow-xs border border-slate-200 space-y-5">
                <div>
                  <h3 className="text-sm font-bold text-slate-800 uppercase tracking-wider mb-2">
                    Target Parameter Perturbation
                  </h3>
                  <p className="text-xs text-slate-500 mb-3">
                    Select a parameter to perturb. Remaining weights are redistributed proportionally via:
                    <br />
                    <code className="text-emerald-700 bg-emerald-50 px-1 py-0.5 rounded font-mono text-[11px]">
                      W'_i = W_i * (1 - W'_j) / (1 - W_j)
                    </code>
                  </p>
                </div>

                {/* Criterion selector */}
                <div>
                  <label className="text-xs font-semibold text-slate-600 block mb-1.5">Parameter to Perturb:</label>
                  <select
                    value={selectedCriterion}
                    onChange={(e) => setSelectedCriterion(e.target.value)}
                    className="w-full text-xs font-semibold bg-slate-50 border border-slate-300 rounded-xl p-2.5 focus:ring-2 focus:ring-emerald-500 outline-hidden"
                  >
                    {criteriaList.map((crit) => (
                      <option key={crit.key} value={crit.key}>
                        {crit.name}
                      </option>
                    ))}
                  </select>
                </div>

                {/* Perturbation Level (Percentage Points) */}
                <div>
                  <label className="text-xs font-semibold text-slate-600 block mb-2">
                    Perturbation Level (Percentage Points):
                  </label>
                  <div className="grid grid-cols-3 gap-1.5">
                    {[-20, -15, -10, -5, 0, 5, 10, 15, 20].map((delta) => (
                      <button
                        key={delta}
                        onClick={() => setSelectedDelta(delta)}
                        className={`py-2 px-2 text-xs font-bold rounded-xl transition-all ${
                          selectedDelta === delta
                            ? "bg-emerald-700 text-white shadow-xs"
                            : "bg-slate-100 hover:bg-slate-200 text-slate-700"
                        }`}
                      >
                        {delta > 0 ? `+${delta} pp` : delta === 0 ? "Baseline" : `${delta} pp`}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Summary Card for Perturbation */}
                {currentOat && (
                  <div className="bg-slate-50 p-4 rounded-xl border border-slate-200 space-y-2 text-xs">
                    <div className="flex justify-between">
                      <span className="text-slate-500">Original Weight:</span>
                      <span className="font-bold">{currentOat.original_weight}%</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-500">Modified Weight:</span>
                      <span className="font-bold text-emerald-700">{currentOat.modified_weight}%</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-500">Absolute Change:</span>
                      <span className="font-bold">
                        {currentOat.weight_change_abs > 0 ? `+${currentOat.weight_change_abs}%` : `${currentOat.weight_change_abs}%`}
                      </span>
                    </div>
                    <div className="flex justify-between border-t border-slate-200 pt-2">
                      <span className="text-slate-500">Gats Changing Class:</span>
                      <span className="font-bold text-amber-700">
                        {currentOat.changed_gats_count} Gats ({currentOat.pct_gats_changed}%)
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-500">Affected Village Area:</span>
                      <span className="font-bold">{currentOat.changed_area_ha} ha</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-500">Mean Score Delta:</span>
                      <span className={`font-bold ${currentOat.mean_score_delta >= 0 ? "text-emerald-700" : "text-rose-600"}`}>
                        {currentOat.mean_score_delta >= 0 ? `+${currentOat.mean_score_delta}%` : `${currentOat.mean_score_delta}%`}
                      </span>
                    </div>
                  </div>
                )}
              </div>

              {/* Suitability Area & Class Distribution Column */}
              <div className="lg:col-span-2 bg-white p-5 rounded-2xl shadow-xs border border-slate-200 space-y-6">
                <div>
                  <h3 className="text-sm font-bold text-slate-800 uppercase tracking-wider">
                    Suitability Class Area Impact (OAT: {selectedCriterion.toUpperCase()} {selectedDelta > 0 ? `+${selectedDelta}pp` : `${selectedDelta}pp`})
                  </h3>
                  <p className="text-xs text-slate-500 mt-1">
                    Visual comparison of hectares and percentage coverage under the perturbed weighting regime.
                  </p>
                </div>

                {currentOat && (
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    <div className="p-3.5 bg-emerald-50 border border-emerald-200 rounded-xl">
                      <span className="text-[11px] font-bold text-emerald-800 uppercase">S1 (Highly Suitable)</span>
                      <p className="text-lg font-extrabold text-emerald-900 mt-1">{currentOat.s1_area_ha} ha</p>
                      <span className="text-xs text-emerald-700 font-semibold">{currentOat.s1_pct_area}% Area</span>
                    </div>
                    <div className="p-3.5 bg-amber-50 border border-amber-200 rounded-xl">
                      <span className="text-[11px] font-bold text-amber-800 uppercase">S2 (Moderately)</span>
                      <p className="text-lg font-extrabold text-amber-900 mt-1">{currentOat.s2_area_ha} ha</p>
                      <span className="text-xs text-amber-700 font-semibold">{currentOat.s2_pct_area}% Area</span>
                    </div>
                    <div className="p-3.5 bg-orange-50 border border-orange-200 rounded-xl">
                      <span className="text-[11px] font-bold text-orange-800 uppercase">S3 (Marginally)</span>
                      <p className="text-lg font-extrabold text-orange-900 mt-1">{currentOat.s3_area_ha} ha</p>
                      <span className="text-xs text-orange-700 font-semibold">{currentOat.s3_pct_area}% Area</span>
                    </div>
                    <div className="p-3.5 bg-rose-50 border border-rose-200 rounded-xl">
                      <span className="text-[11px] font-bold text-rose-800 uppercase">N (Unsuitable)</span>
                      <p className="text-lg font-extrabold text-rose-900 mt-1">{currentOat.n_area_ha} ha</p>
                      <span className="text-xs text-rose-700 font-semibold">{currentOat.n_pct_area}% Area</span>
                    </div>
                  </div>
                )}

                {/* Progress bar visualizer */}
                {currentOat && (
                  <div>
                    <span className="text-xs font-semibold text-slate-600 block mb-2">Class Distribution Bar:</span>
                    <div className="h-6 w-full rounded-xl overflow-hidden flex shadow-inner">
                      <div style={{ width: `${currentOat.s1_pct_area}%` }} className="bg-emerald-600" title={`S1: ${currentOat.s1_pct_area}%`} />
                      <div style={{ width: `${currentOat.s2_pct_area}%` }} className="bg-amber-500" title={`S2: ${currentOat.s2_pct_area}%`} />
                      <div style={{ width: `${currentOat.s3_pct_area}%` }} className="bg-orange-500" title={`S3: ${currentOat.s3_pct_area}%`} />
                      <div style={{ width: `${currentOat.n_pct_area}%` }} className="bg-rose-600" title={`N: ${currentOat.n_pct_area}%`} />
                    </div>
                    <div className="flex justify-between text-[11px] text-slate-500 mt-1">
                      <span>S1 (Green): {currentOat.s1_pct_area}%</span>
                      <span>S2 (Amber): {currentOat.s2_pct_area}%</span>
                      <span>S3 (Orange): {currentOat.s3_pct_area}%</span>
                      <span>N (Red): {currentOat.n_pct_area}%</span>
                    </div>
                  </div>
                )}

                {/* Table of all OAT runs for selected criterion */}
                <div>
                  <h4 className="text-xs font-bold text-slate-700 uppercase mb-2">
                    All Perturbation Levels for {selectedCriterion.toUpperCase()}
                  </h4>
                  <div className="overflow-x-auto border border-slate-200 rounded-xl">
                    <table className="w-full text-xs text-left">
                      <thead className="bg-slate-100 text-slate-700 font-bold">
                        <tr>
                          <th className="p-2.5">Level</th>
                          <th className="p-2.5">Target Wt</th>
                          <th className="p-2.5">S2 Area (ha)</th>
                          <th className="p-2.5">S2 (%)</th>
                          <th className="p-2.5">S3 Area (ha)</th>
                          <th className="p-2.5">S3 (%)</th>
                          <th className="p-2.5">Gats Flipped</th>
                          <th className="p-2.5">Mean Delta</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-200">
                        {oatRecords
                          .filter((r) => r.criterion === selectedCriterion)
                          .map((row) => (
                            <tr
                              key={row.delta_pp ?? row.delta_pct}
                              className={
                                (row.delta_pp === selectedDelta || row.delta_pct === selectedDelta)
                                  ? "bg-emerald-50 font-semibold"
                                  : "hover:bg-slate-50"
                              }
                            >
                              <td className="p-2.5">
                                {row.delta_pp != null
                                  ? row.delta_pp > 0 ? `+${row.delta_pp} pp` : row.delta_pp === 0 ? "Baseline" : `${row.delta_pp} pp`
                                  : `${row.delta_pct}%`}
                              </td>
                              <td className="p-2.5 font-bold text-emerald-800">{row.modified_weight}%</td>
                              <td className="p-2.5">{row.s2_area_ha} ha</td>
                              <td className="p-2.5">{row.s2_pct_area}%</td>
                              <td className="p-2.5">{row.s3_area_ha} ha</td>
                              <td className="p-2.5">{row.s3_pct_area}%</td>
                              <td className="p-2.5 font-bold text-amber-700">{row.changed_gats_count}</td>
                              <td className="p-2.5">
                                {row.mean_score_delta >= 0 ? `+${row.mean_score_delta}%` : `${row.mean_score_delta}%`}
                              </td>
                            </tr>
                          ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* TAB 2: MULTI-SCENARIO WEIGHT ANALYSIS & TRANSITIONS */}
        {activeTab === "scenarios" && (
          <div className="space-y-6">
            <div className="bg-white p-5 rounded-2xl shadow-xs border border-slate-200">
              <h3 className="text-sm font-bold text-slate-800 uppercase tracking-wider mb-2">
                Multi-Scenario Comparison & Class Transition Matrix
              </h3>
              <p className="text-xs text-slate-500 mb-4">
                Compares the 7 formal multi-criteria weighting regimes: Baseline AHP, Equal Weights, Soil-Dominant,
                Terrain-Dominant, Water-Dominant, Climate-Dominant, and Environmental-Dominant.
              </p>

              {/* Scenario selector tabs */}
              <div className="flex flex-wrap gap-2 mb-6">
                {scenariosData.map((sc) => (
                  <button
                    key={sc.scenario_id}
                    onClick={() => setSelectedScenarioId(sc.scenario_id)}
                    className={`px-3.5 py-2 rounded-xl text-xs font-bold transition-all ${
                      selectedScenarioId === sc.scenario_id
                        ? "bg-[#0B4D2B] text-white shadow-xs"
                        : "bg-slate-100 hover:bg-slate-200 text-slate-700"
                    }`}
                  >
                    {sc.name}
                  </button>
                ))}
              </div>

              {currentScenario && (
                <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                  {/* Scenario Metrics Card */}
                  <div className="bg-slate-50 p-4 rounded-xl border border-slate-200 space-y-3 text-xs">
                    <span className="font-bold text-slate-700 block text-sm">{currentScenario.name}</span>
                    <p className="text-slate-500">{currentScenario.description}</p>
                    <div className="border-t border-slate-200 pt-2 space-y-1.5">
                      <div className="flex justify-between">
                        <span className="text-slate-500">Mean Village Score:</span>
                        <span className="font-bold">{currentScenario.mean_score}%</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Mean Delta vs Baseline:</span>
                        <span className={`font-bold ${currentScenario.mean_delta_score >= 0 ? "text-emerald-700" : "text-rose-600"}`}>
                          {currentScenario.mean_delta_score >= 0 ? `+${currentScenario.mean_delta_score}%` : `${currentScenario.mean_delta_score}%`}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Spearman Rank &rho;:</span>
                        <span className="font-bold text-emerald-800">{currentScenario.spearman_rho}</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Parcels Changing Class:</span>
                        <span className="font-bold text-amber-700">
                          {currentScenario.transition.changed_gats} Gats ({currentScenario.transition.changed_pct_gats}%)
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-500">Area Affected:</span>
                        <span className="font-bold">{currentScenario.transition.changed_area_ha} ha</span>
                      </div>
                    </div>
                  </div>

                  {/* 4x4 Class Transition Matrix */}
                  <div className="lg:col-span-2 space-y-3">
                    <h4 className="text-xs font-bold text-slate-700 uppercase">
                      4x4 Class Transition Matrix (Baseline &rarr; {currentScenario.name})
                    </h4>
                    <div className="overflow-x-auto border border-slate-200 rounded-xl">
                      <table className="w-full text-xs text-center">
                        <thead className="bg-slate-100 text-slate-700 font-bold">
                          <tr>
                            <th className="p-2 text-left">Baseline Class \ Scenario</th>
                            <th className="p-2 text-emerald-700">To S1</th>
                            <th className="p-2 text-amber-700">To S2</th>
                            <th className="p-2 text-orange-700">To S3</th>
                            <th className="p-2 text-rose-700">To N</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-200">
                          {["S1", "S2", "S3", "N"].map((cBase) => (
                            <tr key={cBase} className="hover:bg-slate-50">
                              <td className="p-2 text-left font-bold text-slate-700">From {cBase}</td>
                              {["S1", "S2", "S3", "N"].map((cNew) => {
                                const count = currentScenario.transition.counts[cBase]?.[cNew] ?? 0;
                                const isDiagonal = cBase === cNew;
                                return (
                                  <td
                                    key={cNew}
                                    className={`p-2 font-bold ${
                                      isDiagonal
                                        ? "bg-slate-50 text-slate-800"
                                        : count > 0
                                        ? "bg-amber-100/50 text-amber-900"
                                        : "text-slate-400"
                                    }`}
                                  >
                                    {count} {count > 0 ? "Gats" : "-"}
                                  </td>
                                );
                              })}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}

        {/* TAB 3: MONTE CARLO SIMULATION ANALYSIS */}
        {activeTab === "monte_carlo" && (
          <div className="space-y-6">
            <div className="bg-white p-5 rounded-2xl shadow-xs border border-slate-200">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-6">
                <div>
                  <h3 className="text-sm font-bold text-slate-800 uppercase tracking-wider">
                    Dirichlet Monte Carlo Weight Sensitivity Simulation
                  </h3>
                  <p className="text-xs text-slate-500 mt-1">
                    Simulates simultaneous stochastic variations across all criteria weights using a Dirichlet distribution.
                  </p>
                </div>

                {/* Configuration Controls */}
                <div className="flex items-center gap-3">
                  <div className="flex items-center gap-1.5 text-xs">
                    <span className="text-slate-500">Runs:</span>
                    <select
                      value={mcCount}
                      onChange={(e) => setMcCount(Number(e.target.value))}
                      className="border border-slate-300 rounded-lg p-1.5 font-bold"
                    >
                      <option value={1000}>1,000</option>
                      <option value={2000}>2,000</option>
                      <option value={5000}>5,000</option>
                    </select>
                  </div>
                  <div className="flex items-center gap-1.5 text-xs">
                    <span className="text-slate-500">CV:</span>
                    <select
                      value={mcCv}
                      onChange={(e) => setMcCv(Number(e.target.value))}
                      className="border border-slate-300 rounded-lg p-1.5 font-bold"
                    >
                      <option value={0.10}>10% (Mild)</option>
                      <option value={0.20}>20% (Standard)</option>
                      <option value={0.30}>30% (Severe)</option>
                    </select>
                  </div>
                  <button
                    onClick={handleRunMonteCarlo}
                    disabled={isSimulatingMc}
                    className="inline-flex items-center gap-1.5 px-4 py-2 bg-emerald-700 hover:bg-emerald-600 text-white rounded-xl text-xs font-semibold shadow-xs disabled:opacity-50"
                  >
                    <Play className="w-3.5 h-3.5 fill-current" />
                    {isSimulatingMc ? "Running..." : "Run Simulation"}
                  </button>
                </div>
              </div>

              {mcResult && (
                <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                  {/* Stability Summary Card */}
                  <div className="p-4 bg-emerald-50/60 border border-emerald-200 rounded-xl space-y-3">
                    <div className="flex items-center gap-2">
                      <ShieldCheck className="w-5 h-5 text-emerald-700" />
                      <h4 className="text-xs font-bold text-emerald-900 uppercase">
                        Suitability Stability Index (SSI)
                      </h4>
                    </div>
                    <div className="text-2xl font-black text-emerald-900">
                      {mcResult.stability_summary.mean_stability_index_ssi}%
                    </div>
                    <p className="text-xs text-emerald-700">
                      Average probability of cadastral parcels retaining their baseline suitability classification across all weight draws.
                    </p>
                    <div className="border-t border-emerald-200 pt-2 space-y-1 text-xs">
                      <div className="flex justify-between">
                        <span className="text-emerald-800">Robust Gats (&ge;90% SSI):</span>
                        <span className="font-bold">{mcResult.stability_summary.robust_gats_count} ({mcResult.stability_summary.robust_pct}%)</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-amber-800">Moderate Gats (65-89% SSI):</span>
                        <span className="font-bold">{mcResult.stability_summary.moderate_gats_count} ({mcResult.stability_summary.moderate_pct}%)</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-rose-800">Vulnerable Gats (&lt;65% SSI):</span>
                        <span className="font-bold">{mcResult.stability_summary.vulnerable_gats_count} ({mcResult.stability_summary.vulnerable_pct}%)</span>
                      </div>
                    </div>
                  </div>

                  {/* Class Occurrence Distribution */}
                  <div className="p-4 bg-slate-50 border border-slate-200 rounded-xl space-y-3">
                    <h4 className="text-xs font-bold text-slate-800 uppercase">
                      Simulated Class Area Coverage (&mu;)
                    </h4>
                    <div className="space-y-2 text-xs">
                      <div className="flex justify-between">
                        <span className="text-slate-600">S1 (Highly Suitable):</span>
                        <span className="font-bold">{mcResult.class_frequencies.s1_mean_pct}%</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-600">S2 (Moderately Suitable):</span>
                        <span className="font-bold text-amber-700">{mcResult.class_frequencies.s2_mean_pct}%</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-600">S3 (Marginally Suitable):</span>
                        <span className="font-bold text-orange-700">{mcResult.class_frequencies.s3_mean_pct}%</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-600">N (Not Suitable):</span>
                        <span className="font-bold text-rose-700">{mcResult.class_frequencies.n_mean_pct}%</span>
                      </div>
                    </div>
                  </div>

                  {/* Scientific Interpretation */}
                  <div className="p-4 bg-slate-50 border border-slate-200 rounded-xl space-y-2 text-xs">
                    <h4 className="text-xs font-bold text-slate-800 uppercase">
                      Uncertainty Interpretation
                    </h4>
                    <p className="text-slate-600 leading-relaxed">
                      Parcels with high classification entropy concentrate in eastern vertisol transitions and heavy black depressions.
                      For commercial crop planning, focus capital investments in parcels achieving <strong>&ge;90% SSI</strong>.
                    </p>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}

        {/* TAB 4: SPATIAL GAT PARCEL INSPECTION */}
        {activeTab === "spatial_gat" && (
          <div className="space-y-6">
            <div className="bg-white p-5 rounded-2xl shadow-xs border border-slate-200">
              <h3 className="text-sm font-bold text-slate-800 uppercase tracking-wider mb-2">
                Cadastral Gat Parcel Sensitivity Inspector
              </h3>
              <p className="text-xs text-slate-500 mb-4">
                Inspect stability, class retention, and Shannon entropy for any individual survey parcel in Malegaon Khurd.
              </p>

              {/* Gat picker */}
              <div className="flex items-center gap-3 mb-6">
                <span className="text-xs font-semibold text-slate-600">Quick Select Gat:</span>
                <div className="flex flex-wrap gap-1.5">
                  {["1", "4", "17", "21", "45", "78", "82", "104", "109", "110", "112", "140", "152", "217"].map((g) => (
                    <button
                      key={g}
                      onClick={() => setSelectedGat(g)}
                      className={`px-3 py-1 text-xs font-bold rounded-lg transition-all ${
                        selectedGat === g
                          ? "bg-emerald-700 text-white"
                          : "bg-slate-100 hover:bg-slate-200 text-slate-700"
                      }`}
                    >
                      Gat {g}
                    </button>
                  ))}
                </div>
              </div>

              {gatData && gatData.crop_evaluations && (
                <div className="overflow-x-auto border border-slate-200 rounded-xl">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-slate-100 text-slate-700 font-bold">
                      <tr>
                        <th className="p-2.5">Crop</th>
                        <th className="p-2.5">Baseline Class</th>
                        <th className="p-2.5">Baseline Score</th>
                        <th className="p-2.5">Modal Class</th>
                        <th className="p-2.5">Stability (SSI %)</th>
                        <th className="p-2.5">Mean Score</th>
                        <th className="p-2.5">Score Std</th>
                        <th className="p-2.5">Sensitivity Category</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200">
                      {gatData.crop_evaluations.map((ev: any) => (
                        <tr key={ev.crop_code} className="hover:bg-slate-50">
                          <td className="p-2.5 font-bold uppercase">{ev.crop_code}</td>
                          <td className="p-2.5 font-semibold text-emerald-800">{ev.baseline_class}</td>
                          <td className="p-2.5">{ev.baseline_score}%</td>
                          <td className="p-2.5 font-semibold">{ev.modal_class}</td>
                          <td className="p-2.5 font-bold text-emerald-700">{ev.baseline_retention_pct}%</td>
                          <td className="p-2.5">{ev.score_mean}%</td>
                          <td className="p-2.5 text-slate-500">&plusmn;{ev.score_std}%</td>
                          <td className="p-2.5">
                            <span
                              className={`px-2 py-0.5 rounded text-[11px] font-semibold ${
                                ev.sensitivity_category?.includes("Robust") || ev.sensitivity_category?.includes("Low")
                                  ? "bg-emerald-100 text-emerald-800"
                                  : ev.sensitivity_category?.includes("Moderate")
                                  ? "bg-amber-100 text-amber-800"
                                  : "bg-rose-100 text-rose-800"
                              }`}
                            >
                              {ev.sensitivity_category}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}

        {/* TAB 5: TORNADO & RANKINGS */}
        {activeTab === "charts" && (
          <div className="space-y-6">
            <div className="bg-white p-5 rounded-2xl shadow-xs border border-slate-200">
              <h3 className="text-sm font-bold text-slate-800 uppercase tracking-wider mb-2">
                Criterion Sensitivity Ranking & Tornado Analysis ({selectedCrop.toUpperCase()})
              </h3>
              <p className="text-xs text-slate-500 mb-6">
                Quantifies the Composite Sensitivity Index (CSI), Spearman rank correlation (&rho;), and maximum parcel flip capacity.
              </p>

              {/* Horizontal Bar Visualizer */}
              <div className="space-y-3">
                {rankingRecords.map((r, idx) => (
                  <div key={r.criterion} className="space-y-1">
                    <div className="flex justify-between text-xs">
                      <span className="font-semibold text-slate-700">
                        {idx + 1}. {r.criterion.toUpperCase()} (Base: {r.baseline_weight}%)
                      </span>
                      <span className="font-bold text-emerald-800">
                        CSI: {r.composite_sensitivity_index} | &rho;: {r.spearman_rho} | Flips: {r.max_gats_flipped_oat} Gats
                      </span>
                    </div>
                    <div className="h-3 w-full bg-slate-100 rounded-full overflow-hidden">
                      <div
                        style={{ width: `${Math.min(100, r.composite_sensitivity_index * 1.5)}%` }}
                        className={`h-full rounded-full ${
                          idx === 0 ? "bg-rose-600" : idx === 1 ? "bg-amber-500" : "bg-emerald-600"
                        }`}
                      />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* TAB 6: REPORTS & EXPORTS */}
        {activeTab === "exports" && (
          <div className="space-y-6">
            <div className="bg-white p-5 rounded-2xl shadow-xs border border-slate-200">
              <h3 className="text-sm font-bold text-slate-800 uppercase tracking-wider mb-2">
                Downloadable Sensitivity Deliverables
              </h3>
              <p className="text-xs text-slate-500 mb-6">
                Export all validated statistical tables, cadastral shapefiles, and the formal publication-grade audit report.
              </p>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <a
                  href={cropSensitivityService.getPdfUrl()}
                  target="_blank"
                  rel="noreferrer"
                  className="p-4 border border-emerald-200 bg-emerald-50/50 hover:bg-emerald-100/50 rounded-xl transition-all group block"
                >
                  <FileText className="w-6 h-6 text-emerald-700 mb-2 group-hover:scale-105 transition-transform" />
                  <h4 className="text-xs font-bold text-slate-800">Publication PDF Report</h4>
                  <p className="text-[11px] text-slate-500 mt-1">
                    4-page comprehensive sensitivity audit report with equations, maps, and parcel tables.
                  </p>
                </a>

                <a
                  href={cropSensitivityService.getSummaryCsvUrl()}
                  className="p-4 border border-slate-200 bg-slate-50 hover:bg-slate-100 rounded-xl transition-all group block"
                >
                  <Download className="w-6 h-6 text-slate-700 mb-2 group-hover:scale-105 transition-transform" />
                  <h4 className="text-xs font-bold text-slate-800">Criterion Sensitivity CSV</h4>
                  <p className="text-[11px] text-slate-500 mt-1">
                    Complete tabular dataset containing Spearman correlations, OAT flips, and CSI scores.
                  </p>
                </a>

                <a
                  href={cropSensitivityService.getGeoJsonUrl()}
                  className="p-4 border border-slate-200 bg-slate-50 hover:bg-slate-100 rounded-xl transition-all group block"
                >
                  <Download className="w-6 h-6 text-slate-700 mb-2 group-hover:scale-105 transition-transform" />
                  <h4 className="text-xs font-bold text-slate-800">Cadastral GeoJSON</h4>
                  <p className="text-[11px] text-slate-500 mt-1">
                    All 217 validated parcels with embedded Stability Index (SSI) and modal suitability attributes.
                  </p>
                </a>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
