"use client";

import React, { useEffect, useState, useCallback, useMemo, Suspense } from "react";
import Link from "next/link";
import { useSearchParams, useRouter } from "next/navigation";
import { useI18n } from "@/i18n/useI18n";
import { useAuth } from "@/context/AuthContext";
import { useSelectedFarmer } from "@/context/FarmerContext";
import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import { reportService } from "@/services/reportService";
import { marketService } from "@/services/marketService";
import { customBoundaryService, CustomFarmBoundary } from "@/services/customBoundaryService";
import { SoilHealthReport } from "@/types/soilHealth";
import { SoilReportHeader } from "@/components/soil/SoilReportHeader";
import { FarmerSampleInfoTable } from "@/components/soil/FarmerSampleInfoTable";
import { SoilParameterTable } from "@/components/soil/SoilParameterTable";
import { SoilReportFooter } from "@/components/soil/SoilReportFooter";
import {
  Download,
  Printer,
  AlertCircle,
  RefreshCw,
  ArrowLeft,
  CheckCircle2,
  Layers,
  MapPin,
} from "lucide-react";
import { translateGeoName, translateFarmerName } from "@/i18n/marathiHelper";
import { getLiveDateStr } from "@/lib/dateUtils";

type ButtonState = "idle" | "loading" | "success" | "error";

function formatINR(amount: number, signed: boolean = false): string {
  const rounded = Math.round(Number(amount) || 0);
  const absFormatted = Math.abs(rounded).toLocaleString("en-IN");
  const sign = signed && rounded > 0 ? "+" : rounded < 0 ? "-" : "";
  return `${sign}₹${absFormatted}`;
}

