"use client";

import React, { useEffect, useState } from "react";
import { ChevronDown, ChevronUp } from "lucide-react";
import {
  marketService,
  CropDecisionItem,
  ApmcDailyPriceRecord,
} from "@/services/marketService";
import { getCertifiedDecisionPlan } from "@/services/certifiedDecisionPlanData";
import { customBoundaryService } from "@/services/customBoundaryService";
import { translateUnit } from "@/i18n/marathiHelper";

export function useCropEconomicsLookup(
  gatNo?: string,
  horizon: "IMMEDIATE_15_DAYS" | "SEASONAL" = "IMMEDIATE_15_DAYS",
  season: string = "RABI",
  fieldAcreage: number = 2.48
) {
  const [crops, setCrops] = useState<CropDecisionItem[]>([]);
  const [apmcMap, setApmcMap] = useState<Map<string, ApmcDailyPriceRecord>>(new Map());

  useEffect(() => {
    let cancelled = false;
    const fieldIdentifier = gatNo || "18";
    const cleanGat =
      fieldIdentifier
        .replace(/^(gat\s*no\.?|gat\s*number|gat|survey\s*no\.?|survey\s*number|survey|गट\s*क्र\.?|गट)\s*[:\-]?\s*/i, "")
        .trim() || "18";
    const activeBoundary = customBoundaryService.getCustomBoundary(cleanGat);
    const effectiveAcreage = activeBoundary?.area_acres || fieldAcreage || 2.48;
    const normSeason = (season || "RABI").toUpperCase();

    const certified = getCertifiedDecisionPlan(
      fieldIdentifier,
      horizon,
      normSeason,
      effectiveAcreage
    );

    Promise.all([
      marketService
        .getFieldCropDecisionPlan({
          fieldIdentifier,
          horizon,
          season: normSeason,
          polygonCoords: activeBoundary?.coordinates,
        })
        .catch(() => null),
      marketService.getApmcLatest().catch(() => null),
    ]).then(([plan, apmcRes]) => {
      if (cancelled) return;
      const merged = new Map<string, CropDecisionItem>();
      for (const c of certified.crops || []) {
        merged.set(c.crop_code.toUpperCase(), c);
      }
      if (plan?.crops?.length) {
        for (const c of plan.crops) {
          merged.set(c.crop_code.toUpperCase(), c);
        }
      }
      setCrops(Array.from(merged.values()));

      if (apmcRes?.records?.length) {
        const rateMap = new Map<string, ApmcDailyPriceRecord>();
        for (const rec of apmcRes.records) {
          if (rec.commodity_code) rateMap.set(rec.commodity_code.toUpperCase(), rec);
          const nameKey = (rec.commodity_name || "").toUpperCase();
          if (nameKey && !rateMap.has(nameKey)) rateMap.set(nameKey, rec);
        }
        setApmcMap(rateMap);
      }
    });

    return () => {
      cancelled = true;
    };
  }, [gatNo, horizon, season, fieldAcreage]);

  const findDecisionCrop = (cropCode?: string, cropName?: string): CropDecisionItem | null => {
    const code = (cropCode || "").toUpperCase().trim();
    const name = (cropName || "").toUpperCase().trim();
    const direct = crops.find(
      (c) =>
        c.crop_code.toUpperCase() === code ||
        c.crop_name.toUpperCase() === name
    );
    if (direct) return direct;

    const aliases: [string[], string[]][] = [
      [["ONION", "कांदा"], ["ONION"]],
      [["TOMATO", "टोमॅटो"], ["TOMATO"]],
      [["MAIZE", "मका"], ["MAIZE"]],
      [["SUGARCANE", "ऊस"], ["SUGARCANE"]],
      [["POMEGRANATE", "डाळिंब", "डाळींब"], ["POMEGRANATE"]],
      [["BANANA", "केळी"], ["BANANA"]],
      [["SOYBEAN", "सोयाबीन"], ["SOYBEAN"]],
      [["WHEAT", "गहू"], ["WHEAT"]],
      [["CHICKPEA", "CHANA", "हरभरा"], ["CHICKPEA", "CHANA"]],
      [["JOWAR", "SORGHUM", "ज्वारी"], ["JOWAR", "SORGHUM"]],
      [["BAJRA", "PEARL MILLET", "बाजरी"], ["BAJRA"]],
      [["GROUNDNUT", "भुईमूग"], ["GROUNDNUT"]],
      [["COTTON", "कापूस"], ["COTTON"]],
      [["TUR", "PIGEON PEA", "तूर"], ["TUR"]],
    ];
    for (const [patterns, targets] of aliases) {
      if (patterns.some((p) => code.includes(p) || name.includes(p))) {
        const found = crops.find((c) =>
          targets.some((t) => c.crop_code.toUpperCase().includes(t) || c.crop_name.toUpperCase().includes(t))
        );
        if (found) return found;
      }
    }
    return null;
  };

  const findApmc = (cropCode?: string, cropName?: string, fallbackRate?: any): any => {
    const code = (cropCode || "").toUpperCase().trim();
    const name = (cropName || "").toUpperCase().trim();
    if (code && apmcMap.has(code)) return apmcMap.get(code);
    if (name && apmcMap.has(name)) return apmcMap.get(name);
    if (code.includes("ONION") || name.includes("ONION") || name.includes("कांदा")) return apmcMap.get("ONION") || fallbackRate;
    if (code.includes("TOMATO") || name.includes("TOMATO") || name.includes("टोमॅटो")) return apmcMap.get("TOMATO") || fallbackRate;
    if (code.includes("MAIZE") || name.includes("MAIZE") || name.includes("मका")) return apmcMap.get("MAIZE") || fallbackRate;
    if (code.includes("SUGARCANE") || name.includes("SUGARCANE") || name.includes("ऊस")) return apmcMap.get("SUGARCANE") || fallbackRate;
    if (code.includes("POMEGRANATE") || name.includes("POMEGRANATE") || name.includes("डाळिंब") || name.includes("डाळींब")) return apmcMap.get("POMEGRANATE") || fallbackRate;
    if (code.includes("BANANA") || name.includes("BANANA") || name.includes("केळी")) return apmcMap.get("BANANA") || fallbackRate;
    if (code.includes("SOYBEAN") || name.includes("SOYBEAN") || name.includes("सोयाबीन")) return apmcMap.get("SOYBEAN") || fallbackRate;
    return fallbackRate;
  };

  return { findDecisionCrop, findApmc };
}

