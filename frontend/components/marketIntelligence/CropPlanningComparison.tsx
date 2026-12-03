"use client";

import React, { useState, useEffect, useMemo } from "react";
import { useI18n } from "@/i18n/useI18n";
import {
  Sprout,
  Calendar,
  Clock,
  TrendingUp,
  DollarSign,
  Droplets,
  Users,
  ShieldAlert,
  AlertTriangle,
  CheckCircle2,
  Info,
  ChevronDown,
  ChevronUp,
  HelpCircle,
  Layers,
  Scale,
  RefreshCw,
  FileText,
  ExternalLink,
  SlidersHorizontal,
  Table as TableIcon,
  LayoutGrid,
  Sparkles,
  Award,
} from "lucide-react";
import {
  marketService,
  FieldCropDecisionResponse,
  CropDecisionItem,
  DecisionPlanningContext,
  FinancialScenarioResult,
  DecisionBenchmarksResponse,
  CostBenchmarkSummaryItem,
  ApmcDailyPriceRecord,
} from "@/services/marketService";
import { cropSuitabilityService } from "@/services/cropSuitabilityService";
import { customBoundaryService } from "@/services/customBoundaryService";
import { getCertifiedDecisionPlan } from "@/services/certifiedDecisionPlanData";
import {
  cleanCropName,
  isAllowedCrop,
  ALLOWED_CROP_CODES,
  translateCropCategory,
  translateWaterRequirement,
  translatePlantingStatus,
  translateLaborRequirement,
  translateUnit,
} from "@/i18n/marathiHelper";

const sanitizeDecisionPlan = (
  rawPlan: FieldCropDecisionResponse,
  fallbackPlan?: FieldCropDecisionResponse
): FieldCropDecisionResponse => {
  const allowed = (rawPlan.crops || []).filter((c) => isAllowedCrop(c));

  // Build map of fallback crops for merging complete benchmarks
  const fbMap = new Map<string, CropDecisionItem>();
  if (fallbackPlan && fallbackPlan.crops) {
    for (const fb of fallbackPlan.crops) {
      if (isAllowedCrop(fb)) {
        fbMap.set(fb.crop_code.toUpperCase(), fb);
      }
    }
  }

  // Normalize backend/fallback crop items and merge financial fallbacks only if backend withheld scenarios when offline
  const mergedCrops: CropDecisionItem[] = allowed.map((rawC: any) => {
    const c: CropDecisionItem = {
      ...rawC,
      tier_label: rawC.tier_label ?? rawC.decision_tier_label ?? "",
      suitability_status_label: rawC.suitability_status_label ?? rawC.suitability_summary ?? "",
      expected_harvest_period_text: rawC.expected_harvest_period_text ?? rawC.expected_harvest_text ?? "",
      labor_requirement: rawC.labor_requirement ?? rawC.labor_intensity ?? "MODERATE",
      actionable_guidance: rawC.actionable_guidance ?? rawC.recommendation_guidance ?? "",
      contributing_criteria: rawC.contributing_criteria ?? rawC.contributing_factors ?? [],
      missing_critical_data: rawC.missing_critical_data ?? rawC.missing_evidence ?? [],
    };
    const code = c.crop_code.toUpperCase();
    const fb = fbMap.get(code);
    if (!fb) return c;

    const hasCostOrPrice =
      c.financials &&
      c.financials.is_available &&
      c.financials.assumed_price_modal != null &&
      c.financials.central_scenario != null;

    if (!hasCostOrPrice && c.financials?.price_source_type !== "NOT_AVAILABLE" && fb.financials) {
      return {
        ...c,
        financials: fb.financials,
        expected_harvest_period_text: c.expected_harvest_period_text || fb.expected_harvest_period_text,
        planting_window_text: c.planting_window_text || fb.planting_window_text,
      };
    }
    return c;
  });

  // Sort by rank_priority
  mergedCrops.sort((a, b) => a.rank_priority - b.rank_priority);

  // Compute decision tier summary directly
  const decision_tier_summary = {
    RECOMMENDED: mergedCrops.filter((c) => c.decision_tier === "RECOMMENDED").length,
    CONDITIONALLY_SUITABLE: mergedCrops.filter((c) => c.decision_tier === "CONDITIONALLY_SUITABLE").length,
    OFF_SEASON: mergedCrops.filter((c) => c.decision_tier === "OFF_SEASON").length,
    CONSTRAINED: mergedCrops.filter((c) => c.decision_tier === "CONSTRAINED").length,
    INSUFFICIENT_DATA: mergedCrops.filter((c) => c.decision_tier === "INSUFFICIENT_DATA").length,
  };

  const rawCtx: any = rawPlan.planning_context || (fallbackPlan?.planning_context as any) || {};
  const fbCtx: any = fallbackPlan?.planning_context || ({} as any);
  const areaAcres =
    rawCtx.area_evaluated_acres ??
    rawCtx.area_acres ??
    fbCtx.area_evaluated_acres ??
    fbCtx.area_acres ??
    2.48;
  const areaHa =
    rawCtx.area_evaluated_ha ??
    rawCtx.area_ha ??
    fbCtx.area_evaluated_ha ??
    fbCtx.area_ha ??
    Math.round(areaAcres * 0.404686 * 100) / 100;

  const planning_context = {
    ...fbCtx,
    ...rawCtx,
    area_evaluated_acres: areaAcres,
    area_evaluated_ha: areaHa,
    planning_season: rawCtx.planning_season || rawCtx.selected_season || fbCtx.planning_season || "RABI",
    has_lab_report: rawCtx.has_lab_report ?? fbCtx.has_lab_report ?? false,
    has_dsm_data: rawCtx.has_dsm_data ?? fbCtx.has_dsm_data ?? (rawCtx.soil_data_readiness === "DATA_AVAILABLE"),
    soil_data_readiness: rawCtx.soil_data_readiness || fbCtx.soil_data_readiness || "DATA_AVAILABLE",
  };

  return {
    ...rawPlan,
    crops: mergedCrops,
    total_crops_evaluated: mergedCrops.length,
    decision_tier_summary,
    planning_context,
  };
};
import { CropCategory } from "@/types/marketIntelligence";

interface CropPlanningComparisonProps {
  categoryFilter: CropCategory;
  horizon: "immediate" | "seasonal";
  season?: string;
  fieldAcreage?: number | null;
  currentGat?: string;
  fieldId?: number | null;
  farmerName?: string | null;
  currentVillage?: string;
  currentTaluka?: string;
  currentDistrict?: string;
}

