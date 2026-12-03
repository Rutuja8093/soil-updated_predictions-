"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
import { useAuth } from "@/context/AuthContext";
import { useSelectedFarmer } from "@/context/FarmerContext";
import { useI18n } from "@/i18n/useI18n";
import {
  Droplets,
  LayoutDashboard,
  ChevronRight,
  ArrowDownUp,
  CloudRain,
  AlertTriangle,
  Download,
} from "lucide-react";

interface MonthlyForecast {
  month: string;
  season: string;
  normal_depth_m: number | null;
  normal_depth_ft: number | null;
  drought_depth_m: number | null;
  surplus_depth_m: number | null;
  status: string;
}

interface GatGroundwaterDetail {
  polygon_id: string;
  display_label: string;
  gat_no: string;
  centroid_lat: number | null;
  centroid_lon: number | null;
  dem_elevation_m_amsl: number | null;
  twi: number | null;
  slope_deg: number | null;
  rainfall_2026_mm: number | null;
  current: {
    nov_2026_depth_m: number | null;
    nov_2026_depth_ft: number | null;
    dec_2026_depth_m: number | null;
    dec_2026_depth_ft: number | null;
    status_dec_2026: string;
    water_table_elevation_dec26_m_amsl: number | null;
    water_table_elevation_nov26_m_amsl: number | null;
  };
  forecasts: {
    lgbm_may_2027_m: number | null;
    lgbm_may_2027_ft: number | null;
    lgbm_nov_2027_m: number | null;
    lgbm_nov_2027_ft: number | null;
    phase4b_may_2027_m: number | null;
    historical_may_m: number | null;
    water_table_elevation_may27_m_amsl: number | null;
  };
  calculations: {
    seasonal_drop_m: number | null;
    seasonal_drop_ft: number | null;
    dec_to_may_drawdown_m: number | null;
    water_status: string;
    status_color: string;
    pi_95_lower_m: number | null;
    pi_95_upper_m: number | null;
    pi_95_half_width_m: number | null;
    distance_to_core_station_km: number | null;
    distance_to_nearest_cluster_km: number | null;
    spatial_reliability: string;
    extrapolation_warning: string;
  };
  soil_context: {
    texture: string;
    ph: number | null;
    soc_pct: number | null;
    nitrogen_kg_ha: number | null;
    phosphorus_kg_ha: number | null;
    potassium_kg_ha: number | null;
    ec_ds_m: number | null;
  };
  monthly_2027: MonthlyForecast[];
}

const statusBadgeClass = (status: string) => {
  const s = (status || "").toLowerCase();
  if (s.includes("good") || s.includes("abundant") || s.includes("normal")) {
    return "bg-emerald-50 text-emerald-800 border-emerald-200";
  }
  if (s.includes("moderate")) {
    return "bg-amber-50 text-amber-800 border-amber-200";
  }
  if (s.includes("stress") || s.includes("critical") || s.includes("deep")) {
    return "bg-rose-50 text-rose-800 border-rose-200";
  }
  return "bg-sky-50 text-sky-800 border-sky-200";
};

const fmt = (v: number | null | undefined, digits = 2) =>
  v === null || v === undefined ? "—" : Number(v).toFixed(digits);

const GatGroundwaterMap = dynamic(
  () => import("./GatGroundwaterMap").then((m) => m.GatGroundwaterMap),
  {
    ssr: false,
    loading: () => (
      <div className="bg-white rounded-2xl border border-[#E6E9E5] p-8 text-center text-xs font-semibold text-[#4A6B67]">
        Loading Gat Groundwater Map...
      </div>
    ),
  }
);