interface CropCalculationDetailsProps {
  decisionCrop: CropDecisionItem | null;
  apmcRecord?: any;
  fallbackGuidance?: string;
  isMr: boolean;
}

export const CropCalculationDetails: React.FC<CropCalculationDetailsProps> = ({
  decisionCrop,
  apmcRecord,
  fallbackGuidance,
  isMr,
}) => {
  const [expanded, setExpanded] = useState(false);

  if (!decisionCrop) return null;

  const fin = decisionCrop.financials;
  const apmc = apmcRecord || (decisionCrop as any).live_apmc_benchmark;
  const centralScenario = fin?.central_scenario;
  const cost = fin?.cost_breakdown?.operational_cost_per_acre ?? centralScenario?.operational_cost_per_acre;
  const netReturn = centralScenario?.net_return_operational_per_acre;
  const grossRev = centralScenario?.gross_revenue_per_acre;
  const guidance = decisionCrop.actionable_guidance || fallbackGuidance;

  return (
    <div className="rounded-xl border border-surface-border bg-white overflow-hidden">
      {/* Compact Financial Summary + Toggle */}
      <div className="p-3 flex flex-wrap items-center justify-between gap-3 bg-slate-50/80">
        <div className="flex flex-wrap items-center gap-4 text-xs">
          <div>
            <span className="text-[10px] text-text-muted block">
              {isMr ? "अपेक्षित विक्री भाव" : "Expected Selling Price"}
            </span>
            <strong className="text-[#2A7C13]">
              {fin?.assumed_price_modal
                ? `₹${Math.round(fin.assumed_price_modal).toLocaleString("en-IN")} / ${isMr ? "टन" : "Ton"}`
                : "—"}
            </strong>
          </div>
          <div>
            <span className="text-[10px] text-text-muted block">
              {isMr ? "एकूण लागवड खर्च / एकर" : "Total Cost / Acre"}
            </span>
            <strong className="text-text-main">
              {cost != null ? `₹${Math.round(cost).toLocaleString("en-IN")}` : "—"}
            </strong>
          </div>
          <div>
            <span className="text-[10px] text-text-muted block">
              {isMr ? "अपेक्षित निव्वळ नफा / एकर" : "Expected Net Return / Acre"}
            </span>
            <strong className={netReturn != null && netReturn >= 0 ? "text-emerald-700" : "text-rose-700"}>
              {netReturn != null ? `₹${Math.round(netReturn).toLocaleString("en-IN")}` : "—"}
            </strong>
          </div>
        </div>

        <button
          type="button"
          onClick={() => setExpanded((v) => !v)}
          className="font-bold text-xs text-[#2A7C13] hover:underline inline-flex items-center gap-1 py-1 px-2.5 rounded-lg hover:bg-[#FFF8CF]/50 transition-colors"
        >
          <span>
            {expanded
              ? isMr ? "तपशील लपवा" : "Hide Details"
              : isMr ? "गणना व सविस्तर तपशील पहा" : "See calculation details"}
          </span>
          {expanded ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
        </button>
      </div>

      {expanded && (
        <div className="p-4 bg-slate-50/90 border-t border-surface-border text-xs space-y-3.5">
          {/* Pune APMC Official Live Auction Benchmark */}
          <div className="p-3.5 rounded-xl bg-emerald-50/70 border border-emerald-200/90 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <span className="font-bold text-emerald-950 text-xs flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full bg-emerald-600 animate-pulse" />
                {isMr
                  ? "पुणे कृषी उत्पन्न बाजार समिती (थेट दर संदर्भ):"
                  : "Pune APMC Official Live Auction Benchmark:"}
              </span>
              <span className="text-[10px] text-emerald-800 font-semibold bg-emerald-100/90 px-2 py-0.5 rounded-full border border-emerald-300">
                {apmc?.market_date || new Date().toISOString().split("T")[0]}
              </span>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 pt-1">
              <div className="bg-white/90 p-2 rounded-lg border border-emerald-100">
                <span className="text-text-muted text-[10px] block">
                  {isMr ? "आजचा सरासरी बाजारभाव" : "Actual Mandi Avg"}:
                </span>
                <span className="font-black text-emerald-800 text-sm">
                  ₹{apmc?.average_price != null ? Math.round(apmc.average_price).toLocaleString("en-IN") : "—"}{" "}
                  <span className="text-[10px] font-normal text-text-muted">
                    / {translateUnit(apmc?.unit, isMr)}
                  </span>
                </span>
              </div>
              <div className="bg-white/90 p-2 rounded-lg border border-emerald-100">
                <span className="text-text-muted text-[10px] block">
                  {isMr ? "टन रूपांतरण दर" : "Tonne Equivalent"}:
                </span>
                <span className="font-black text-slate-800 text-sm">
                  ₹
                  {apmc?.average_price != null
                    ? apmc.unit === "टन"
                      ? Math.round(apmc.average_price).toLocaleString("en-IN")
                      : Math.round(apmc.average_price * 10).toLocaleString("en-IN")
                    : "—"}{" "}
                  <span className="text-[10px] font-normal text-text-muted">
                    / {isMr ? "टन" : "Ton"}
                  </span>
                </span>
              </div>
              <div className="bg-white/90 p-2 rounded-lg border border-emerald-100 col-span-2 sm:col-span-1">
                <span className="text-text-muted text-[10px] block">
                  {isMr ? "लिलाव मर्यादा" : "Auction Range"}:
                </span>
                <span className="font-semibold text-slate-700 text-xs">
                  ₹{apmc?.minimum_price != null ? Math.round(apmc.minimum_price).toLocaleString("en-IN") : "—"} – ₹
                  {apmc?.maximum_price != null ? Math.round(apmc.maximum_price).toLocaleString("en-IN") : "—"}
                </span>
              </div>
            </div>
            <p className="text-[10px] text-emerald-800/80 pt-1 border-t border-emerald-200/50">
              {isMr
                ? "टीप: हा आजचा थेट लिलाव दर आहे, तर वरील 'अपेक्षित विक्री भाव' हा काढणीच्या हंगामासाठीचा आर्थिक अंदाज आहे. अंदाजे निव्वळ नफा = (अपेक्षित उत्पादन × विक्री भाव) − लागवड खर्च या सूत्राने काढला जातो."
                : "Note: Live APMC rate reflects actual spot auction trading today at Pune APMC (Gultekdi / Sub-yards), while Expected Selling Price is the forward-looking harvest forecast. Net Return = (Yield × Selling Price) − Cultivation Cost."}
            </p>
          </div>

          {/* Net Return Formula Callout */}
          <div className="p-3 rounded-xl bg-white border border-[#2A7C13]/30 space-y-1.5">
            <span className="text-[11px] font-bold text-[#2A7C13] block">
              {isMr ? "नफा गणना सूत्र:" : "Net Return Calculation Formula:"}
            </span>
            <code className="text-[11px] font-semibold text-text-main block bg-slate-100 p-2 rounded-lg">
              {isMr
                ? "संभाव्य निव्वळ नफा = (अपेक्षित उत्पादन × अपेक्षित विक्री भाव) − एकूण लागवड खर्च"
                : "Expected Net Return = (Expected Yield × Selling Price) − Cultivation Cost"}
            </code>
            {centralScenario && fin?.yield_benchmark && fin?.assumed_price_modal != null && cost != null && (
              <div className="text-[11px] text-text-muted pt-0.5">
                {isMr ? "गणना: " : "Computed: "}
                <strong className="text-text-main">
                  ({fin.yield_benchmark.yield_expected_per_acre} Ton × ₹
                  {Math.round(fin.assumed_price_modal).toLocaleString("en-IN")}) − ₹
                  {Math.round(cost).toLocaleString("en-IN")} ={" "}
                </strong>
                <strong className="text-emerald-700">
                  ₹{Math.round(netReturn ?? (grossRev ?? 0) - cost).toLocaleString("en-IN")} / acre
                </strong>
              </div>
            )}
          </div>

          {/* Expected Yield Assumptions */}
          {fin?.yield_benchmark && (
            <div className="p-3 rounded-xl bg-white border border-surface-border space-y-1.5">
              <span className="text-[11px] font-bold text-text-main block">
                {isMr ? "अपेक्षित उत्पादन अंदाज (Yield Assumptions):" : "Expected Yield Assumptions:"}
              </span>
              <div className="grid grid-cols-3 gap-2 text-[11px] pt-1">
                <div className="bg-slate-50 p-2 rounded-lg text-center">
                  <span className="text-text-muted block text-[10px]">{isMr ? "किमान" : "Min"}</span>
                  <strong className="text-text-main">
                    {fin.yield_benchmark.yield_min_per_acre} {isMr ? "टन/एकर" : "Ton/ac"}
                  </strong>
                </div>
                <div className="bg-[#2A7C13]/10 p-2 rounded-lg text-center border border-[#2A7C13]/20">
                  <span className="text-[#2A7C13] block text-[10px] font-bold">
                    {isMr ? "सरासरी" : "Central"}
                  </span>
                  <strong className="text-[#2A7C13]">
                    {fin.yield_benchmark.yield_expected_per_acre} {isMr ? "टन/एकर" : "Ton/ac"}
                  </strong>
                </div>
                <div className="bg-slate-50 p-2 rounded-lg text-center">
                  <span className="text-text-muted block text-[10px]">{isMr ? "कमाल" : "Optimal"}</span>
                  <strong className="text-text-main">
                    {fin.yield_benchmark.yield_max_per_acre} {isMr ? "टन/एकर" : "Ton/ac"}
                  </strong>
                </div>
              </div>
            </div>
          )}

          {/* Cultivation Cost Breakdown */}
          {fin?.cost_breakdown && (
            <div className="p-3 rounded-xl bg-white border border-surface-border space-y-2">
              <span className="text-[11px] font-bold text-text-main block">
                {isMr ? "लागवड खर्च घटक (CACP Cultivation Costs):" : "Cultivation Cost Breakdown:"}
              </span>
              <div className="divide-y divide-surface-border/50 text-[11px]">
                {fin.cost_breakdown.components.map((comp: any, idx: number) => {
                  const compLabel = isMr
                    ? comp.component_name_mr || comp.component_name_en || comp.component_name || "Cost Item"
                    : comp.component_name_en || comp.component_name || comp.component_name_mr || "Cost Item";
                  const compCost =
                    comp.cost_per_acre ??
                    comp.amount_per_acre ??
                    ((comp.cost_per_ha ?? comp.amount_per_ha ?? 0) / 2.47105);
                  return (
                    <div key={comp.component_key || compLabel || idx} className="py-1.5 flex justify-between gap-2">
                      <span className="text-text-muted">{compLabel}</span>
                      <span className="font-semibold text-text-main shrink-0">
                        ₹{Math.round(Number(compCost) || 0).toLocaleString("en-IN")}
                      </span>
                    </div>
                  );
                })}
                <div className="pt-2 flex justify-between font-bold text-text-main">
                  <span>{isMr ? "एकूण खर्च (A2+FL)" : "Total Operational Cost"}</span>
                  <span>
                    ₹{Math.round(fin.cost_breakdown.operational_cost_per_acre).toLocaleString("en-IN")}
                  </span>
                </div>
              </div>
            </div>
          )}

          {/* Agronomic Advisory & Guidance */}
          {guidance && (
            <div className="p-3 rounded-xl bg-white border border-surface-border text-xs">
              <span className="font-bold text-text-main block mb-1">
                {isMr ? "कृषी सल्ला व मार्गदर्शन:" : "Agronomic Advisory & Guidance:"}
              </span>
              <p className="text-text-muted leading-relaxed">{guidance}</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