function ReportsContent() {
  const { locale } = useI18n();
  const { field, farmer, location, loading: authLoading } = useAuth();
  const { selectedFarmer } = useSelectedFarmer();
  const searchParams = useSearchParams();
  const router = useRouter();
  const urlGat = searchParams?.get("gat");

  const [report, setReport] = useState<SoilHealthReport | null>(null);
  const [liveMarketRecords, setLiveMarketRecords] = useState<Record<string, any>>({});
  const [liveMarketDate, setLiveMarketDate] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [detailedDownloadState, setDetailedDownloadState] = useState<ButtonState>("idle");
  const [isMounted, setIsMounted] = useState<boolean>(false);

  const [selectedGat, setSelectedGat] = useState<string>("35");
  const [gatInput, setGatInput] = useState<string>("35");
  const [customBoundary, setCustomBoundary] = useState<CustomFarmBoundary | null>(null);
  const [boundaryMode, setBoundaryMode] = useState<"polygon" | "gat">("gat");

  // Dynamic rendered satellite plot images for all crops in custom polygon mode (blob URLs)
  const [polygonPlotUrls, setPolygonPlotUrls] = useState<Record<string, string>>({});

  // Sync active Gat from URL / localStorage / sessionStorage
  useEffect(() => {
    setIsMounted(true);
    let resolvedGat = "35";
    if (urlGat) {
      resolvedGat = urlGat.replace(/[^\d]/g, "") || urlGat;
      try {
        localStorage.setItem("soilpilot_selected_gat", resolvedGat);
      } catch (_) {}
    } else {
      try {
        const activeGlobal = customBoundaryService.getCustomBoundary();
        const stored = localStorage.getItem("soilpilot_selected_gat");
        if (activeGlobal?.gat_no) {
          resolvedGat = String(activeGlobal.gat_no).replace(/[^\d]/g, "") || String(activeGlobal.gat_no);
        } else if (stored) {
          resolvedGat = stored.replace(/[^\d]/g, "") || stored;
        } else if (field?.gat_no) {
          resolvedGat = String(field.gat_no).replace(/[^\d]/g, "") || String(field.gat_no);
        }
      } catch (_) {}
    }
    setSelectedGat(resolvedGat);
    setGatInput(resolvedGat);
  }, [urlGat, field?.gat_no]);

  // Listen to custom farm boundary updates across My Farm / Soil Map / Crop Suitability
  const refreshBoundaryFromSession = useCallback((gat: string) => {
    const found = customBoundaryService.getCustomBoundary(gat);
    if (found && Array.isArray(found.coordinates) && found.coordinates.length >= 3) {
      setCustomBoundary(found);
      setBoundaryMode("polygon");
    } else {
      setCustomBoundary(null);
      setBoundaryMode("gat");
    }
  }, []);

  useEffect(() => {
    if (!isMounted) return;
    refreshBoundaryFromSession(selectedGat);

    const onBoundaryUpdate = (ev: Event) => {
      const detail = (ev as CustomEvent).detail as CustomFarmBoundary | null;
      if (detail && detail.coordinates && detail.coordinates.length >= 3) {
        const cleanDetailGat = String(detail.gat_no || selectedGat).replace(/[^\d]/g, "") || selectedGat;
        if (cleanDetailGat !== selectedGat) {
          setSelectedGat(cleanDetailGat);
          setGatInput(cleanDetailGat);
        }
        setCustomBoundary(detail);
        setBoundaryMode("polygon");
      } else {
        refreshBoundaryFromSession(selectedGat);
      }
    };

    const onGatChanged = (ev: Event) => {
      const detail = (ev as CustomEvent).detail;
      const newGat = String(detail?.gat_no || detail || "").replace(/[^\d]/g, "");
      if (newGat && newGat !== selectedGat) {
        setSelectedGat(newGat);
        setGatInput(newGat);
        refreshBoundaryFromSession(newGat);
      }
    };

    window.addEventListener("soilpilot_farm_boundary_updated", onBoundaryUpdate);
    window.addEventListener("soilpilot_gat_changed", onGatChanged);
    return () => {
      window.removeEventListener("soilpilot_farm_boundary_updated", onBoundaryUpdate);
      window.removeEventListener("soilpilot_gat_changed", onGatChanged);
    };
  }, [isMounted, selectedGat, refreshBoundaryFromSession]);

  const activeGat = selectedGat;
  const isPolygonActive =
    boundaryMode === "polygon" &&
    customBoundary !== null &&
    Array.isArray(customBoundary.coordinates) &&
    customBoundary.coordinates.length >= 3;

  const activePolygon = isPolygonActive ? customBoundary!.coordinates : undefined;
  const activePlotName = isPolygonActive
    ? customBoundary!.plot_name || `Farm Polygon (Gat ${activeGat})`
    : undefined;

  const activeFieldId =
    field && String(field.gat_no) === String(activeGat)
      ? field.id
      : `demo-field-gat-${activeGat}`;

  const activeFarmerName =
    (isPolygonActive && customBoundary?.farmer_name) ||
    (selectedFarmer && String(selectedFarmer.gat_no) === String(activeGat) ? selectedFarmer.name : null);

  const loadReportData = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const [reportRes, latestMarketRes] = await Promise.all([
        reportService.getFieldReport(activeFieldId, {
          farmerName: activeFarmerName || undefined,
          polygon: activePolygon,
          plotName: activePlotName,
        }),
        marketService.getApmcLatest().catch(() => null),
      ]);
      setReport(reportRes);

      if (latestMarketRes && Array.isArray(latestMarketRes.records)) {
        const byCode: Record<string, any> = {};
        for (const rec of latestMarketRes.records) {
          const codeKey = String(rec.commodity_code || "").toLowerCase();
          if (codeKey && !byCode[codeKey]) {
            byCode[codeKey] = rec;
          }
        }
        setLiveMarketRecords(byCode);
        if (latestMarketRes.market_date) {
          setLiveMarketDate(latestMarketRes.market_date);
        }
      }
    } catch (err: any) {
      console.error("Failed to load reports page data:", err);
      setError(err?.message || "Failed to load report");
    } finally {
      setLoading(false);
    }
  }, [activeFieldId, activeFarmerName, activePolygon, activePlotName]);

  useEffect(() => {
    if (!authLoading && isMounted) {
      loadReportData();
    }
  }, [authLoading, isMounted, loadReportData]);

  // All 7 evaluated crops for Crop Suitability section
  const cropList = useMemo(() => report?.crop_suitability ?? [], [report]);

  // Fetch custom polygon plot images for ALL evaluated crops when custom polygon is active
  useEffect(() => {
    const createdUrls: string[] = [];
    if (!isPolygonActive || !activePolygon || cropList.length === 0) {
      setPolygonPlotUrls((prev) => (Object.keys(prev).length > 0 ? {} : prev));
      return;
    }

    const cleanGat = String(report?.field?.gat_no || activeGat).replace(/[^\d]/g, "") || "35";
    Promise.all(
      cropList.map(async (c) => {
        try {
          const res = await fetch(`/api/v1/crop-suitability/plot-image`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              gat_no: cleanGat,
              crop_code: c.crop_code,
              suitability_class: c.suitability_class,
              score: c.suitability_score,
              polygon: activePolygon,
            }),
          });
          if (res.ok) {
            const blob = await res.blob();
            if (blob.size > 400) {
              const objUrl = URL.createObjectURL(blob);
              createdUrls.push(objUrl);
              return [c.crop_code, objUrl] as const;
            }
          }
        } catch (_) {}
        return null;
      })
    ).then((pairs) => {
      const nextMap: Record<string, string> = {};
      for (const pair of pairs) {
        if (pair) nextMap[pair[0]] = pair[1];
      }
      setPolygonPlotUrls(nextMap);
    });

    return () => {
      for (const u of createdUrls) URL.revokeObjectURL(u);
    };
  }, [isPolygonActive, activePolygon, activeGat, report?.field?.gat_no, cropList]);

  const handleGatSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = gatInput.replace(/[^\d]/g, "").trim();
    if (!cleaned) return;
    setSelectedGat(cleaned);
    try {
      localStorage.setItem("soilpilot_selected_gat", cleaned);
    } catch (_) {}
    router.replace(`/reports?gat=${cleaned}`);
  };

  // Resolved metadata
  const isMr = locale === "mr";
  const rawFarmerName =
    activeFarmerName ||
    (String(activeGat) === "37" ? "Chandrakant Sitaram Saste" : null) ||
    report?.farmer?.name ||
    farmer?.name ||
    (isMr ? "शेतकरी" : "Farmer");
  const farmerName = translateFarmerName(rawFarmerName, isMr);
  const gatNo =
    report && String(report.field?.gat_no) === String(activeGat)
      ? report.field.gat_no
      : activeGat || field?.gat_no || "35";
  const cleanGatDigits = String(gatNo).replace(/[^\d]/g, "") || "35";

  const rawVillageName = report?.field?.village || location?.village || "Malegaon Kh.";
  const villageName = translateGeoName(rawVillageName, isMr);

  const areaHaNum =
    report?.field?.area != null
      ? Number(report.field.area)
      : isPolygonActive && customBoundary?.area_ha
        ? customBoundary.area_ha
        : field?.area != null
          ? Number(field.area)
          : 16.41;
  const areaAcresNum =
    report?.field?.area_acres != null
      ? Number(report.field.area_acres)
      : isPolygonActive && customBoundary?.area_acres
        ? customBoundary.area_acres
        : Number((areaHaNum * 2.47105).toFixed(2));

  const reportDate = getLiveDateStr(report?.report?.report_date);
  const marketPricing = report?.market_pricing;
  // Merge all report market items with freshest live Pune APMC prices from /api/v1/market/latest
  const allMarketItems = useMemo(() => {
    const baseItems = marketPricing?.items || [];
    return baseItems.map((item) => {
      const key = String(item.crop_code || "").toLowerCase();
      const liveRec = liveMarketRecords[key];
      if (!liveRec) return item;

      const liveObs = Number(liveRec.average_price ?? liveRec.modal_price ?? item.observed_price);
      const liveMin = Number(liveRec.minimum_price ?? liveRec.min_price ?? item.min_price);
      const liveMax = Number(liveRec.maximum_price ?? liveRec.max_price ?? item.max_price);

      return {
        ...item,
        observed_price: Number.isFinite(liveObs) && liveObs > 0 ? liveObs : item.observed_price,
        min_price: Number.isFinite(liveMin) && liveMin > 0 ? liveMin : item.min_price,
        max_price: Number.isFinite(liveMax) && liveMax > 0 ? liveMax : item.max_price,
        market_name: liveRec.market_name || item.market_name,
        market_date: liveRec.market_date || item.market_date,
      };
    });
  }, [marketPricing?.items, liveMarketRecords]);

  const handleDownloadDetailed = async () => {
    if (detailedDownloadState === "loading") return;
    try {
      setDetailedDownloadState("loading");
      await reportService.downloadDetailedReportPdf(
        activeFieldId,
        locale,
        rawFarmerName || selectedFarmer?.name || undefined,
        activePolygon,
        activePlotName,
        "all"
      );
      setDetailedDownloadState("success");
      setTimeout(() => setDetailedDownloadState("idle"), 3500);
    } catch (err) {
      console.error("Failed to download Final Report PDF:", err);
      setDetailedDownloadState("error");
      setTimeout(() => setDetailedDownloadState("idle"), 4000);
    }
  };

  return (
    <div className="max-w-5xl mx-auto space-y-4 pb-12">
      {/* ============================================================== */}
      {/* Top Action Bar (Print Hidden — Matches Soil Health Card Bar)   */}
      {/* ============================================================== */}
      <div className="bg-white p-3 sm:p-3.5 rounded-lg border border-stone-200 shadow-2xs flex flex-wrap items-center justify-between gap-3 print:hidden">
        <div className="flex items-center gap-3 flex-wrap">
          <Link
            href={`/my-farm?gat=${isMounted ? gatNo : "35"}`}
            suppressHydrationWarning
            className="text-xs font-bold text-[#214F3F] hover:text-[#1a3f33] flex items-center gap-1.5 transition-colors group"
          >
            <ArrowLeft className="w-4 h-4 transition-transform group-hover:-translate-x-0.5" />
            <span suppressHydrationWarning>
              {isMr ? `माझे शेत (गट ${isMounted ? gatNo : "35"})` : `My Farm (Gat ${isMounted ? gatNo : "35"})`}
            </span>
          </Link>

          <form onSubmit={handleGatSubmit} className="flex items-center gap-1.5">
            <label htmlFor="report-gat-input" className="text-[11px] font-bold text-stone-500">
              {isMr ? "गट क्र.:" : "Gat:"}
            </label>
            <input
              id="report-gat-input"
              type="text"
              value={gatInput}
              onChange={(e) => setGatInput(e.target.value)}
              className="w-16 px-2 py-1 text-xs font-mono font-bold border border-stone-300 rounded-md focus:outline-none focus:ring-1 focus:ring-[#214F3F]"
              placeholder="93"
            />
            <button
              type="submit"
              className="px-2.5 py-1 text-xs font-bold bg-stone-800 text-white rounded-md hover:bg-stone-900 transition-colors cursor-pointer"
            >
              {isMr ? "पहा" : "Go"}
            </button>
          </form>

          {customBoundary && (
            <div className="inline-flex items-center rounded-md border border-stone-200 bg-stone-50 p-0.5 text-[11px] font-bold">
              <button
                type="button"
                onClick={() => setBoundaryMode("polygon")}
                className={`px-2.5 py-1 rounded flex items-center gap-1 cursor-pointer transition-colors ${
                  boundaryMode === "polygon"
                    ? "bg-[#214F3F] text-white shadow-2xs"
                    : "text-stone-600 hover:text-stone-900"
                }`}
              >
                <Layers className="w-3 h-3" />
                <span>
                  {isMr
                    ? `शेत पॉलीगॉन (${customBoundary.area_acres.toFixed(2)} Ac)`
                    : `Farm Polygon (${customBoundary.area_acres.toFixed(2)} Ac)`}
                </span>
              </button>
              <button
                type="button"
                onClick={() => setBoundaryMode("gat")}
                className={`px-2.5 py-1 rounded flex items-center gap-1 cursor-pointer transition-colors ${
                  boundaryMode === "gat"
                    ? "bg-[#214F3F] text-white shadow-2xs"
                    : "text-stone-600 hover:text-stone-900"
                }`}
              >
                <MapPin className="w-3 h-3" />
                <span>{isMr ? `पूर्ण गट ${gatNo}` : `Full Gat ${gatNo}`}</span>
              </button>
            </div>
          )}
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <span
            suppressHydrationWarning
            className="inline-flex items-center gap-1.5 px-3 py-1 bg-[#EAF3ED] text-[#214F3F] border border-[#214F3F]/30 rounded-md text-xs font-bold shadow-2xs"
          >
            <span className="w-2 h-2 rounded-full bg-[#2A7C13] animate-pulse" />
            <span suppressHydrationWarning>
              {villageName} &bull; {isMr ? "गट क्र." : "Gat No."} {isMounted ? gatNo : "35"} ({areaAcresNum.toFixed(2)} {isMr ? "एकर" : "Ac"})
            </span>
          </span>

          <button
            type="button"
            onClick={handleDownloadDetailed}
            disabled={detailedDownloadState === "loading"}
            className={`flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-bold rounded-md transition-colors shadow-2xs cursor-pointer ${
              detailedDownloadState === "loading"
                ? "bg-stone-200 text-stone-500 cursor-not-allowed"
                : detailedDownloadState === "success"
                  ? "bg-emerald-600 text-white"
                  : detailedDownloadState === "error"
                    ? "bg-rose-600 text-white"
                    : "bg-[#214F3F] hover:bg-[#1a3f33] text-white"
            }`}
          >
            {detailedDownloadState === "loading" ? (
              <RefreshCw className="w-3.5 h-3.5 animate-spin" />
            ) : detailedDownloadState === "success" ? (
              <CheckCircle2 className="w-3.5 h-3.5" />
            ) : detailedDownloadState === "error" ? (
              <AlertCircle className="w-3.5 h-3.5" />
            ) : (
              <Download className="w-3.5 h-3.5" />
            )}
            <span>
              {detailedDownloadState === "loading"
                ? isMr
                  ? "तयार होत आहे..."
                  : "Generating PDF..."
                : detailedDownloadState === "success"
                  ? isMr
                    ? "डाऊनलोड झाले"
                    : "PDF Downloaded"
                  : detailedDownloadState === "error"
                    ? isMr
                      ? "त्रुटी आली"
                      : "Download Failed"
                    : isMr
                      ? "अंतिम अहवाल PDF डाऊनलोड करा"
                      : "Download Final Report PDF"}
            </span>
          </button>

          <button
            type="button"
            onClick={() => window.print()}
            className="p-1.5 text-stone-700 hover:text-stone-900 hover:bg-stone-100 rounded-md transition-colors border border-stone-200 cursor-pointer"
            title={isMr ? "अहवाल प्रिंट करा" : "Print Report"}
          >
            <Printer className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Loading skeleton */}
      {loading && (
        <div className="max-w-[850px] mx-auto space-y-4 py-6 animate-pulse">
          <div className="h-14 bg-stone-200 rounded-lg w-full" />
          <div className="h-36 bg-stone-100 rounded-lg w-full" />
          <div className="h-72 bg-stone-100 rounded-lg w-full" />
        </div>
      )}

      {/* Error state */}
      {!loading && error && (
        <div className="max-w-xl mx-auto my-12 p-8 bg-white rounded-2xl border border-stone-200 shadow-sm text-center space-y-3">
          <AlertCircle className="w-8 h-8 text-rose-500 mx-auto" />
          <p className="text-sm font-bold text-stone-900">
            {isMr ? "अहवाल उपलब्ध करण्यात अडचण आली." : "We couldn't generate your report right now."}
          </p>
          <p className="text-xs text-stone-500">{error}</p>
          <button
            type="button"
            onClick={loadReportData}
            className="inline-flex items-center gap-1.5 px-4 py-2 bg-[#214F3F] text-white text-xs font-bold rounded-lg hover:bg-[#1a3f33] transition-colors shadow-xs"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>{isMr ? "पुन्हा प्रयत्न करा" : "Try Again"}</span>
          </button>
        </div>
      )}

      {/* ============================================================== */}
      {/* Final Report Document (Exact Soil Health Card Design Structure)*/}
      {/* Contains ONLY: 1. Soil Health Card, 2. Crop Suitability (All), */}
      {/*                3. Market Pricing (All Live Prices)             */}
      {/* ============================================================== */}
      {!loading && !error && report && (
        <div className="w-full overflow-x-auto pb-8 print:p-0 print:overflow-visible">
          <div className="relative soil-report-page max-w-[850px] min-w-[760px] mx-auto bg-white p-6 sm:p-7 shadow-sm border border-[#d1d5db] text-stone-900 print:shadow-none print:border-none print:p-0 print:m-0 print:max-w-none print:min-w-0">
            {/* Shared Soil Health Card Organization & Title Header */}
            <SoilReportHeader
              isDemo={report.is_demo}
              title={
                isMr
                  ? "मृदा आरोग्य, पीक अनुकूलता व बाजारभाव अहवाल"
                  : "SOIL HEALTH, CROP SUITABILITY & MARKET REPORT"
              }
            />

            {/* Shared Soil Health Card Farmer, Gat/Polygon & Map Table */}
            <FarmerSampleInfoTable
              farmer={{
                id: report.farmer?.id || 1,
                name: farmerName,
                code: report.farmer?.code || `FARMER-${cleanGatDigits}`,
              }}
              field={report.field}
              report={report.report}
              boundaryMode={boundaryMode}
            />

            {/* ======================================================== */}
            {/* 1. SOIL HEALTH CARD                                      */}
            {/* ======================================================== */}
            <div className="mb-4 print:mb-3">
              <h3 className="text-xs sm:text-[13px] font-black text-[#214F3F] uppercase tracking-wide mb-1.5">
                {isMr ? "१. मृदा आरोग्य पत्रिका (Soil Health Card)" : "1. SOIL HEALTH CARD"}
              </h3>
              <SoilParameterTable
                parameters={report.parameters}
                startIndex={0}
                showTitle={true}
                showNote={true}
              />
            </div>

            {/* ======================================================== */}
            {/* 2. CROP SUITABILITY (ALL CROPS)                          */}
            {/* ======================================================== */}
            <div className="mb-4 print:mb-3">
              <div className="flex items-center justify-between mb-1.5">
                <h3 className="text-xs sm:text-[13px] font-black text-[#214F3F] uppercase tracking-wide">
                  {isMr ? "२. पीक अनुकूलता (सर्व पिके)" : "2. CROP SUITABILITY"}
                </h3>
                <Link
                  href={`/field-suitability?gat=${cleanGatDigits}`}
                  className="text-[11px] font-bold text-[#214F3F] hover:underline print:hidden"
                >
                  {isMr ? "थेट पीक अनुकूलता नकाशा →" : "Live Suitability Map →"}
                </Link>
              </div>

              <div className="overflow-x-auto border border-[#cbd5e1] bg-white">
                <table className="w-full text-left text-xs border-collapse">
                  <thead className="bg-[#214F3F] text-white uppercase text-[10.5px] print:text-[9px] tracking-wider font-sans font-bold">
                    <tr>
                      <th className="py-1.5 px-2 border-r border-[#2d6a4f] w-24 text-center">
                        {isMr ? "शेत नकाशा" : "PLOT MAP"}
                      </th>
                      <th className="py-1.5 px-2.5 border-r border-[#2d6a4f]">
                        {isMr ? "पीक" : "CROP NAME"}
                      </th>
                      <th className="py-1.5 px-2 border-r border-[#2d6a4f] text-center">
                        {isMr ? "अनुकूलता वर्ग" : "SUITABILITY CLASS"}
                      </th>
                      <th className="py-1.5 px-2 text-center w-20">
                        {isMr ? "गुण" : "SCORE"}
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#cbd5e1] font-sans">
                    {cropList.map((c) => {
                      const sClass = String(c.suitability_class || "S1").toUpperCase();
                      const fallbackImg = `/api/v1/crop-suitability/plot-image?gat_no=${cleanGatDigits}&crop_code=${encodeURIComponent(c.crop_code)}&suitability_class=${encodeURIComponent(sClass)}&score=${c.suitability_score}`;
                      const imgSrc =
                        isPolygonActive && polygonPlotUrls[c.crop_code]
                          ? polygonPlotUrls[c.crop_code]
                          : fallbackImg;

                      const clsColor =
                        sClass === "S1"
                          ? "text-[#15803d]"
                          : sClass === "S2"
                            ? "text-[#b45309]"
                            : sClass === "S3"
                              ? "text-[#c2410c]"
                              : "text-[#dc2626]";

                      return (
                        <tr key={c.crop_code} className="bg-white hover:bg-stone-50/60 print:break-inside-avoid">
                          <td className="py-1.5 px-2 border-r border-[#cbd5e1] text-center">
                            <Link href={`/field-suitability?gat=${cleanGatDigits}&crop=${c.crop_code}`}>
                              <img
                                src={imgSrc}
                                alt={`${c.crop_name} Plot Map`}
                                className="w-20 h-12 object-cover rounded border border-[#cbd5e1] mx-auto"
                              />
                            </Link>
                          </td>
                          <td className="py-1.5 px-2.5 border-r border-[#cbd5e1] font-bold text-stone-900 text-[11px]">
                            {isMr ? c.crop_name_mr || c.crop_name : c.crop_name}
                          </td>
                          <td className={`py-1.5 px-2 border-r border-[#cbd5e1] text-center font-bold text-[11px] ${clsColor}`}>
                            {isMr ? c.class_label_mr || c.class_label_en : c.class_label_en}
                          </td>
                          <td className="py-1.5 px-2 text-center font-mono font-bold text-stone-950 text-[11px]">
                            {Number(c.suitability_score).toFixed(1)}%
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>

            {/* ======================================================== */}
            {/* 3. MARKET PRICING (ALL LIVE APMC PRICES)                 */}
            {/* ======================================================== */}
            <div className="mb-3 print:mb-2">
              <div className="flex flex-wrap items-baseline justify-between gap-2 mb-1.5">
                <h3 className="text-xs sm:text-[13px] font-black text-[#214F3F] uppercase tracking-wide">
                  {isMr ? "३. बाजारभाव व उत्पन्न विश्लेषण (थेट एपीएमसी दर)" : "3. MARKET PRICING"}
                </h3>
                <span className="text-[10.5px] text-stone-600 font-medium">
                  {isMr
                    ? `${marketPricing?.reference_market_mr || "पुणे एपीएमसी (गुलटेकडी)"} • थेट दिनांक: ${liveMarketDate || marketPricing?.market_date || reportDate} • क्षेत्रफळ: ${areaAcresNum.toFixed(2)} एकर`
                    : `${marketPricing?.reference_market || "Pune APMC (Gultekdi)"} • Live Date: ${liveMarketDate || marketPricing?.market_date || reportDate} • Area: ${areaAcresNum.toFixed(2)} Acres`}
                </span>
              </div>

              <div className="overflow-x-auto border border-[#cbd5e1] bg-white">
                <table className="w-full text-left text-xs border-collapse">
                  <thead className="bg-[#214F3F] text-white uppercase text-[10.5px] print:text-[9px] tracking-wider font-sans font-bold">
                    <tr>
                      <th className="py-1.5 px-2.5 border-r border-[#2d6a4f]">
                        {isMr ? "पीक" : "CROP"}
                      </th>
                      <th className="py-1.5 px-2 border-r border-[#2d6a4f] text-center">
                        {isMr ? "प्रत्यक्ष बाजारभाव" : "OBSERVED MANDI PRICE"}
                      </th>
                      <th className="py-1.5 px-2 border-r border-[#2d6a4f] text-center">
                        {isMr ? "अपेक्षित उत्पादन / एकर" : "EXP. YIELD / ACRE"}
                      </th>
                      <th className="py-1.5 px-2.5 border-r border-[#2d6a4f]">
                        {isMr ? "लागवड खर्च / एकर" : "CULTIVATION COST / ACRE"}
                      </th>
                      <th className="py-1.5 px-2 border-r border-[#2d6a4f] text-center">
                        {isMr ? "निव्वळ नफा / एकर" : "EST. NET RETURN / ACRE"}
                      </th>
                      <th className="py-1.5 px-2 text-center">
                        {isMr
                          ? `एकूण क्षेत्र (${areaAcresNum.toFixed(2)} Ac)`
                          : `TOTAL PARCEL (${areaAcresNum.toFixed(2)} Ac)`}
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#cbd5e1] font-sans">
                    {allMarketItems.map((m) => {
                      const pos = m.net_return_per_ac >= 0;
                      return (
                        <tr key={m.crop_code} className="bg-white hover:bg-stone-50/60 print:break-inside-avoid">
                          <td className="py-1.5 px-2.5 border-r border-[#cbd5e1] font-bold text-stone-900 text-[11px]">
                            {isMr ? m.crop_name_mr || m.crop_name || m.crop_name_en : m.crop_name_en || m.crop_name}
                          </td>
                          <td className="py-1.5 px-2 border-r border-[#cbd5e1] text-center text-stone-900 text-[11px]">
                            <div className="font-bold">
                              {formatINR(m.observed_price)} / {isMr ? m.price_unit_mr || m.price_unit : m.price_unit}
                            </div>
                            <div className="text-[10px] text-stone-600">
                              ₹{Math.round(m.min_price).toLocaleString("en-IN")} – ₹{Math.round(m.max_price).toLocaleString("en-IN")}
                            </div>
                          </td>
                          <td className="py-1.5 px-2 border-r border-[#cbd5e1] text-center font-medium text-stone-900 text-[11px]">
                            {typeof m.expected_yield_per_ac === "number"
                              ? `${m.expected_yield_per_ac.toFixed(1)} ${m.yield_unit || "Tonne"}s`
                              : isMr
                                ? m.expected_yield_per_ac_mr || m.expected_yield_per_ac
                                : m.expected_yield_per_ac}
                          </td>
                          <td className="py-1.5 px-2.5 border-r border-[#cbd5e1] text-[11px] font-mono text-stone-900">
                            <div>
                              A2+FL: <b>{formatINR(m.cost_a2fl_per_ac)}</b>
                            </div>
                            <div className="text-stone-600">C2: {formatINR(m.cost_c2_per_ac)}</div>
                          </td>
                          <td
                            className={`py-1.5 px-2 border-r border-[#cbd5e1] text-center font-bold text-[11px] ${
                              pos ? "text-[#15803d]" : "text-[#dc2626]"
                            }`}
                          >
                            {formatINR(m.net_return_per_ac, true)} / Ac
                          </td>
                          <td
                            className={`py-1.5 px-2 text-center font-bold text-[11px] ${
                              pos ? "text-[#15803d]" : "text-[#dc2626]"
                            }`}
                          >
                            {formatINR(m.parcel_net_return, true)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Shared Soil Health Card Official Footer */}
            <SoilReportFooter
              isDemo={report.is_demo}
              reportDate={report.report?.report_date}
              reportNo={report.report?.report_no}
              observations={report.observations || report.report?.observations}
            />
          </div>
        </div>
      )}
    </div>
  );
}

export default function ReportsPage() {
  return (
    <ProtectedRoute>
      <Suspense
        fallback={
          <div className="max-w-5xl mx-auto py-16 px-4 text-center">
            <div className="inline-block w-8 h-8 border-3 border-[#214F3F] border-t-transparent rounded-full animate-spin" />
            <p className="mt-2.5 text-xs font-bold text-stone-600">
              Loading Final Report...
            </p>
          </div>
        }
      >
        <ReportsContent />
      </Suspense>
    </ProtectedRoute>
  );
}