export const GroundwaterDepthView: React.FC = () => {
  const { field, farmer, location } = useAuth();
  const { selectedFarmer } = useSelectedFarmer();
  const { language } = useI18n();
  const isMr = language === "mr";

  const loggedInGat = String(selectedFarmer?.gat_no || field?.gat_no || "35");
  const farmerName = farmer?.name || selectedFarmer?.name;
  const activeVillage = location?.village || "Malegaon Khurd";

  const [selectedKey, setSelectedKey] = useState<string>(loggedInGat);
  const [gatDetail, setGatDetail] = useState<GatGroundwaterDetail | null>(null);
  const [variants, setVariants] = useState<GatGroundwaterDetail[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setSelectedKey(loggedInGat);
  }, [loggedInGat]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    fetch(`/api/v1/groundwater/gat/${encodeURIComponent(selectedKey)}`)
      .then((res) => {
        if (!res.ok) throw new Error(`No groundwater record for Gat ${selectedKey}`);
        return res.json();
      })
      .then((data) => {
        if (!active) return;
        setGatDetail(data.primary);
        setVariants(data.variants || [data.primary]);
      })
      .catch((err) => {
        if (active) setError(err.message || "Failed to load Gat groundwater data");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedKey]);

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Breadcrumb */}
      <nav className="flex items-center gap-2 text-xs font-semibold text-text-muted">
        <Link
          href="/dashboard"
          className="flex items-center gap-1.5 hover:text-soil-primary transition-colors"
        >
          <LayoutDashboard className="w-3.5 h-3.5 text-soil-primary" />
          <span>{isMr ? "डॅशबोर्ड" : "Dashboard"}</span>
        </Link>
        <ChevronRight className="w-3.5 h-3.5 text-surface-borderStrong" />
        <span className="text-text-main font-bold">
          {isMr ? "भूजल पातळी व अंदाज" : "Groundwater Depth & Hydrological Forecasts"}
        </span>
      </nav>

      {/* Logged-in Gat Header */}
      <div className="bg-white rounded-2xl border border-[#E6E9E5] p-5 shadow-2xs flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-start gap-3.5">
          <div className="w-11 h-11 rounded-2xl bg-[#0B4D2B] text-white flex items-center justify-center shrink-0 shadow-xs">
            <Droplets className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-lg sm:text-xl font-extrabold text-[#0B4D2B] tracking-tight">
              {isMr
                ? `गट क्र. ${loggedInGat} — भूजल पातळी विश्लेषण`
                : `Gat ${loggedInGat} — Groundwater Depth & Calculations`}
            </h1>
            <p className="text-xs text-[#4A6B67] mt-0.5">
              {farmerName ? `${farmerName} • ` : ""}
              {activeVillage} •{" "}
              {isMr
                ? "LightGBM (२०१४–२०२६ CGWB + GSDA + टेलिमेट्री) व जलशास्त्रीय गणना"
                : "LightGBM (2014–2026 CGWB + GSDA + Telemetry), DEM water-table elevation & drawdown"}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 self-start sm:self-auto shrink-0">
          <a
            href={`/api/v1/groundwater/gat/${encodeURIComponent(gatDetail?.polygon_id || loggedInGat)}/pdf`}
            download
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#176B38] hover:bg-[#0B4D2B] text-white text-xs font-bold shadow-2xs transition-colors"
          >
            <Download className="w-3.5 h-3.5" />
            <span>{isMr ? "PDF अहवाल" : "Download PDF"}</span>
          </a>
          <span className="px-3.5 py-1.5 rounded-xl bg-[#0B4D2B] text-white text-xs font-extrabold">
            {isMr ? `गट क्र. ${loggedInGat}` : `Gat No. ${loggedInGat}`}
          </span>
        </div>
      </div>

      {error && (
        <div className="bg-rose-50 border border-rose-200 rounded-2xl p-4 text-xs text-rose-800 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Selected Gat Details & Calculations */}
      {loading && !gatDetail ? (
        <div className="bg-white rounded-2xl border border-[#E6E9E5] p-10 text-center text-xs font-semibold text-[#4A6B67]">
          Loading groundwater depth &amp; hydrological calculations for Gat {loggedInGat}...
        </div>
      ) : (
        gatDetail && (
          <>
            {variants.length > 1 && (
              <div className="bg-sky-50 border border-sky-200 rounded-xl p-3 flex flex-wrap items-center gap-2 text-xs text-sky-900">
                <span className="font-bold">
                  {isMr ? "या गट क्रमांकाचे भाग:" : `Sub-parcels for Gat ${gatDetail.gat_no}:`}
                </span>
                {variants.map((v) => (
                  <button
                    key={v.polygon_id}
                    type="button"
                    onClick={() => setSelectedKey(v.polygon_id)}
                    className={`px-2.5 py-1 rounded-lg font-bold border cursor-pointer ${
                      v.polygon_id === gatDetail.polygon_id
                        ? "bg-[#0B4D2B] text-white border-[#0B4D2B]"
                        : "bg-white text-[#0B4D2B] border-sky-200 hover:bg-sky-100"
                    }`}
                  >
                    {v.display_label} ({v.polygon_id})
                  </button>
                ))}
              </div>
            )}

            {/* Primary KPI Cards */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div className="bg-white rounded-2xl border border-[#E6E9E5] p-4 shadow-2xs">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-[#4A6B67]">
                    {isMr ? "सध्याची खोली (डिसें २०२६)" : "Current Depth (Dec 2026)"}
                  </span>
                  <Droplets className="w-4 h-4 text-sky-600" />
                </div>
                <p className="text-2xl font-extrabold text-[#0B4D2B] mt-2">
                  {fmt(gatDetail.current.dec_2026_depth_m)} m
                  <span className="text-sm font-semibold text-[#4A6B67] ml-1.5">
                    ({fmt(gatDetail.current.dec_2026_depth_ft, 1)} ft)
                  </span>
                </p>
                <span
                  className={`inline-block mt-2 px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${statusBadgeClass(
                    gatDetail.current.status_dec_2026
                  )}`}
                >
                  {gatDetail.current.status_dec_2026}
                </span>
              </div>

              <div className="bg-white rounded-2xl border border-[#E6E9E5] p-4 shadow-2xs">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-[#4A6B67]">
                    {isMr ? "मे २०२७ अंदाज (उन्हाळा)" : "Peak Summer (May 2027)"}
                  </span>
                  <CloudRain className="w-4 h-4 text-amber-600" />
                </div>
                <p className="text-2xl font-extrabold text-amber-700 mt-2">
                  {fmt(gatDetail.forecasts.lgbm_may_2027_m)} m
                  <span className="text-sm font-semibold text-[#4A6B67] ml-1.5">
                    ({fmt(gatDetail.forecasts.lgbm_may_2027_ft, 1)} ft)
                  </span>
                </p>
                <p className="text-[11px] text-[#4A6B67] mt-2">
                  {isMr ? "नोव्हेंबर २०२७ पुनर्भरण:" : "Nov 2027 Post-Monsoon:"}{" "}
                  <strong className="text-[#0B4D2B]">
                    {fmt(gatDetail.forecasts.lgbm_nov_2027_m)} m
                  </strong>{" "}
                  ({fmt(gatDetail.forecasts.lgbm_nov_2027_ft, 1)} ft)
                </p>
              </div>

              <div className="bg-white rounded-2xl border border-[#E6E9E5] p-4 shadow-2xs">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-[#4A6B67]">
                    {isMr ? "हंगामी भूजल घट" : "Seasonal Drawdown"}
                  </span>
                  <ArrowDownUp className="w-4 h-4 text-rose-600" />
                </div>
                <p className="text-2xl font-extrabold text-rose-700 mt-2">
                  +{fmt(gatDetail.calculations.seasonal_drop_m)} m
                  <span className="text-sm font-semibold text-[#4A6B67] ml-1.5">
                    ({fmt(gatDetail.calculations.seasonal_drop_ft, 1)} ft)
                  </span>
                </p>
                <p className="text-[11px] text-[#4A6B67] mt-2">
                  {isMr ? "डिसें २०२६ → मे २०२७ घट:" : "Dec 2026 → May 2027:"}{" "}
                  <strong className="text-[#0B4D2B]">
                    +{fmt(gatDetail.calculations.dec_to_may_drawdown_m)} m
                  </strong>
                </p>
              </div>
            </div>

            {/* Logged-in Gat Map with Water-Related Predicted Values */}
            <GatGroundwaterMap
              gatNo={gatDetail.gat_no}
              displayLabel={gatDetail.display_label}
              centroidLat={gatDetail.centroid_lat}
              centroidLon={gatDetail.centroid_lon}
              demElevationM={gatDetail.dem_elevation_m_amsl}
              twi={gatDetail.twi}
              slopeDeg={gatDetail.slope_deg}
              rainfall2026Mm={gatDetail.rainfall_2026_mm}
              dec2026DepthM={gatDetail.current.dec_2026_depth_m}
              dec2026DepthFt={gatDetail.current.dec_2026_depth_ft}
              nov2026DepthM={gatDetail.current.nov_2026_depth_m}
              nov2026DepthFt={gatDetail.current.nov_2026_depth_ft}
              may2027DepthM={gatDetail.forecasts.lgbm_may_2027_m}
              may2027DepthFt={gatDetail.forecasts.lgbm_may_2027_ft}
              nov2027DepthM={gatDetail.forecasts.lgbm_nov_2027_m}
              nov2027DepthFt={gatDetail.forecasts.lgbm_nov_2027_ft}
              seasonalDropM={gatDetail.calculations.seasonal_drop_m}
              seasonalDropFt={gatDetail.calculations.seasonal_drop_ft}
              waterElevDec26M={gatDetail.current.water_table_elevation_dec26_m_amsl}
              waterElevMay27M={gatDetail.forecasts.water_table_elevation_may27_m_amsl}
              pi95LowerM={gatDetail.calculations.pi_95_lower_m}
              pi95UpperM={gatDetail.calculations.pi_95_upper_m}
              statusDec2026={gatDetail.current.status_dec_2026}
              waterStatus={gatDetail.calculations.water_status}
              statusColor={gatDetail.calculations.status_color}
              isMr={isMr}
            />

            {/* 12-Month 2027 Depth Hydrograph + Scenario Table */}
            {gatDetail.monthly_2027.length > 0 && (() => {
              const rows = gatDetail.monthly_2027;
              const allVals = rows.flatMap((r) => [
                r.normal_depth_m ?? 0,
                r.drought_depth_m ?? 0,
                r.surplus_depth_m ?? 0,
              ]);
              const maxD = Math.max(10, Math.ceil(Math.max(...allVals) + 1));
              const w = 720;
              const h = 210;
              const padL = 44;
              const padR = 20;
              const padT = 18;
              const padB = 30;
              const xAt = (i: number) =>
                padL + (i / Math.max(1, rows.length - 1)) * (w - padL - padR);
              const yAt = (d: number) =>
                padT + (Math.min(maxD, Math.max(0, d)) / maxD) * (h - padT - padB);

              const buildPath = (key: "normal_depth_m" | "drought_depth_m" | "surplus_depth_m") =>
                rows
                  .map((r, i) => `${i === 0 ? "M" : "L"}${xAt(i).toFixed(1)},${yAt(r[key] ?? 0).toFixed(1)}`)
                  .join(" ");

              return (
                <div className="bg-white rounded-2xl border border-[#E6E9E5] p-5 shadow-2xs space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h2 className="text-sm font-extrabold text-[#0B4D2B]">
                      {isMr
                        ? `${gatDetail.display_label} — २०२७ मासिक भूजल खोली आलेख व तक्ता`
                        : `${gatDetail.display_label} — 2027 Monthly Depth Hydrograph & Scenarios`}
                    </h2>
                    <div className="flex items-center gap-3 text-[11px] font-bold">
                      <span className="inline-flex items-center gap-1.5 text-[#0284c7]">
                        <span className="w-3 h-0.5 bg-[#0284c7] inline-block" /> Normal
                      </span>
                      <span className="inline-flex items-center gap-1.5 text-rose-600">
                        <span className="w-3 h-0.5 bg-rose-600 inline-block" /> Drought
                      </span>
                      <span className="inline-flex items-center gap-1.5 text-emerald-600">
                        <span className="w-3 h-0.5 bg-emerald-600 inline-block" /> Surplus
                      </span>
                    </div>
                  </div>

                  {/* Inverted-Y Depth Hydrograph (0 m Ground Surface at top, deeper underground below) */}
                  <div className="w-full overflow-x-auto border border-[#E6E9E5] rounded-xl bg-[#F8FAF9] p-3">
                    <svg viewBox={`0 0 ${w} ${h}`} className="w-full min-w-[540px] h-48">
                      {/* Subsurface tint below 0 m ground level */}
                      <rect
                        x={padL}
                        y={yAt(0)}
                        width={w - padL - padR}
                        height={yAt(maxD) - yAt(0)}
                        fill="#fef3c7"
                        fillOpacity="0.22"
                      />
                      {[0, 2, 4, 6, 8, 10, 12]
                        .filter((d) => d <= maxD)
                        .map((d) => {
                          const y = yAt(d);
                          const isGround = d === 0;
                          return (
                            <g key={d}>
                              <line
                                x1={padL}
                                y1={y}
                                x2={w - padR}
                                y2={y}
                                stroke={isGround ? "#16a34a" : "#e2e8f0"}
                                strokeWidth={isGround ? "2" : "1"}
                              />
                              <text
                                x={padL - 8}
                                y={y + 3.5}
                                fontSize="10"
                                textAnchor="end"
                                fill={isGround ? "#15803d" : "#64748b"}
                                fontWeight={isGround ? "700" : "400"}
                              >
                                {isGround ? "0m (GL)" : `${d}m`}
                              </text>
                            </g>
                          );
                        })}

                      <path d={buildPath("drought_depth_m")} fill="none" stroke="#e11d48" strokeWidth="2" strokeDasharray="4 3" />
                      <path d={buildPath("surplus_depth_m")} fill="none" stroke="#16a34a" strokeWidth="2" strokeDasharray="4 3" />
                      <path d={buildPath("normal_depth_m")} fill="none" stroke="#0284c7" strokeWidth="2.8" />

                      {rows.map((r, i) => {
                        const x = xAt(i);
                        const y = yAt(r.normal_depth_m ?? 0);
                        return (
                          <g key={r.month}>
                            <circle cx={x} cy={y} r="3.5" fill="#0284c7" stroke="#ffffff" strokeWidth="1.5" />
                            <text x={x} y={h - 8} fontSize="9.5" textAnchor="middle" fill="#475569" fontWeight="600">
                              {r.month.split(" ")[0]}
                            </text>
                          </g>
                        );
                      })}
                    </svg>
                  </div>

                  <div className="overflow-x-auto border border-[#E6E9E5] rounded-xl">
                    <table className="w-full text-left text-xs border-collapse">
                      <thead className="bg-[#214F3F] text-white uppercase text-[10.5px]">
                        <tr>
                          <th className="py-2 px-3">Month</th>
                          <th className="py-2 px-3">Season</th>
                          <th className="py-2 px-3 text-center">Normal (m / ft)</th>
                          <th className="py-2 px-3 text-center">Drought (m)</th>
                          <th className="py-2 px-3 text-center">Surplus (m)</th>
                          <th className="py-2 px-3 text-center">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-stone-100">
                        {rows.map((row) => (
                          <tr key={row.month} className="hover:bg-stone-50">
                            <td className="py-2 px-3 font-bold text-[#0B4D2B]">{row.month}</td>
                            <td className="py-2 px-3 text-[#4A6B67]">{row.season}</td>
                            <td className="py-2 px-3 text-center font-mono font-bold text-[#0B4D2B]">
                              {fmt(row.normal_depth_m)} m ({fmt(row.normal_depth_ft, 1)} ft)
                            </td>
                            <td className="py-2 px-3 text-center font-mono text-rose-700">
                              {fmt(row.drought_depth_m)} m
                            </td>
                            <td className="py-2 px-3 text-center font-mono text-emerald-700">
                              {fmt(row.surplus_depth_m)} m
                            </td>
                            <td className="py-2 px-3 text-center">
                              <span
                                className={`px-2 py-0.5 rounded-full text-[10.5px] font-bold border ${statusBadgeClass(
                                  row.status
                                )}`}
                              >
                                {row.status}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              );
            })()}
          </>
        )
      )}
    </div>
  );
};