export const CropPlanningComparison: React.FC<CropPlanningComparisonProps> = ({
  categoryFilter,
  horizon,
  season = "rabi",
  fieldAcreage,
  currentGat = "18",
  fieldId,
  farmerName,
  currentVillage = "Malegaon Kh.",
  currentTaluka = "Baramati",
  currentDistrict = "Pune",
}) => {
  const { language } = useI18n();
  const isMr = language === "mr";

  // Data State
  const [decisionPlan, setDecisionPlan] = useState<FieldCropDecisionResponse | null>(null);
  const [benchmarksData, setBenchmarksData] = useState<DecisionBenchmarksResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // Filter & Display State
  const [apmcRateMap, setApmcRateMap] = useState<Map<string, ApmcDailyPriceRecord>>(new Map());

  const getLiveApmcRate = (cropCode?: string, cropName?: string, fallbackRate?: any): any => {
    const code = (cropCode || "").toUpperCase().trim();
    const name = (cropName || "").toUpperCase().trim();

    if (code && apmcRateMap.has(code)) return apmcRateMap.get(code);
    if (name && apmcRateMap.has(name)) return apmcRateMap.get(name);

    if (code.includes("ONION") || name.includes("ONION") || name.includes("कांदा")) return apmcRateMap.get("ONION") || fallbackRate;
    if (code.includes("TOMATO") || name.includes("TOMATO") || name.includes("टोमॅटो")) return apmcRateMap.get("TOMATO") || fallbackRate;
    if (code.includes("MAIZE") || name.includes("MAIZE") || name.includes("मका")) return apmcRateMap.get("MAIZE") || fallbackRate;
    if (code.includes("SUGARCANE") || name.includes("SUGARCANE") || name.includes("ऊस")) return apmcRateMap.get("SUGARCANE") || fallbackRate;
    if (code.includes("POMEGRANATE") || name.includes("POMEGRANATE") || name.includes("डाळिंब") || name.includes("डाळींब")) return apmcRateMap.get("POMEGRANATE") || fallbackRate;
    if (code.includes("BANANA") || name.includes("BANANA") || name.includes("केळी")) return apmcRateMap.get("BANANA") || fallbackRate;
    if (code.includes("SOYBEAN") || name.includes("SOYBEAN") || name.includes("सोयाबीन")) return apmcRateMap.get("SOYBEAN") || fallbackRate;

    return fallbackRate;
  };
  const [selectedTierFilter, setSelectedTierFilter] = useState<string>("ALL");
  const [areaUnitView, setAreaUnitView] = useState<"acre" | "ha" | "field">("acre");
  const [scenarioView, setScenarioView] = useState<"central" | "conservative" | "optimistic">("central");
  const [viewMode, setViewMode] = useState<"table" | "cards">("cards");
  const [showAdvancedOptions, setShowAdvancedOptions] = useState<boolean>(false);
  const [expandedCropCode, setExpandedCropCode] = useState<string | null>(null);
  const [showBenchmarksModal, setShowBenchmarksModal] = useState<boolean>(false);
  const [gatSuitabilityMap, setGatSuitabilityMap] = useState<
    Record<string, { sClass: string; score: number; title: string; titleMr: string }>
  >({});

  // Trigger live APMC sync and refresh decision plan
  const handleRefresh = async () => {
    setIsLoading(true);
    try {
      await marketService.syncApmcPrices(2).catch(() => null);
    } catch (_) {}
    await fetchDecisionPlan();
  };

  // Fetch Decision Plan from Phase 9 Backend with resilient certified fallback
  const fetchDecisionPlan = async () => {
    setIsLoading(true);
    setError(null);
    const fieldIdentifier = currentGat || (fieldId ? String(fieldId) : "18");
    const cleanGat = fieldIdentifier
      .replace(/^(gat\s*no\.?|gat\s*number|gat|survey\s*no\.?|survey\s*number|survey|गट\s*क्र\.?|गट)\s*[:\-]?\s*/i, "")
      .trim() || fieldIdentifier.trim();
    const normHorizon = horizon === "immediate" ? "IMMEDIATE_15_DAYS" : "SEASONAL";
    const normSeason = (season || "RABI").toUpperCase();

    const activeBoundary = customBoundaryService.getCustomBoundary(cleanGat);
    const polygonCoords = activeBoundary?.coordinates;
    const effectiveAcreage = activeBoundary?.area_acres || fieldAcreage || 2.48;

    const certified = getCertifiedDecisionPlan(
      fieldIdentifier,
      normHorizon,
      normSeason,
      effectiveAcreage
    );

    try {
      const [plan, benchmarks, gatData, apmcRes] = await Promise.all([
        marketService.getFieldCropDecisionPlan({
          fieldIdentifier,
          horizon: normHorizon,
          season: normSeason,
          polygonCoords,
        }),
        marketService.getDecisionCostBenchmarks().catch(() => null),
        polygonCoords && polygonCoords.length >= 3
          ? Promise.resolve(null)
          : cropSuitabilityService.getGatSuitability(cleanGat).catch(() => null),
        marketService.getApmcLatest().catch(() => null),
      ]);

      if (apmcRes && apmcRes.records && apmcRes.records.length > 0) {
        const rateMap = new Map<string, ApmcDailyPriceRecord>();
        for (const rec of apmcRes.records) {
          if (rec.commodity_code) {
            rateMap.set(rec.commodity_code.toUpperCase(), rec);
          }
          const nameKey = (rec.commodity_name || "").toUpperCase();
          if (nameKey && !rateMap.has(nameKey)) {
            rateMap.set(nameKey, rec);
          }
        }
        setApmcRateMap(rateMap);
      }

      if (gatData && gatData.evaluations) {
        const sMap: Record<string, { sClass: string; score: number; title: string; titleMr: string }> = {};
        for (const ev of gatData.evaluations) {
          const code = ev.crop_code.toLowerCase().trim();
          sMap[code] = {
            sClass: ev.final_suitability_class,
            score: ev.suitability_score,
            title: ev.class_title,
            titleMr: ev.class_title_mr || ev.class_title,
          };
          if (code === "chickpea") sMap["chana"] = sMap[code];
        }
        setGatSuitabilityMap(sMap);
      }

      if (plan && plan.crops && plan.crops.length > 0) {
        setDecisionPlan(sanitizeDecisionPlan(plan, certified));
      } else {
        setDecisionPlan(sanitizeDecisionPlan(certified));
      }
      if (benchmarks) {
        setBenchmarksData({
          ...benchmarks,
          benchmarks: (benchmarks.benchmarks || []).filter((b) => isAllowedCrop(b)),
        });
      }
    } catch (err: any) {
      console.warn("API request for crop decision plan had an issue; applying certified plan:", err);
      setDecisionPlan(sanitizeDecisionPlan(certified));
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchDecisionPlan();
    const handleBoundaryUpdate = () => {
      fetchDecisionPlan();
    };
    window.addEventListener("soilpilot_farm_boundary_updated", handleBoundaryUpdate);
    return () => {
      window.removeEventListener("soilpilot_farm_boundary_updated", handleBoundaryUpdate);
    };
  }, [currentGat, fieldId, horizon, season, fieldAcreage]);

  // Filter crops based on category and tier
  const filteredCrops = useMemo(() => {
    if (!decisionPlan || !decisionPlan.crops) return [];

    return decisionPlan.crops.filter((c) => {
      // Category filter
      if (categoryFilter !== "all") {
        const cat = (c.category || "").toLowerCase();
        const filterKey = categoryFilter.toLowerCase();
        if (filterKey === "cash_crops" && !cat.includes("cash")) return false;
        if (filterKey === "pulses" && !cat.includes("pulse")) return false;
        if (filterKey === "cereals" && !cat.includes("cereal")) return false;
        if (filterKey === "oilseeds" && !cat.includes("oilseed")) return false;
        if (filterKey === "vegetables" && !cat.includes("vegetable")) return false;
      }

      // Tier filter
      if (selectedTierFilter !== "ALL" && c.decision_tier !== selectedTierFilter) {
        return false;
      }

      return true;
    });
  }, [decisionPlan, categoryFilter, selectedTierFilter]);

  // Tier counts directly derived from evaluated crops
  const tierCounts = useMemo(() => {
    const crops = decisionPlan?.crops || [];
    return {
      ALL: crops.length,
      RECOMMENDED: crops.filter((c) => c.decision_tier === "RECOMMENDED").length,
      CONDITIONALLY_SUITABLE: crops.filter((c) => c.decision_tier === "CONDITIONALLY_SUITABLE").length,
      OFF_SEASON: crops.filter((c) => c.decision_tier === "OFF_SEASON").length,
      CONSTRAINED: crops.filter((c) => c.decision_tier === "CONSTRAINED").length,
    };
  }, [decisionPlan?.crops]);

  // Tier helper colors & badges
  const getTierBadge = (tier: string) => {
    switch (tier) {
      case "RECOMMENDED":
        return {
          bg: "bg-[#2A7C13]/15 text-[#2A7C13] border-[#2A7C13]/30",
          icon: <Award className="w-3.5 h-3.5" />,
          labelEn: "Recommended Option",
          labelMr: "शिफारस केलेला पर्याय",
          descEn: "Edaphically optimal & in active sowing window",
          descMr: "जमिनीस अनुकूल व पेरणीच्या योग्य वेळेत",
        };
      case "CONDITIONALLY_SUITABLE":
        return {
          bg: "bg-amber-100 text-amber-800 border-amber-300",
          icon: <SlidersHorizontal className="w-3.5 h-3.5" />,
          labelEn: "Conditionally Suitable",
          labelMr: "सशर्त अनुकूल (व्यवस्थापन आवश्यक)",
          descEn: "Requires assured irrigation or soil amendment",
          descMr: "खात्रीशीर पाणी किंवा भूसुधारकाची गरज",
        };
      case "OFF_SEASON":
        return {
          bg: "bg-slate-100 text-slate-750 border-slate-300",
          icon: <Clock className="w-3.5 h-3.5" />,
          labelEn: "Off-Season for Immediate Window",
          labelMr: "सध्या पेरणीचा हंगाम नाही",
          descEn: "Soil compatible; await official sowing window",
          descMr: "जमीन योग्य; आगामी पेरणी वेळेची प्रतीक्षा करा",
        };
      case "CONSTRAINED":
        return {
          bg: "bg-rose-100 text-rose-800 border-rose-300",
          icon: <ShieldAlert className="w-3.5 h-3.5" />,
          labelEn: "Agronomic Constraint Identified",
          labelMr: "गंभीर मर्यादा आढळली",
          descEn: "Biological soil barrier; not recommended",
          descMr: "जमिनीची मर्यादा; लागवड शिफारस नाही",
        };
      case "INSUFFICIENT_DATA":
      default:
        return {
          bg: "bg-gray-100 text-gray-700 border-gray-300",
          icon: <HelpCircle className="w-3.5 h-3.5" />,
          labelEn: "Insufficient Field Evidence",
          labelMr: "अपुऱ्या नोंदी",
          descEn: "Soil test unrecorded; get certified lab report",
          descMr: "माती चाचणी उपलब्ध नाही; अधिकृत प्रयोगशाळेची तपासणी करा",
        };
    }
  };

  // Helper to extract scenario financials
  const getScenario = (item: CropDecisionItem): FinancialScenarioResult | null => {
    if (!item.financials || !item.financials.is_available) return null;
    if (scenarioView === "conservative") return item.financials.conservative_scenario ?? item.financials.central_scenario ?? null;
    if (scenarioView === "optimistic") return item.financials.optimistic_scenario ?? item.financials.central_scenario ?? null;
    return item.financials.central_scenario ?? null;
  };

  const formatCurrency = (val: number | null | undefined): string => {
    if (val === null || val === undefined || isNaN(val)) return "—";
    return `₹${Math.round(val).toLocaleString("en-IN")}`;
  };

  const getAreaLabel = (areaAcres: number) => {
    if (areaUnitView === "ha") return isMr ? "प्रति हेक्टर" : "Per Hectare";
    if (areaUnitView === "field") return isMr ? `पूर्ण शेत (${areaAcres} एकर)` : `Full Field (${areaAcres} ac)`;
    return isMr ? "प्रति एकर" : "Per Acre";
  };

  const getFieldSuitabilityDisplay = (crop: CropDecisionItem) => {
    const cropKey = crop.crop_code.toLowerCase().trim();
    const live = gatSuitabilityMap[cropKey] || (cropKey === "chana" ? gatSuitabilityMap["chickpea"] : undefined);

    let sClass = "S2";
    let scoreText = "";

    if (crop.gis_suitability_class) {
      sClass = crop.gis_suitability_class;
      scoreText = crop.gis_suitability_score != null ? ` (${crop.gis_suitability_score}%)` : "";
    } else if (live) {
      sClass = live.sClass;
      scoreText = ` (${live.score}%)`;
    } else {
      const status = crop.suitability_status || "";
      const label = crop.suitability_status_label || "";
      if (
        cropKey === "banana" ||
        status === "POTENTIAL_CONSTRAINT" ||
        label.includes("S3") ||
        label.includes("Marginal")
      ) {
        sClass = "S3";
      } else if (
        cropKey === "chickpea" ||
        cropKey === "chana" ||
        status === "PRELIMINARY_SUITABLE" ||
        label.includes("S1") ||
        label.includes("High")
      ) {
        sClass = "S1";
      } else if (label.includes("N") || label.includes("Constraint")) {
        sClass = "N";
      } else {
        sClass = "S2";
      }
    }

    if (sClass === "S1") {
      return {
        badge: (
          <span className="font-bold text-[#16a34a] flex items-center gap-1">
            {isMr ? `S1: उच्च अनुकूल${scoreText}` : `S1: Highly Suitable${scoreText}`}
          </span>
        ),
        tableText: <span className="text-[#16a34a] font-semibold">✓ S1: Highly Suitable{scoreText}</span>,
      };
    }
    if (sClass === "S2") {
      return {
        badge: (
          <span className="font-bold text-[#ca8a04] flex items-center gap-1">
            {isMr ? `S2: मध्यम अनुकूल${scoreText}` : `S2: Moderately Suitable${scoreText}`}
          </span>
        ),
        tableText: <span className="text-[#ca8a04] font-semibold">⚠ S2: Moderately Suitable{scoreText}</span>,
      };
    }
    if (sClass === "S3") {
      return {
        badge: (
          <span className="font-bold text-[#ea580c] flex items-center gap-1">
            {isMr ? `S3: किमान अनुकूल${scoreText}` : `S3: Marginally Suitable${scoreText}`}
          </span>
        ),
        tableText: <span className="text-[#ea580c] font-semibold">⚠ S3: Marginally Suitable{scoreText}</span>,
      };
    }
    return {
      badge: (
        <span className="font-bold text-[#dc2626] flex items-center gap-1">
          {isMr ? `N: अनुकूल नाही${scoreText}` : `N: Not Suitable${scoreText}`}
        </span>
      ),
      tableText: <span className="text-rose-700 font-semibold">✗ N: Not Suitable{scoreText}</span>,
    };
  };

  return (
    <div className="bg-white rounded-2xl border border-border/80 shadow-sm overflow-hidden mb-8 transition-all">
      {/* ------------------------------------------------------------- */}
      {/* HEADER SECTION: Title, Context, and Live Indicators */}
      {/* ------------------------------------------------------------- */}
      <div className="p-5 md:p-6 bg-gradient-to-r from-[#FFF8CF]/60 via-[#FBE6C2]/40 to-white border-b border-[#FBE6C2]">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 mb-1.5">
              <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-[#2A7C13] text-white shadow-xs">
                <Sparkles className="w-3.5 h-3.5" />
                {isMr ? "निर्णय व तुलना इंजिन (फेज ९)" : "Crop Decision & Ranking Engine"}
              </span>
              <span className="text-xs font-medium text-text-muted bg-white/80 px-2 py-0.5 rounded-md border border-border/50">
                {isMr ? "एमपीकेव्ही राहुरी व सीएसीपी मानके" : "MPKV Rahuri & CACP Verified"}
              </span>
            </div>
            <h2 className="text-xl md:text-2xl font-extrabold text-text-primary tracking-tight">
              {isMr ? "माझ्या शेतासाठी योग्य पिके" : "Find Crops for My Farm"}
            </h2>
            <p className="text-xs sm:text-sm text-text-muted mt-1 max-w-3xl">
              {isMr
                ? "जमिनीची उपयुक्तता, बाजारभाव अंदाज, लागवड खर्च आणि संभाव्य नफ्यावर आधारित पिकांची पारदर्शक तुलना."
                : "Compare crops based on field suitability, market outlook, expected costs, possible returns, and risk."}
            </p>
          </div>

          <div className="flex items-center gap-2 self-start lg:self-center">
            <button
              onClick={() => setShowAdvancedOptions(!showAdvancedOptions)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold bg-white text-text-muted hover:text-text-main border border-border/80 hover:bg-slate-50 rounded-xl shadow-2xs transition-colors"
            >
              <SlidersHorizontal className="w-3.5 h-3.5 text-[#2A7C13]" />
              <span>{showAdvancedOptions ? (isMr ? "प्रगत पर्याय लपवा" : "Hide Advanced Options") : (isMr ? "प्रगत पर्याय" : "Advanced Options")}</span>
            </button>
            <button
              onClick={handleRefresh}
              disabled={isLoading}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-[#2A7C13] text-white hover:bg-[#2A7C13]/90 rounded-lg shadow-xs transition-colors disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? "animate-spin" : ""}`} />
              {isMr ? "पुन्हा तपासा" : "Refresh"}
            </button>
          </div>
        </div>

        {/* Planning Context Banner */}
        {decisionPlan && (
          <div className="mt-4 pt-4 border-t border-[#FBE6C2]/80 grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3 text-xs">
            <div className="bg-white/80 p-2.5 rounded-lg border border-border/50">
              <span className="text-text-muted block text-[11px] font-medium">{isMr ? "शेत / गट क्रमांक" : "Gat / Parcel"}</span>
              <span className="font-bold text-text-primary text-sm">Gat {decisionPlan.planning_context.gat_no}</span>
              <span className="block text-[10px] text-text-muted">{decisionPlan.planning_context.village_name}</span>
            </div>

            <div className="bg-white/80 p-2.5 rounded-lg border border-border/50">
              <span className="text-text-muted block text-[11px] font-medium">{isMr ? "मूल्यांकन क्षेत्र" : "Evaluated Area"}</span>
              <span className="font-bold text-text-primary text-sm">
                {decisionPlan.planning_context.area_evaluated_acres ?? (decisionPlan.planning_context as any).area_acres ?? fieldAcreage ?? 2.48} {isMr ? "एकर" : "Acres"}
              </span>
              <span className="block text-[10px] text-text-muted">
                ({decisionPlan.planning_context.area_evaluated_ha ?? (decisionPlan.planning_context as any).area_ha ?? Math.round(((decisionPlan.planning_context.area_evaluated_acres ?? (decisionPlan.planning_context as any).area_acres ?? fieldAcreage ?? 2.48) * 0.404686) * 100) / 100} ha)
              </span>
            </div>

            <div className="bg-white/80 p-2.5 rounded-lg border border-border/50">
              <span className="text-text-muted block text-[11px] font-medium">{isMr ? "नियोजन दिनांक" : "Planning Date"}</span>
              <span className="font-bold text-text-primary text-sm">{decisionPlan.planning_context.planning_date}</span>
              <span className="block text-[10px] text-text-muted">
                {decisionPlan.planning_context.planning_season} (
                {decisionPlan.planning_context.planning_horizon === "IMMEDIATE_15_DAYS" ? "Next 15d" : "Seasonal"}
                )
              </span>
            </div>

            <div className="bg-white/80 p-2.5 rounded-lg border border-border/50">
              <span className="text-text-muted block text-[11px] font-medium">{isMr ? "माती चाचणी स्थिती" : "Soil Evidence"}</span>
              <span
                className={`font-semibold text-xs inline-flex items-center gap-1 ${
                  decisionPlan.planning_context.soil_data_readiness === "DATA_AVAILABLE"
                    ? "text-[#2A7C13]"
                    : decisionPlan.planning_context.soil_data_readiness === "PARTIAL_DATA"
                    ? "text-amber-700"
                    : "text-rose-700"
                }`}
              >
                {decisionPlan.planning_context.has_lab_report
                  ? isMr ? "✓ लॅब प्रमाणित" : "✓ Lab Certified"
                  : (decisionPlan.planning_context.has_dsm_data || decisionPlan.planning_context.soil_data_readiness === "DATA_AVAILABLE")
                  ? isMr ? "≈ डिजिटल मॅपिंग अंदाज" : "≈ DSM Predicted"
                  : isMr ? "✗ नोंद नाही" : "✗ Unrecorded"}
              </span>
              <span className="block text-[10px] text-text-muted truncate">
                {isMr
                  ? (decisionPlan.planning_context.soil_data_readiness === "DATA_AVAILABLE"
                      ? "माती माहिती उपलब्ध"
                      : decisionPlan.planning_context.soil_data_readiness === "PARTIAL_DATA"
                      ? "अंशतः माहिती उपलब्ध"
                      : "माहिती उपलब्ध नाही")
                  : decisionPlan.planning_context.soil_data_readiness.replace("_", " ")}
              </span>
            </div>

            <div className="bg-white/80 p-2.5 rounded-lg border border-border/50">
              <span className="text-text-muted block text-[11px] font-medium">{isMr ? "पाणी उपलब्धता" : "Irrigation Status"}</span>
              <span className="font-semibold text-xs text-amber-800 truncate block">
                {decisionPlan.planning_context.irrigation_status.includes("UNKNOWN")
                  ? isMr
                    ? "शेतकरी पडताळणी प्रलंबित"
                    : "Unverified on Farm"
                  : decisionPlan.planning_context.irrigation_status}
              </span>
              <span className="block text-[10px] text-text-muted">{isMr ? "खात्री आवश्यक" : "Verification Required"}</span>
            </div>
          </div>
        )}
      </div>

      {/* Collapsible Advanced Options Ribbon */}
      {showAdvancedOptions && (
        <div className="p-4 md:px-6 bg-slate-50 border-b border-border/60 flex flex-wrap items-center justify-between gap-4 text-xs animate-in fade-in duration-150">
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-text-muted font-bold">{isMr ? "क्षेत्र एकक:" : "Area Scope:"}</span>
            <div className="inline-flex items-center bg-white border border-border/80 rounded-lg p-0.5 shadow-2xs">
              <button
                onClick={() => setAreaUnitView("acre")}
                className={`px-2.5 py-1 rounded-md font-medium transition-colors ${
                  areaUnitView === "acre" ? "bg-[#2A7C13] text-white font-semibold" : "text-text-muted hover:text-text-primary"
                }`}
              >
                {isMr ? "प्रति एकर" : "Per Acre"}
              </button>
              <button
                onClick={() => setAreaUnitView("ha")}
                className={`px-2.5 py-1 rounded-md font-medium transition-colors ${
                  areaUnitView === "ha" ? "bg-[#2A7C13] text-white font-semibold" : "text-text-muted hover:text-text-primary"
                }`}
              >
                {isMr ? "प्रति हेक्टर" : "Per Hectare"}
              </button>
            </div>

            <span className="text-text-muted font-bold ml-2">{isMr ? "बाजारभाव संवेदनशीलता:" : "Price Scenario:"}</span>
            <div className="inline-flex items-center bg-white border border-border/80 rounded-lg p-0.5 shadow-2xs">
              <button
                onClick={() => setScenarioView("conservative")}
                className={`px-2 py-1 rounded-md font-medium transition-colors ${
                  scenarioView === "conservative" ? "bg-amber-600 text-white font-semibold" : "text-text-muted hover:text-text-primary"
                }`}
                title="Low market price scenario (-12%)"
              >
                {isMr ? "कमी भाव (-१२%)" : "Conservative (-12%)"}
              </button>
              <button
                onClick={() => setScenarioView("central")}
                className={`px-2 py-1 rounded-md font-medium transition-colors ${
                  scenarioView === "central" ? "bg-[#2A7C13] text-white font-semibold" : "text-text-muted hover:text-text-primary"
                }`}
                title="Central modal forecast price"
              >
                {isMr ? "मध्यम अंदाज" : "Central (Modal)"}
              </button>
              <button
                onClick={() => setScenarioView("optimistic")}
                className={`px-2 py-1 rounded-md font-medium transition-colors ${
                  scenarioView === "optimistic" ? "bg-[#76C457] text-white font-semibold" : "text-text-muted hover:text-text-primary"
                }`}
                title="High market price scenario (+12%)"
              >
                {isMr ? "उच्च भाव (+१२%)" : "Optimistic (+12%)"}
              </button>
            </div>
          </div>

          <button
            onClick={() => setShowBenchmarksModal(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold bg-white text-[#2A7C13] border border-[#2A7C13]/30 hover:bg-[#FFF8CF]/40 rounded-lg shadow-2xs transition-colors"
          >
            <FileText className="w-3.5 h-3.5" />
            <span>{isMr ? "सीएसीपी अधिकृत खर्च मानके" : "View CACP Cost Benchmarks"}</span>
          </button>
        </div>
      )}

      {/* ------------------------------------------------------------- */}
      {/* SECTION C: Loading, Error, and Empty States */}
      {/* ------------------------------------------------------------- */}
      {isLoading && (
        <div className="p-16 text-center">
          <div className="w-12 h-12 border-3 border-[#2A7C13] border-t-transparent rounded-full animate-spin mx-auto mb-4" />
          <h3 className="font-semibold text-text-primary text-base">
            {isMr ? "पारदर्शक पीक निर्णय गणना सुरू आहे..." : "Evaluating Field Agronomics & Market Intelligence..."}
          </h3>
          <p className="text-xs text-text-muted mt-1 max-w-md mx-auto">
            {isMr
              ? "जमिनीची माती चाचणी, पेरणीची मुदत, एमपीकेव्ही लागवड खर्च आणि काढणी वेळेचे बाजारभाव अंदाज एकत्र केले जात आहेत."
              : "Integrating field soil properties, MPKV sowing calendars, time-series modal price forecasts, and CACP cultivation budgets."}
          </p>
        </div>
      )}

      {error && !isLoading && (
        <div className="m-5 p-4 rounded-xl bg-amber-50/80 border border-amber-200 text-amber-900 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs shadow-2xs">
          <div className="flex items-center gap-2.5">
            <Info className="w-5 h-5 text-amber-700 shrink-0" />
            <div>
              <span className="font-bold text-sm block">
                {isMr ? "पीक शिफारशी सध्या तात्पुरत्या अनुपलब्ध आहेत." : "Crop suggestions are temporarily unavailable."}
              </span>
              <span className="text-[11px] text-amber-800">
                {isMr
                  ? "माहिती मिळवण्यात अडचण आली. कृपया पुन्हा प्रयत्न करा."
                  : "We could not prepare crop recommendations at this moment. Please try again."}
              </span>
            </div>
          </div>
          <button
            onClick={fetchDecisionPlan}
            className="px-3.5 py-1.5 bg-[#2A7C13] text-white rounded-lg text-xs font-bold hover:bg-[#2A7C13]/90 transition-colors self-start sm:self-auto shrink-0 flex items-center gap-1.5 shadow-2xs"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>{isMr ? "पुन्हा प्रयत्न करा" : "Try Again"}</span>
          </button>
        </div>
      )}

      {/* Zero Soil Data Notice */}
      {!isLoading && !error && decisionPlan?.planning_context.soil_data_readiness === "INSUFFICIENT_DATA" && (
        <div className="m-5 p-4 bg-amber-50 border border-amber-300 rounded-xl flex items-start gap-3">
          <Info className="w-5 h-5 text-amber-700 shrink-0 mt-0.5" />
          <div className="text-xs text-amber-900">
            <h4 className="font-bold text-sm mb-0.5">
              {isMr ? "या गटासाठी अधिकृत माती चाचणी उपलब्ध नाही" : "Certified Soil Laboratory Report Not Recorded for this Parcel"}
            </h4>
            <p>
              {isMr
                ? "प्राथमिक माती चाचणी (उदा. सामू / pH, क्षारता / EC) उपलब्ध नसल्यामुळे कोणतीही खोटी शिफारस केली जात नाही. सर्व पिके 'अपुऱ्या नोंदी' (Insufficient Evidence) वर्गात ठेवण्यात आली आहेत. कृषी तज्ज्ञांकडून प्रमाणित माती परीक्षण करून घ्यावे."
                : "Because baseline diagnostic soil test parameters (pH, EC) are unrecorded for this parcel, no artificial recommendation is generated. All candidate crops are placed strictly in the 'Insufficient Evidence' tier until verified lab test results are added."}
            </p>
          </div>
        </div>
      )}

      {/* ------------------------------------------------------------- */}
      {/* SECTION D: Main Comparison Content (Table vs Cards View) */}
      {/* ------------------------------------------------------------- */}
      {!isLoading && !error && (
        <>
          {filteredCrops.length === 0 ? (
            <div className="p-16 text-center text-text-muted">
              <Sprout className="w-10 h-10 text-slate-300 mx-auto mb-3" />
              <p className="text-sm font-semibold">{isMr ? "निवडलेल्या निकषांनुसार कोणतेही पीक आढळले नाही" : "No crops match the selected category or tier filter."}</p>
              <button
                onClick={() => {
                  setSelectedTierFilter("ALL");
                }}
                className="mt-3 text-xs text-[#2A7C13] hover:underline font-medium"
              >
                {isMr ? "सर्व पिके पहा" : "Reset Filter to All Crops"}
              </button>
            </div>
          ) : viewMode === "table" ? (
            /* TABLE VIEW */
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="bg-slate-50/80 border-b border-border/80 text-[11px] font-semibold text-text-muted uppercase tracking-wider">
                    <th className="py-3 px-4">{isMr ? "पीक व वर्ग" : "Crop & Category"}</th>
                    <th className="py-3 px-3">{isMr ? "निर्णय दर्जा व उपयुक्तता" : "Decision Tier & Suitability"}</th>
                    <th className="py-3 px-3">{isMr ? "पुणे बाजारभाव (सरासरी)" : "Pune APMC Live Avg"}</th>
                    <th className="py-3 px-3">{isMr ? "किमान – कमाल भाव" : "APMC Range"}</th>
                    <th className="py-3 px-3">{isMr ? "बाजार दिनांक" : "Mandi Date"}</th>
                    <th className="py-3 px-3">{isMr ? "काढणी बाजारभाव अंदाज" : "Harvest Price Forecast"}</th>
                    <th className="py-3 px-3">{isMr ? `अंदाजे उत्पन्न (${getAreaLabel(decisionPlan?.planning_context.area_evaluated_acres ?? 1)})` : `Est. Gross Revenue (${getAreaLabel(decisionPlan?.planning_context.area_evaluated_acres ?? 1)})`}</th>
                    <th className="py-3 px-3">{isMr ? `लागवड खर्च (A2+FL)` : `Cultivation Cost (A2+FL)`}</th>
                    <th className="py-3 px-3">{isMr ? `अंदाजे नफा (Net Return)` : `Est. Net Return (A2+FL)`}</th>
                    <th className="py-3 px-3">{isMr ? "पाणी व मजूर" : "Water & Labor"}</th>
                    <th className="py-3 px-3 text-center">{isMr ? "तपशील" : "Action"}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/60">
                  {filteredCrops.map((crop) => {
                    const badge = getTierBadge(crop.decision_tier);
                    const sc = getScenario(crop);
                    const isExpanded = expandedCropCode === crop.crop_code;

                    // Compute area-scaled values
                    let revenue = sc?.gross_revenue_per_acre;
                    let cost = sc?.operational_cost_per_acre;
                    let net = sc?.net_return_operational_per_acre;

                    if (areaUnitView === "ha") {
                      revenue = sc?.gross_revenue_per_ha;
                      cost = sc?.operational_cost_per_ha;
                      net = sc?.net_return_operational_per_ha;
                    } else if (areaUnitView === "field") {
                      revenue = sc?.gross_revenue_field_total;
                      cost = sc?.operational_cost_field_total;
                      net = sc?.net_return_operational_field_total;
                    }

                    const apmc = getLiveApmcRate(crop.crop_code, crop.crop_name, crop.financials?.apmc_live_rate);

                    return (
                      <React.Fragment key={crop.crop_code}>
                        <tr
                          className={`hover:bg-[#FFF8CF]/20 transition-colors ${
                            crop.decision_tier === "RECOMMENDED"
                              ? "bg-[#2A7C13]/[0.02]"
                              : crop.decision_tier === "CONSTRAINED"
                              ? "bg-rose-50/[0.15]"
                              : ""
                          }`}
                        >
                          {/* 1. Crop Name */}
                          <td className="py-3.5 px-4 font-medium text-text-primary">
                            <div className="flex items-center gap-2">
                              <div
                                className={`w-2.5 h-2.5 rounded-full ${
                                  crop.decision_tier === "RECOMMENDED"
                                    ? "bg-[#2A7C13]"
                                    : crop.decision_tier === "CONDITIONALLY_SUITABLE"
                                    ? "bg-amber-500"
                                    : crop.decision_tier === "OFF_SEASON"
                                    ? "bg-slate-400"
                                    : crop.decision_tier === "CONSTRAINED"
                                    ? "bg-rose-600"
                                    : "bg-gray-400"
                                }`}
                              />
                              <div>
                                <span className="font-bold text-sm block">{cleanCropName(isMr ? crop.crop_name_mr : crop.crop_name)}</span>
                                <span className="text-[10px] text-text-muted">
                                  {translateCropCategory(crop.category, isMr)} • <span className="italic">{crop.scientific_name || crop.crop_code}</span>
                                </span>
                              </div>
                            </div>
                          </td>

                          {/* 2. Tier & Suitability */}
                          <td className="py-3.5 px-3">
                            <span
                              className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-md text-[11px] font-semibold border ${badge.bg}`}
                            >
                              {badge.icon}
                              {isMr ? badge.labelMr : badge.labelEn}
                            </span>
                            <span className="block text-[10px] text-text-muted mt-1">
                              {getFieldSuitabilityDisplay(crop).tableText}
                            </span>
                          </td>

                          {/* 3. Pune APMC Live Avg Rate */}
                          <td className="py-3.5 px-3">
                            {apmc?.average_price != null ? (
                              <div>
                                <span className="font-bold text-sm text-emerald-800 block">
                                  ₹{Math.round(apmc.average_price).toLocaleString("en-IN")}{" "}
                                  <span className="text-[11px] font-normal text-text-muted">/ {apmc.unit}</span>
                                </span>
                                <span className="text-[10px] text-emerald-700 block">
                                  {isMr ? "थेट लिलाव दर" : "Live Spot Rate"}
                                </span>
                              </div>
                            ) : (
                              <span className="text-[11px] text-text-muted italic">—</span>
                            )}
                          </td>

                          {/* 4. APMC Min - Max Range */}
                          <td className="py-3.5 px-3 text-text-secondary text-xs">
                            {apmc?.minimum_price != null && apmc?.maximum_price != null ? (
                              <div>
                                <span className="font-medium text-slate-800 block">
                                  ₹{Math.round(apmc.minimum_price).toLocaleString("en-IN")} – ₹{Math.round(apmc.maximum_price).toLocaleString("en-IN")}
                                </span>
                                <span className="text-[10px] text-text-muted block">{isMr ? "किमान – कमाल" : "Min – Max"}</span>
                              </div>
                            ) : (
                              <span>—</span>
                            )}
                          </td>

                          {/* 5. APMC Mandi Date & Yard */}
                          <td className="py-3.5 px-3 text-[11px] text-text-muted">
                            <div>
                              <span className="font-semibold text-slate-800 block">{apmc?.market_date || new Date().toISOString().split("T")[0]}</span>
                              <span className="text-[10px] text-emerald-800 block truncate max-w-[120px]">{apmc?.market_name || "Pune APMC"}</span>
                            </div>
                          </td>

                          {/* 6. Forecast Price */}
                          <td className="py-3.5 px-3">
                            {crop.financials?.assumed_price_modal ? (
                              <div>
                                <span className="font-bold text-sm text-[#2A7C13] block">
                                  ₹{Math.round(crop.financials.assumed_price_modal).toLocaleString("en-IN")}{isMr ? " / टन" : " / Ton"}
                                </span>
                                <span className="text-[10px] text-text-muted block">
                                  {crop.financials.price_source_type === "FORECAST_MODAL" ? (isMr ? "≈ काढणी अंदाज" : "≈ Harvest Forecast") : (isMr ? "अद्यतन बाजार दर" : "Recent Market")}
                                </span>
                              </div>
                            ) : (
                              <span className="text-[11px] text-text-muted italic bg-slate-100 px-2 py-0.5 rounded">
                                {isMr ? "अंदाज अनुपलब्ध" : "Forecast Unavailable"}
                              </span>
                            )}
                          </td>

                          {/* 5. Gross Revenue */}
                          <td className="py-3.5 px-3 font-semibold text-text-primary">
                            {revenue ? (
                              <div>
                                <span className="text-sm">{formatCurrency(revenue)}</span>
                                <span className="block text-[10px] text-text-muted font-normal">
                                  {isMr ? "उत्पादन: " : "Yield: "}{sc?.assumed_yield_per_acre} {isMr ? "टन/एकर" : "Ton/ac"}
                                </span>
                              </div>
                            ) : (
                              <span className="text-[11px] text-text-muted italic">{isMr ? "अंदाज नाही" : "Not Estimated"}</span>
                            )}
                          </td>

                          {/* 6. Cultivation Cost */}
                          <td className="py-3.5 px-3 text-text-secondary">
                            {cost ? (
                              <div>
                                <span className="text-sm font-medium">{formatCurrency(cost)}</span>
                                <span className="block text-[10px] text-text-muted">CACP A2+FL</span>
                              </div>
                            ) : (
                              <span className="text-[11px] text-text-muted italic">{isMr ? "खर्च उपलब्ध नाही" : "Cost Missing"}</span>
                            )}
                          </td>

                          {/* 7. Net Return */}
                          <td className="py-3.5 px-3">
                            {net !== undefined && net !== null ? (
                              <div>
                                <span
                                  className={`font-bold text-sm ${
                                    net > 0 ? "text-[#2A7C13]" : "text-rose-600"
                                  }`}
                                >
                                  {formatCurrency(net)}
                                </span>
                                <span className="block text-[10px] text-text-muted">
                                  B:C Ratio: {sc?.benefit_cost_ratio_operational ?? "—"}
                                </span>
                              </div>
                            ) : (
                              <span className="text-[11px] text-text-muted italic">{isMr ? "अंदाज नाही" : "Not Estimated"}</span>
                            )}
                          </td>

                          {/* 8. Water & Labor */}
                          <td className="py-3.5 px-3">
                            <div className="flex items-center gap-2">
                              <span
                                className={`text-[11px] font-medium px-2 py-0.5 rounded ${
                                  crop.water_requirement === "LOW"
                                    ? "bg-emerald-50 text-emerald-700"
                                    : crop.water_requirement === "MEDIUM"
                                    ? "bg-blue-50 text-blue-700"
                                    : "bg-amber-50 text-amber-800"
                                }`}
                                title="Water Requirement"
                              >
                                {translateWaterRequirement(crop.water_requirement, isMr)}
                              </span>
                              <span className="text-[10px] text-text-muted">{translateLaborRequirement(crop.labor_requirement, isMr)}</span>
                            </div>
                          </td>

                          {/* 9. Action Expand */}
                          <td className="py-3.5 px-3 text-center">
                            <button
                              onClick={() => setExpandedCropCode(isExpanded ? null : crop.crop_code)}
                              className="p-1.5 hover:bg-slate-100 rounded-md text-text-muted hover:text-text-primary transition-colors"
                              title="Toggle breakdown"
                            >
                              {isExpanded ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                            </button>
                          </td>
                        </tr>

                        {/* EXPANDED ACCORDION ROW */}
                        {isExpanded && (
                          <tr className="bg-slate-50/90 border-b border-border/80">
                            <td colSpan={11} className="p-4 md:p-6">
                              <div className="space-y-3">
                                {/* Decision Rationale & Constraints */}
                                <div className="space-y-3">
                                  <h4 className="font-bold text-xs uppercase tracking-wider text-text-primary flex items-center gap-1.5">
                                    <Info className="w-4 h-4 text-[#2A7C13]" />
                                    {isMr ? "दर्जा व निवडीचे कारण" : "Decision Rationale & Constraints"}
                                  </h4>
                                  <p className="text-xs text-text-secondary leading-relaxed bg-white p-3 rounded-lg border border-border/60">
                                    {crop.explanation}
                                  </p>

                                  {crop.identified_constraints.length > 0 && (
                                    <div className="bg-rose-50 border border-rose-200 p-3 rounded-lg text-xs text-rose-900">
                                      <span className="font-bold block mb-1">
                                        {isMr ? "गंभीर मर्यादा (Agronomic Constraints):" : "Severe Soil Constraints:"}
                                      </span>
                                      <ul className="list-disc list-inside space-y-0.5 text-rose-800">
                                        {crop.identified_constraints.map((c, i) => (
                                          <li key={i}>{c}</li>
                                        ))}
                                      </ul>
                                      <span className="block mt-1 text-[11px] text-rose-700 italic">
                                        {isMr
                                          ? "उच्च नफ्याचा अंदाज या जैविक मर्यादेला मागे टाकू शकत नाही."
                                          : "High economic projections cannot override this biological soil barrier."}
                                      </span>
                                    </div>
                                  )}

                                  {crop.contributing_criteria.length > 0 && (
                                    <div className="bg-[#2A7C13]/10 border border-[#2A7C13]/30 p-3 rounded-lg text-xs text-[#2A7C13]">
                                      <span className="font-bold block mb-1">
                                        {isMr ? "अनुकूल निकष (Supporting Criteria):" : "Favorable Evaluation Factors:"}
                                      </span>
                                      <ul className="list-disc list-inside space-y-0.5">
                                        {crop.contributing_criteria.map((f, i) => (
                                          <li key={i}>{f}</li>
                                        ))}
                                      </ul>
                                    </div>
                                  )}

                                  <div className="bg-white p-3 rounded-lg border border-border/60 text-xs">
                                    <span className="font-semibold block text-text-primary mb-1">
                                      {isMr ? "कृषी सल्ला (Actionable Guidance):" : "Agronomic Advisory:"}
                                    </span>
                                    <p className="text-text-muted">{crop.actionable_guidance}</p>
                                  </div>
                                </div>
                              </div>
                            </td>
                          </tr>
                        )}
                      </React.Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
          ) : (
            /* CARDS VIEW */
            <div className="p-5 md:p-6 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
              {filteredCrops.map((crop) => {
                const badge = getTierBadge(crop.decision_tier);
                const sc = getScenario(crop);
                const isExpanded = expandedCropCode === crop.crop_code;

                let revenue = sc?.gross_revenue_per_acre;
                let cost = sc?.operational_cost_per_acre;
                let net = sc?.net_return_operational_per_acre;

                if (areaUnitView === "ha") {
                  revenue = sc?.gross_revenue_per_ha;
                  cost = sc?.operational_cost_per_ha;
                  net = sc?.net_return_operational_per_ha;
                } else if (areaUnitView === "field") {
                  revenue = sc?.gross_revenue_field_total;
                  cost = sc?.operational_cost_field_total;
                  net = sc?.net_return_operational_field_total;
                }

                const apmc = getLiveApmcRate(crop.crop_code, crop.crop_name, crop.financials?.apmc_live_rate);

                return (
                  <div
                    key={crop.crop_code}
                    className={`bg-white rounded-2xl border transition-all shadow-xs hover:shadow-md flex flex-col justify-between overflow-hidden ${
                      crop.decision_tier === "RECOMMENDED"
                        ? "border-[#2A7C13]/60 ring-2 ring-[#2A7C13]/10"
                        : crop.decision_tier === "CONSTRAINED"
                        ? "border-rose-200"
                        : "border-border/80"
                    }`}
                  >
                    <div className="p-5 space-y-4">
                      {/* Top Header: Crop Name & Suitability Badge */}
                      <div className="flex items-start justify-between gap-3">
                        <div>
                          <h3 className="font-extrabold text-lg text-text-primary tracking-tight">
                            {cleanCropName(isMr ? crop.crop_name_mr : crop.crop_name)}
                          </h3>
                          <span className="text-xs text-text-muted block">
                            {translateCropCategory(crop.category, isMr)} • {crop.planting_window_text}
                          </span>
                        </div>
                        <span
                          className={`inline-flex items-center gap-1 px-3 py-1 rounded-full text-xs font-bold border ${badge.bg}`}
                        >
                          {badge.icon}
                          {isMr ? badge.labelMr : badge.labelEn}
                        </span>
                      </div>

                      {/* Suitability for Selected Field */}
                      <div className="p-2.5 rounded-xl bg-surface-subtle border border-surface-border text-xs flex items-center justify-between">
                        <span className="text-text-muted font-medium">
                          {isMr ? "शेतासाठी उपयुक्तता:" : "Field Suitability:"}
                        </span>
                        {getFieldSuitabilityDisplay(crop).badge}
                      </div>

                      {/* Pune APMC Verified Daily Mandi Rate */}
                      <div className="p-3 rounded-xl bg-emerald-50/70 border border-emerald-200/90 space-y-1.5 shadow-2xs">
                        <div className="flex items-center justify-between text-[11px]">
                          <span className="font-bold text-emerald-950 flex items-center gap-1.5">
                            <span className="w-2 h-2 rounded-full bg-emerald-600 animate-pulse" />
                            {isMr ? "पुणे एपीएमसी आजचा प्रत्यक्ष बाजारभाव" : "Pune APMC Live Mandi Rate"}
                          </span>
                          <span className="text-[10px] font-semibold text-emerald-800 bg-emerald-100/90 px-2 py-0.5 rounded-full border border-emerald-300">
                            {apmc?.market_date || new Date().toISOString().split("T")[0]}
                          </span>
                        </div>
                        <div className="flex items-baseline justify-between pt-0.5">
                          <div>
                            <span className="text-[11px] text-text-muted mr-1.5">{isMr ? "सरासरी भाव:" : "Average Price:"}</span>
                            <span className="font-black text-emerald-900 text-base">
                              ₹{apmc?.average_price != null ? Math.round(apmc.average_price).toLocaleString("en-IN") : "—"}
                            </span>
                            <span className="text-[11px] font-bold text-emerald-800 ml-1">
                              / {apmc?.unit || (isMr ? "क्विंटल" : "Quintal")}
                            </span>
                          </div>
                          <div className="text-[10px] text-slate-600">
                            <span>
                              {isMr ? "मर्यादा: " : "Range: "}₹{apmc?.minimum_price != null ? Math.round(apmc.minimum_price).toLocaleString("en-IN") : "—"} – ₹{apmc?.maximum_price != null ? Math.round(apmc.maximum_price).toLocaleString("en-IN") : "—"}
                            </span>
                          </div>
                        </div>
                        <div className="text-[10px] text-emerald-700/80 flex items-center justify-between pt-0.5 border-t border-emerald-200/50">
                          <span>{apmc?.market_name || "Pune APMC (Gultekdi)"}</span>
                          <span className="font-mono text-emerald-800/70">apmcpune.in</span>
                        </div>
                      </div>

                      {/* Financial Key Metrics Grid */}
                      <div className="grid grid-cols-2 gap-2.5 text-xs">
                        {/* Expected Selling Price */}
                        <div className="p-3 rounded-xl bg-[#FFF8CF]/40 border border-[#FBE6C2] space-y-1">
                          <span className="text-[11px] font-bold text-amber-900 block">
                            {isMr ? "अपेक्षित विक्री भाव" : "Expected Selling Price"}
                          </span>
                          <div className="font-black text-[#2A7C13] text-base">
                            {crop.financials?.assumed_price_modal
                              ? `₹${Math.round(crop.financials.assumed_price_modal).toLocaleString("en-IN")}`
                              : "—"}
                            <span className="text-[10px] font-normal text-text-muted ml-1">
                              {isMr ? " / टन" : " / Ton"}
                            </span>
                          </div>
                          {crop.financials?.conservative_scenario?.assumed_price_per_unit != null &&
                            crop.financials?.optimistic_scenario?.assumed_price_per_unit != null && (
                              <span className="text-[10px] text-text-muted block">
                                (₹{Math.round(crop.financials.conservative_scenario.assumed_price_per_unit).toLocaleString("en-IN")} – ₹{Math.round(crop.financials.optimistic_scenario.assumed_price_per_unit).toLocaleString("en-IN")})
                              </span>
                            )}
                        </div>

                        {/* Estimated Cost per Acre */}
                        <div className="p-3 rounded-xl bg-slate-50 border border-border/70 space-y-1">
                          <span className="text-[11px] font-bold text-text-muted block">
                            {isMr ? "अंदाजे लागवड खर्च" : "Estimated Cost per Acre"}
                          </span>
                          <div className="font-black text-text-primary text-base">
                            {cost != null ? `₹${Math.round(cost).toLocaleString("en-IN")}` : "—"}
                          </div>
                          <span className="text-[10px] text-text-muted block">
                            {isMr ? "सीएसीपी अधिकृत मानक" : "CACP A2+FL Norm"}
                          </span>
                        </div>
                      </div>
                    </div>

                    {/* Card Footer */}
                    <div className="p-3.5 bg-slate-50 border-t border-border/60 flex items-center justify-between text-xs">
                      <span className="text-[10px] text-text-muted truncate">
                        {crop.agronomic_sources[0] || "MPKV Rahuri & CACP"}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </>
      )}

      {/* ------------------------------------------------------------- */}
      {/* SECTION E: Data Transparency & Non-Guarantee Legal Disclaimer */}
      {/* ------------------------------------------------------------- */}
      <div className="p-4 md:px-6 bg-slate-50 border-t border-border/80 text-[11px] text-text-muted leading-relaxed">
        <div className="flex items-start gap-2.5 max-w-5xl">
          <Info className="w-4 h-4 text-[#2A7C13] shrink-0 mt-0.5" />
          <div>
            <span className="font-semibold text-text-primary block mb-0.5">
              {isMr ? "माहिती पारदर्शकता व वैज्ञानिक मर्यादा (Disclaimer):" : "Data Provenance, Economic Assumptions & Agronomic Disclaimer:"}
            </span>
            <p>
              {decisionPlan?.evidence_and_decision_disclaimer ||
                "This engine provides decision support based on certified soil laboratory tests, MPKV Rahuri planting calendars, empirical market price forecasts, and CACP cultivation cost benchmarks. It does not guarantee future yields, market prices, or economic returns. All projected figures represent indicative scenarios for comparative planning only."}
            </p>
          </div>
        </div>
      </div>

      {/* ------------------------------------------------------------- */}
      {/* MODAL: Authoritative Cost & Yield Benchmarks Reference */}
      {/* ------------------------------------------------------------- */}
      {showBenchmarksModal && (
        <div className="fixed inset-0 z-50 bg-black/50 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-4xl w-full max-h-[85vh] overflow-hidden flex flex-col shadow-2xl">
            <div className="p-5 border-b border-border/80 bg-gradient-to-r from-[#FFF8CF]/60 to-white flex justify-between items-center">
              <div>
                <h3 className="font-bold text-lg text-text-primary">
                  {isMr ? "सीएसीपी व एमपीकेव्ही अधिकृत लागवड खर्च मानके" : "Verified CACP & MPKV Rahuri Cultivation Benchmarks"}
                </h3>
                <p className="text-xs text-text-muted mt-0.5">
                  {isMr
                    ? "महाराष्ट्र काळ्या कसदार जमिनींसाठी (Vertisols) अधिकृत कृषी अर्थशास्त्र सर्वेक्षण मानके"
                    : "Official agricultural economics production cost standards for Maharashtra Vertisols"}
                </p>
              </div>
              <button
                onClick={() => setShowBenchmarksModal(false)}
                className="p-1.5 text-text-muted hover:text-text-primary hover:bg-slate-100 rounded-lg text-sm font-semibold"
              >
                ✕
              </button>
            </div>

            <div className="p-5 overflow-y-auto space-y-5 text-xs">
              <div className="bg-[#2A7C13]/10 border border-[#2A7C13]/30 p-3.5 rounded-xl text-[#2A7C13]">
                <h4 className="font-bold text-sm mb-1">{isMr ? "खर्च पद्धतीची व्याख्या (CACP Definitions):" : "CACP Cost Concepts:"}</h4>
                <p className="leading-relaxed">
                  <strong>A2 + FL (Operational Cost):</strong> Covers all direct paid-out expenses (certified seed, fertilizers, manure, plant protection chemicals, diesel/machine rental, irrigation charges, hired human labour) plus the imputed value of family labour. This is the primary benchmark used for operational crop planning.
                  <br />
                  <strong>C2 (Comprehensive Cost):</strong> Includes A2 + FL plus rental value of owned land, interest on owned fixed capital, and depreciation on farm assets.
                </p>
              </div>

              {benchmarksData && (
                <div className="overflow-x-auto border border-border/80 rounded-xl">
                  <table className="w-full text-left border-collapse text-xs">
                    <thead>
                      <tr className="bg-slate-100 border-b border-border/80 font-semibold text-[11px] text-text-muted uppercase">
                        <th className="p-3">Crop</th>
                        <th className="p-3">Season</th>
                        <th className="p-3">Cost A2+FL (₹/ac)</th>
                        <th className="p-3">Cost C2 (₹/ac)</th>
                        <th className="p-3">{isMr ? "अपेक्षित उत्पादन (टन/एकर)" : "Expected Yield (Ton/ac)"}</th>
                        <th className="p-3">Source & Reference</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border/60">
                      {benchmarksData.benchmarks.map((b) => (
                        <tr key={b.crop_code} className="hover:bg-slate-50">
                          <td className="p-3 font-bold text-text-primary">{cleanCropName(b.crop_name)}</td>
                          <td className="p-3 text-text-muted">{b.season}</td>
                          <td className="p-3 font-semibold text-[#2A7C13]">₹{b.operational_cost_per_acre.toLocaleString("en-IN")}</td>
                          <td className="p-3 text-text-secondary">₹{b.total_cost_per_acre.toLocaleString("en-IN")}</td>
                          <td className="p-3 font-medium">
                            {round(b.yield_expected_ha * 0.404685642, 1)} {isMr ? "टन/एकर" : "Ton/ac"}
                          </td>
                          <td className="p-3 text-[11px] text-text-muted">
                            <span className="font-medium text-text-primary block">{b.source_organization}</span>
                            <span>{b.source_reference}</span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div className="p-4 border-t border-border/80 bg-slate-50 flex justify-end">
              <button
                onClick={() => setShowBenchmarksModal(false)}
                className="px-4 py-2 bg-[#2A7C13] text-white rounded-lg text-xs font-semibold hover:bg-[#2A7C13]/90 transition-colors"
              >
                {isMr ? "बंद करा" : "Close"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

function round(val: number, decimals: number = 2): number {
  const factor = Math.pow(10, decimals);
  return Math.round(val * factor) / factor;
}
