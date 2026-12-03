"use client";

import React, { useEffect, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { Globe, Layers, Box, Map as MapIcon } from "lucide-react";
import { Malegaon3DSurfaceView } from "./Malegaon3DSurfaceView";

interface GatGroundwaterMapProps {
  gatNo: string;
  displayLabel: string;
  centroidLat: number | null;
  centroidLon: number | null;
  demElevationM: number | null;
  twi: number | null;
  slopeDeg: number | null;
  rainfall2026Mm: number | null;
  dec2026DepthM: number | null;
  dec2026DepthFt: number | null;
  nov2026DepthM: number | null;
  nov2026DepthFt: number | null;
  may2027DepthM: number | null;
  may2027DepthFt: number | null;
  nov2027DepthM: number | null;
  nov2027DepthFt: number | null;
  seasonalDropM: number | null;
  seasonalDropFt: number | null;
  waterElevDec26M: number | null;
  waterElevMay27M: number | null;
  pi95LowerM: number | null;
  pi95UpperM: number | null;
  statusDec2026: string;
  waterStatus: string;
  statusColor: string;
  isMr?: boolean;
}

const fmt = (v: number | null | undefined, digits = 2) =>
  v === null || v === undefined ? "—" : Number(v).toFixed(digits);

const getGroundwaterBlueShade = (depthM: number | null | undefined): string => {
  if (depthM === null || depthM === undefined) return "#1d4ed8";
  if (depthM < 5.0) return "#1e3a8a"; // Low depth (shallow) - Dark Blue
  if (depthM < 6.0) return "#1d4ed8"; // Moderate depth - Medium-Dark Blue
  if (depthM < 7.0) return "#0284c7"; // Deeper - Medium-Light Blue
  return "#7dd3fc"; // Max depth - Light Blue
};

export const GatGroundwaterMap: React.FC<GatGroundwaterMapProps> = (props) => {
  const {
    gatNo,
    displayLabel,
    centroidLat,
    centroidLon,
    dec2026DepthM,
    dec2026DepthFt,
    nov2026DepthM,
    may2027DepthM,
    isMr = false,
  } = props;

  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const tileRef = useRef<L.TileLayer | null>(null);
  const layerRef = useRef<L.GeoJSON | null>(null);

  const [viewMode, setViewMode] = useState<"gat" | "malegaon3d">("gat");
  const [basemap, setBasemap] = useState<"satellite" | "street">("satellite");

  // Initialize Leaflet 2D map once when in "gat" mode
  useEffect(() => {
    if (viewMode !== "gat" || !containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: [centroidLat ?? 18.151, centroidLon ?? 74.513],
      zoom: 16,
      zoomControl: true,
      attributionControl: false,
    });

    const url =
      basemap === "satellite"
        ? "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
        : "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
    tileRef.current = L.tileLayer(url, { maxZoom: 19 }).addTo(map);
    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
      tileRef.current = null;
      layerRef.current = null;
    };
  }, [viewMode]);

  // Switch 2D basemap
  useEffect(() => {
    const map = mapRef.current;
    if (viewMode !== "gat" || !map) return;
    if (tileRef.current) map.removeLayer(tileRef.current);
    const url =
      basemap === "satellite"
        ? "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
        : "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
    tileRef.current = L.tileLayer(url, { maxZoom: 19 }).addTo(map);
  }, [basemap, viewMode]);

  // Render logged-in Gat polygon in 2D
  useEffect(() => {
    const map = mapRef.current;
    if (viewMode !== "gat" || !map) return;
    let cancelled = false;

    const cleanTarget = String(gatNo).replace(/^gat\s*/i, "").trim().toLowerCase();
    const baseNum = cleanTarget.match(/^\d+/)?.[0] || cleanTarget;

    fetch("/data/malegaon_plots.geojson")
      .then((res) => res.json())
      .then((geojson) => {
        if (cancelled || !mapRef.current) return;
        const features = (geojson?.features || []).filter((f: any) => {
          const g = String(f?.properties?.gat_no || "").trim().toLowerCase();
          return g === cleanTarget || g === baseNum;
        });

        if (layerRef.current) {
          map.removeLayer(layerRef.current);
          layerRef.current = null;
        }

        const fill = getGroundwaterBlueShade(dec2026DepthM);
        const popupHtml = `
          <div style="min-width:190px;font-family:system-ui,sans-serif;font-size:12px;line-height:1.45;">
            <div style="font-weight:800;font-size:13px;color:#0B4D2B;margin-bottom:4px;border-bottom:1px solid #e2e8f0;padding-bottom:3px;">
              ${displayLabel}
            </div>
            <div><b>Current Water Depth:</b> ${fmt(dec2026DepthM)} m (${fmt(dec2026DepthFt, 1)} ft)</div>
          </div>
        `;

        if (features.length > 0) {
          const geoLayer = L.geoJSON(
            { type: "FeatureCollection", features } as any,
            {
              style: {
                color: "#ffffff",
                weight: 2.5,
                opacity: 1,
                fillColor: fill,
                fillOpacity: 1,
              },
            }
          ).addTo(map);

          geoLayer.bindPopup(popupHtml);
          const bounds = geoLayer.getBounds();
          if (bounds.isValid()) {
            map.fitBounds(bounds, { padding: [45, 45], maxZoom: 17 });
          }
          geoLayer.openPopup();
          layerRef.current = geoLayer;
        } else if (centroidLat != null && centroidLon != null) {
          map.setView([centroidLat, centroidLon], 16);
        }
      })
      .catch(() => {});

    return () => {
      cancelled = true;
    };
  }, [viewMode, gatNo, displayLabel, centroidLat, centroidLon, dec2026DepthM, dec2026DepthFt]);

  // Borewell Cross-Section SVG math
  const curD = dec2026DepthM ?? 5.0;
  const mayD = may2027DepthM ?? curD + 2.2;
  const novD = nov2026DepthM ?? Math.max(1.2, curD - 1.0);
  const maxScaleM = Math.max(12, Math.ceil(Math.max(curD, mayD) + 2));

  const svgH = 380;
  const groundY = 58;
  const bottomY = 352;
  const depthToY = (m: number) => groundY + (Math.min(maxScaleM, Math.max(0, m)) / maxScaleM) * (bottomY - groundY);

  const curY = depthToY(curD);
  const mayY = depthToY(mayD);
  const novY = depthToY(novD);
  const waterShade = getGroundwaterBlueShade(curD);

  const ticks = [];
  for (let m = 0; m <= maxScaleM; m += 2) {
    ticks.push(m);
  }

  return (
    <div className="bg-white rounded-2xl border border-[#E6E9E5] p-4 sm:p-5 shadow-2xs">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <div>
          <h2 className="text-sm font-extrabold text-[#0B4D2B]">
            {viewMode === "malegaon3d"
              ? isMr
                ? "माळेगाव खुर्द — 2D समोच्च रेषा व 3D भूजल पृष्ठभाग"
                : "Malegaon Khurd — 2D Contour & 3D Groundwater Surface"
              : isMr
                ? `${displayLabel} — नकाशा व भूजल खोली छेद`
                : `${displayLabel} — Cadastral Map & Borewell Depth Profile`}
          </h2>
          <p className="text-[11px] text-[#4A6B67]">
            {viewMode === "malegaon3d"
              ? isMr
                ? "संपूर्ण माळेगाव खुर्दसाठी २D कंटूर आणि फिरवता येणारा ३D पृष्ठभाग"
                : "Interpolated 2D contour map and rotatable 3D groundwater depth surface across Malegaon Khurd"
              : isMr
                ? "गटाची सीमा व जमिनीखालील भूजल पातळीची अचूक खोली"
                : "Logged-in Gat parcel boundary paired with vertical subsurface aquifer cross-section"}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {/* My Gat vs Whole Malegaon 3D Toggle */}
          <div className="inline-flex items-center bg-[#F8FAF9] rounded-lg p-0.5 border border-[#CBD5E1] mr-1">
            <button
              type="button"
              onClick={() => setViewMode("gat")}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[11px] font-bold cursor-pointer ${
                viewMode === "gat"
                  ? "bg-[#176B38] text-white shadow-2xs"
                  : "text-[#4A6B67] hover:text-[#0B4D2B]"
              }`}
            >
              <MapIcon className="w-3.5 h-3.5" />
              <span>{isMr ? "माझा गट" : "My Gat"}</span>
            </button>
            <button
              type="button"
              onClick={() => setViewMode("malegaon3d")}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[11px] font-bold cursor-pointer ${
                viewMode === "malegaon3d"
                  ? "bg-[#176B38] text-white shadow-2xs"
                  : "text-[#4A6B67] hover:text-[#0B4D2B]"
              }`}
            >
              <Box className="w-3.5 h-3.5" />
              <span>{isMr ? "संपूर्ण माळेगाव 3D" : "Malegaon 3D"}</span>
            </button>
          </div>

          {viewMode === "gat" && (
            <>
              <button
                type="button"
                onClick={() => setBasemap("satellite")}
                className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-[11px] font-bold border cursor-pointer ${
                  basemap === "satellite"
                    ? "bg-[#0B4D2B] text-white border-[#0B4D2B]"
                    : "bg-[#F8FAF9] text-[#4A6B67] border-[#CBD5E1]"
                }`}
              >
                <Globe className="w-3.5 h-3.5" />
                <span>Satellite</span>
              </button>
              <button
                type="button"
                onClick={() => setBasemap("street")}
                className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-[11px] font-bold border cursor-pointer ${
                  basemap === "street"
                    ? "bg-[#0B4D2B] text-white border-[#0B4D2B]"
                    : "bg-[#F8FAF9] text-[#4A6B67] border-[#CBD5E1]"
                }`}
              >
                <Layers className="w-3.5 h-3.5" />
                <span>Street</span>
              </button>
            </>
          )}
        </div>
      </div>

      {viewMode === "malegaon3d" ? (
        <Malegaon3DSurfaceView activeGatNo={gatNo} isMr={isMr} />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {/* Left: 2D Satellite/Street Map */}
          <div className="lg:col-span-2 relative rounded-xl overflow-hidden border border-[#CBD5E1] h-[380px]">
            <div ref={containerRef} className="w-full h-full z-0" />
          </div>

          {/* Right: Vertical Borewell & Aquifer Cross-Section */}
          <div className="rounded-xl border border-[#CBD5E1] bg-[#F8FAF9] overflow-hidden h-[380px] flex flex-col">
            <div className="px-3.5 py-2 bg-[#0B4D2B] text-white text-[11px] font-bold flex items-center justify-between">
              <span>{isMr ? "भूजल खोली छेद (0 m खाली)" : "Subsurface Well Profile"}</span>
              <span className="font-mono text-[#BAE6FD]">
                {fmt(curD)} m ({fmt(dec2026DepthFt, 1)} ft)
              </span>
            </div>
            <svg viewBox={`0 0 320 ${svgH}`} className="w-full h-full flex-1">
              <defs>
                <linearGradient id="skyGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#e0f2fe" />
                  <stop offset="100%" stopColor="#f0fdf4" />
                </linearGradient>
                <linearGradient id="soilGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#5c3a21" />
                  <stop offset="35%" stopColor="#7c4d2b" />
                  <stop offset="100%" stopColor="#92623a" />
                </linearGradient>
                <linearGradient id="aquiferGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={waterShade} stopOpacity="0.92" />
                  <stop offset="100%" stopColor="#0f295c" stopOpacity="0.98" />
                </linearGradient>
              </defs>

              {/* Sky */}
              <rect x="0" y="0" width="320" height={groundY} fill="url(#skyGrad)" />
              {/* Grass / Ground Surface */}
              <rect x="0" y={groundY - 6} width="320" height="8" fill="#16a34a" />
              <text x="58" y={groundY - 14} fontSize="11" fontWeight="700" fill="#0B4D2B">
                0.0 m Ground Surface
              </text>

              {/* Subsurface Soil & Vadose Zone */}
              <rect x="50" y={groundY} width="270" height={curY - groundY} fill="url(#soilGrad)" />

              {/* Saturated Aquifer Zone (from Current Water Table down) */}
              <rect x="50" y={curY} width="270" height={bottomY - curY} fill="url(#aquiferGrad)" />

              {/* Depth Ruler Column */}
              <rect x="0" y={groundY} width="50" height={bottomY - groundY} fill="#f1f5f9" />
              <line x1="50" y1={groundY} x2="50" y2={bottomY} stroke="#cbd5e1" strokeWidth="1" />
              {ticks.map((m) => {
                const ty = depthToY(m);
                return (
                  <g key={m}>
                    <line x1="43" y1={ty} x2="50" y2={ty} stroke="#64748b" strokeWidth="1" />
                    <text x="39" y={ty + 3.5} fontSize="9.5" textAnchor="end" fill="#475569" fontWeight="600">
                      {m}m
                    </text>
                  </g>
                );
              })}

              {/* Borewell Casing Pipe */}
              <rect x="108" y={groundY - 16} width="18" height={bottomY - groundY + 4} fill="#e2e8f0" stroke="#475569" strokeWidth="1.5" />
              {/* Water column inside borewell */}
              <rect x="110" y={curY} width="14" height={bottomY - curY - 12} fill="#38bdf8" />

              {/* Nov 2026 Reference Line */}
              <line x1="50" y1={novY} x2="320" y2={novY} stroke="#bae6fd" strokeWidth="1.5" strokeDasharray="4 3" />
              <text x="134" y={novY - 4} fontSize="9.5" fontWeight="700" fill="#e0f2fe">
                Nov 2026: {fmt(novD)} m
              </text>

              {/* Current Water Table Line */}
              <line x1="50" y1={curY} x2="320" y2={curY} stroke="#e0f2fe" strokeWidth="2.5" />
              <rect x="132" y={curY - 10} width="168" height="20" rx="4" fill="#0f172a" fillOpacity="0.82" />
              <text x="138" y={curY + 3.5} fontSize="10" fontWeight="700" fill="#38bdf8">
                Current: {fmt(curD)} m ({fmt(dec2026DepthFt, 1)} ft)
              </text>

              {/* May 2027 Peak Summer Reference Line */}
              <line x1="50" y1={mayY} x2="320" y2={mayY} stroke="#fbbf24" strokeWidth="1.5" strokeDasharray="4 3" />
              <text x="134" y={mayY + 11} fontSize="9.5" fontWeight="700" fill="#fde68a">
                May 2027 Summer: {fmt(mayD)} m
              </text>
            </svg>
          </div>
        </div>
      )}

      {/* Legend */}
      <div className="mt-3 flex flex-wrap items-center gap-4 text-[11px] font-semibold text-[#4A6B67]">
        <span className="font-bold text-[#0B4D2B]">
          {isMr ? "भूजल खोली रंग:" : "Depth Scale:"}
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-3.5 h-3.5 rounded-sm bg-[#1e3a8a] inline-block" />
          &lt; 5.0 m (Low Depth)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-3.5 h-3.5 rounded-sm bg-[#1d4ed8] inline-block" />
          5.0 – 6.0 m
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-3.5 h-3.5 rounded-sm bg-[#0284c7] inline-block" />
          6.0 – 7.0 m
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-3.5 h-3.5 rounded-sm bg-[#7dd3fc] inline-block border border-sky-300" />
          ≥ 7.0 m (Max Depth)
        </span>
      </div>
    </div>
  );
};
