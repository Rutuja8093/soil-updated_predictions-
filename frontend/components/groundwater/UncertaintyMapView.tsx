"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

interface UncertaintyMapViewProps {
  activeGatNo: string;
  basemap: "satellite" | "street";
  isMr?: boolean;
}

type DomainType = "groundwater" | "soil";
type UncertaintyMetric = "dist" | "pi95" | "pi80" | "soil_pct" | "soil_dist";

interface GatUncertainty {
  gatNo: string;
  label: string;
  lon: number;
  lat: number;
  pi95: number;
  pi80: number;
  pi95Lower: number | null;
  pi95Upper: number | null;
  distKm: number;
  soilUncPct: number;
  soilDistM: number;
}

const UNC_STOPS: [number, [number, number, number]][] = [
  [0.0, [16, 185, 129]],  // #10b981 Emerald (Low Uncertainty)
  [0.5, [245, 158, 11]],  // #f59e0b Amber (Moderate Uncertainty)
  [1.0, [220, 38, 38]],   // #dc2626 Red (High Uncertainty)
];

function sampleUncColor(t: number): string {
  const c = Math.max(0, Math.min(1, t));
  let i = 0;
  while (i < UNC_STOPS.length - 1 && UNC_STOPS[i + 1][0] <= c) i++;
  const [t0, c0] = UNC_STOPS[i];
  const [t1, c1] = UNC_STOPS[Math.min(i + 1, UNC_STOPS.length - 1)];
  const f = t1 === t0 ? 0 : (c - t0) / (t1 - t0);
  const r = Math.round(c0[0] + (c1[0] - c0[0]) * f);
  const g = Math.round(c0[1] + (c1[1] - c0[1]) * f);
  const b = Math.round(c0[2] + (c1[2] - c0[2]) * f);
  return `rgb(${r},${g},${b})`;
}

function pointInRing(x: number, y: number, ring: number[][]): boolean {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const xi = ring[i][0], yi = ring[i][1];
    const xj = ring[j][0], yj = ring[j][1];
    const intersect = yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi + 1e-12) + xi;
    if (intersect) inside = !inside;
  }
  return inside;
}

export const UncertaintyMapView: React.FC<UncertaintyMapViewProps> = ({
  activeGatNo,
  basemap,
  isMr = false,
}) => {
  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const tileRef = useRef<L.TileLayer | null>(null);
  const layerRef = useRef<L.GeoJSON | null>(null);
  const contourCanvasRef = useRef<HTMLCanvasElement | null>(null);

  const [domain, setDomain] = useState<DomainType>("groundwater");
  const [metric, setMetric] = useState<UncertaintyMetric>("dist");
  const [geoData, setGeoData] = useState<any>(null);
  const [uncByGat, setUncByGat] = useState<Record<string, GatUncertainty>>({});
  const [scorecard, setScorecard] = useState<Record<string, string>[]>([]);
  const [loading, setLoading] = useState<boolean>(true);

  const handleDomainChange = (next: DomainType) => {
    setDomain(next);
    setMetric(next === "groundwater" ? "dist" : "soil_pct");
  };

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      fetch("/data/malegaon_plots.geojson").then((r) => r.json()),
      fetch("/api/v1/groundwater/summary").then((r) => r.json()),
      fetch("/api/v1/groundwater/soil-uncertainty").then((r) => r.json()),
    ])
      .then(([geojson, gwSummary, soilUnc]) => {
        if (cancelled) return;
        const centroidMap: Record<string, [number, number]> = {};
        for (const f of geojson?.features || []) {
          const g = String(f?.properties?.gat_no || "").trim().toLowerCase();
          const c = f?.properties?.centroid;
          if (g && Array.isArray(c) && c.length >= 2) {
            centroidMap[g] = [Number(c[0]), Number(c[1])];
          }
        }

        const soilMap: Record<string, { pct: number; distM: number }> = {};
        for (const s of soilUnc?.gats || []) {
          const k = String(s.gat_no || "").trim().toLowerCase();
          if (k) {
            soilMap[k] = {
              pct: Number(s.soil_uncertainty_pct ?? 7.98),
              distM: Number(s.dist_to_sample_m ?? 150),
            };
          }
        }

        const mapObj: Record<string, GatUncertainty> = {};
        for (const g of gwSummary?.gats || []) {
          const raw = String(g.gat_no || "").trim();
          const k = raw.toLowerCase();
          const base = k.match(/^\d+/)?.[0] || k;
          const cent = centroidMap[k] || centroidMap[base] || [74.513, 18.151];
          const sInfo = soilMap[k] || soilMap[base] || { pct: 7.98, distM: 150 };
          const entry: GatUncertainty = {
            gatNo: raw,
            label: g.display_label || `Gat ${raw}`,
            lon: cent[0],
            lat: cent[1],
            pi95: Number(g.pi_95_half_width_m ?? 3.71),
            pi80: Number(g.pi_80_half_width_m ?? 2.11),
            pi95Lower: g.pi_95_lower_m ?? null,
            pi95Upper: g.pi_95_upper_m ?? null,
            distKm: Number(g.distance_to_core_station_km ?? 1.5),
            soilUncPct: sInfo.pct,
            soilDistM: sInfo.distM,
          };
          if (!(k in mapObj)) mapObj[k] = entry;
          if (!(base in mapObj)) mapObj[base] = entry;
        }

        setGeoData(geojson);
        setUncByGat(mapObj);
        setScorecard(soilUnc?.scorecard || []);
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const getVal = (u: GatUncertainty) => {
    if (metric === "pi95") return u.pi95;
    if (metric === "pi80") return u.pi80;
    if (metric === "soil_pct") return u.soilUncPct;
    if (metric === "soil_dist") return u.soilDistM;
    return u.distKm;
  };

  const stats = useMemo(() => {
    const unique = Object.values(uncByGat);
    if (unique.length === 0) return { min: 0, max: 3.5, mean: 1.5, active: null as GatUncertainty | null };
    const vals = unique.map(getVal);
    const min = Math.min(...vals);
    const max = Math.max(...vals);
    const mean = vals.reduce((a, b) => a + b, 0) / vals.length;
    const activeClean = String(activeGatNo).replace(/^gat\s*/i, "").trim().toLowerCase();
    const active = uncByGat[activeClean] || uncByGat[activeClean.match(/^\d+/)?.[0] || ""] || null;
    return { min, max, mean, active };
  }, [uncByGat, metric, activeGatNo]);

  // Initialize Leaflet Map
  useEffect(() => {
    if (loading || !mapContainerRef.current || mapRef.current) return;
    const map = L.map(mapContainerRef.current, {
      center: [18.151, 74.513],
      zoom: 14,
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
  }, [loading]);

  // Switch basemap
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (tileRef.current) map.removeLayer(tileRef.current);
    const url =
      basemap === "satellite"
        ? "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
        : "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
    tileRef.current = L.tileLayer(url, { maxZoom: 19 }).addTo(map);
  }, [basemap]);

  // Render Cadastral Uncertainty Layer
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !geoData?.features?.length) return;
    if (layerRef.current) {
      map.removeLayer(layerRef.current);
      layerRef.current = null;
    }

    const activeClean = String(activeGatNo).replace(/^gat\s*/i, "").trim().toLowerCase();
    const span = Math.max(0.01, stats.max - stats.min);

    const layer = L.geoJSON(geoData, {
      style: (feat: any) => {
        const gRaw = String(feat?.properties?.gat_no || "").trim().toLowerCase();
        const base = gRaw.match(/^\d+/)?.[0] || gRaw;
        const info = uncByGat[gRaw] || uncByGat[base];
        const isMine = gRaw === activeClean || base === activeClean;
        const norm = info ? (getVal(info) - stats.min) / span : 0.5;
        return {
          color: isMine ? "#38bdf8" : "#ffffff",
          weight: isMine ? 3 : 0.8,
          fillColor: sampleUncColor(norm),
          fillOpacity: 0.78,
        };
      },
      onEachFeature: (feat: any, lyr: L.Layer) => {
        const gRaw = String(feat?.properties?.gat_no || "").trim();
        const k = gRaw.toLowerCase();
        const info = uncByGat[k] || uncByGat[k.match(/^\d+/)?.[0] || ""];
        if (!info) return;
        const rangeTxt =
          info.pi95Lower != null && info.pi95Upper != null
            ? `${info.pi95Lower.toFixed(2)} – ${info.pi95Upper.toFixed(2)} m`
            : "—";
        const body =
          domain === "soil"
            ? `
              <div><b>Soil Uncertainty Index:</b> ${info.soilUncPct.toFixed(2)}%</div>
              <div><b>Dist. to Ground Core:</b> ${info.soilDistM.toFixed(1)} m</div>
            `
            : `
              <div><b>95% PI Half-Width:</b> ±${info.pi95.toFixed(2)} m</div>
              <div><b>80% PI Half-Width:</b> ±${info.pi80.toFixed(2)} m</div>
              <div><b>May 2027 95% Range:</b> ${rangeTxt}</div>
              <div><b>Dist. to Core Well:</b> ${info.distKm.toFixed(2)} km</div>
            `;
        lyr.bindPopup(`
          <div style="min-width:200px;font-family:system-ui,sans-serif;font-size:12px;line-height:1.45;">
            <div style="font-weight:800;font-size:13px;color:#0B4D2B;margin-bottom:4px;border-bottom:1px solid #e2e8f0;padding-bottom:3px;">
              ${info.label} — ${domain === "soil" ? "Soil" : "Groundwater"} Uncertainty
            </div>
            ${body}
          </div>
        `);
      },
    }).addTo(map);

    const bounds = layer.getBounds();
    if (bounds.isValid()) {
      map.fitBounds(bounds, { padding: [20, 20] });
    }
    layerRef.current = layer;
  }, [geoData, uncByGat, metric, domain, stats, activeGatNo]);

  // Render Right: 2D Spatial Uncertainty Contour Canvas
  useEffect(() => {
    if (!geoData?.features?.length || !contourCanvasRef.current) return;
    const pts = Object.values(uncByGat);
    if (pts.length === 0) return;

    const canvas = contourCanvasRef.current;
    const rect = canvas.parentElement?.getBoundingClientRect();
    if (!rect) return;
    const w = Math.max(260, rect.width);
    const h = 380;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const rings: number[][][] = [];
    let minLon = Infinity, maxLon = -Infinity, minLat = Infinity, maxLat = -Infinity;
    for (const f of geoData.features) {
      const geom = f?.geometry;
      if (!geom) continue;
      const polyRings =
        geom.type === "Polygon"
          ? [geom.coordinates[0]]
          : geom.type === "MultiPolygon"
            ? geom.coordinates.map((p: number[][][]) => p[0])
            : [];
      for (const r of polyRings) {
        if (!Array.isArray(r) || r.length < 3) continue;
        rings.push(r);
        for (const pt of r) {
          if (pt[0] < minLon) minLon = pt[0];
          if (pt[0] > maxLon) maxLon = pt[0];
          if (pt[1] < minLat) minLat = pt[1];
          if (pt[1] > maxLat) maxLat = pt[1];
        }
      }
    }

    const N = 46;
    const mapW = w - 78;
    const mapH = h - 38;
    const padX = 14;
    const padY = 24;
    const cw = mapW / (N - 1);
    const ch = mapH / (N - 1);
    const span = Math.max(0.01, stats.max - stats.min);

    for (let j = 0; j < N - 1; j++) {
      const lat = maxLat - (j / (N - 1)) * (maxLat - minLat);
      for (let i = 0; i < N - 1; i++) {
        const lon = minLon + (i / (N - 1)) * (maxLon - minLon);
        let inside = false;
        for (const r of rings) {
          if (pointInRing(lon, lat, r)) {
            inside = true;
            break;
          }
        }
        if (!inside) continue;

        let wSum = 0;
        let vSum = 0;
        for (const p of pts) {
          const dx = lon - p.lon;
          const dy = lat - p.lat;
          const d2 = dx * dx + dy * dy + 1e-10;
          const wt = 1 / (d2 * Math.sqrt(d2));
          wSum += wt;
          vSum += wt * getVal(p);
        }
        const val = vSum / wSum;
        const norm = (val - stats.min) / span;
        ctx.fillStyle = sampleUncColor(norm);
        ctx.fillRect(padX + i * cw, padY + j * ch, cw + 0.8, ch + 0.8);
      }
    }

    if (stats.active) {
      const px = padX + ((stats.active.lon - minLon) / (maxLon - minLon)) * mapW;
      const py = padY + ((maxLat - stats.active.lat) / (maxLat - minLat)) * mapH;
      ctx.beginPath();
      ctx.arc(px, py, 5.5, 0, Math.PI * 2);
      ctx.fillStyle = "#38bdf8";
      ctx.fill();
      ctx.strokeStyle = "#0f172a";
      ctx.lineWidth = 1.8;
      ctx.stroke();
      ctx.font = "bold 10.5px system-ui, sans-serif";
      ctx.fillStyle = "#0f172a";
      ctx.fillText(stats.active.label, px + 8, py + 3);
    }

    const bx = w - 56;
    const by = 28;
    const bh = h - 58;
    const barW = 16;
    const bands = 12;
    for (let k = 0; k < bands; k++) {
      const t = 1 - k / (bands - 1);
      ctx.fillStyle = sampleUncColor(t);
      ctx.fillRect(bx, by + (k * bh) / bands, barW, bh / bands + 0.5);
    }
    ctx.strokeStyle = "#334155";
    ctx.lineWidth = 1;
    ctx.strokeRect(bx, by, barW, bh);

    const unit = metric === "dist" ? "km" : metric === "soil_pct" ? "%" : "m";
    ctx.font = "600 9.5px system-ui, sans-serif";
    ctx.fillStyle = "#334155";
    for (let k = 0; k <= 4; k++) {
      const val = stats.max - (k / 4) * span;
      ctx.fillText(
        metric === "soil_dist" ? `${Math.round(val)}m` : `${val.toFixed(1)}${unit}`,
        bx + barW + 4,
        by + (k / 4) * bh + 3
      );
    }
    ctx.font = "bold 10px system-ui, sans-serif";
    ctx.fillStyle = "#0B4D2B";
    ctx.fillText(
      domain === "soil" ? "Soil Spatial Uncertainty Contour" : "Groundwater Spatial Uncertainty Contour",
      padX,
      14
    );
  }, [geoData, uncByGat, stats, metric, domain]);

  if (loading) {
    return (
      <div className="h-[380px] flex items-center justify-center text-xs font-semibold text-[#4A6B67] bg-[#F8FAF9] rounded-xl border border-[#CBD5E1]">
        {isMr ? "अनिश्चितता नकाशा लोड होत आहे..." : "Loading Uncertainty Maps..."}
      </div>
    );
  }

  const unitLabel = metric === "dist" ? "km" : metric === "soil_pct" ? "%" : "m";

  const metricButtons: { key: UncertaintyMetric; label: string }[] =
    domain === "groundwater"
      ? [
          { key: "dist", label: "Distance to Core Well (km)" },
          { key: "pi95", label: "95% Prediction Interval (±m)" },
          { key: "pi80", label: "80% Prediction Interval (±m)" },
        ]
      : [
          { key: "soil_pct", label: "Soil Uncertainty Index (%)" },
          { key: "soil_dist", label: "Distance to Soil Core (m)" },
        ];

  return (
    <div className="space-y-3">
      {/* Domain Switcher (Groundwater vs Soil) + Metric Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-2 bg-[#F8FAF9] border border-[#E6E9E5] rounded-xl px-3 py-2">
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex items-center bg-white rounded-lg p-0.5 border border-[#CBD5E1]">
            <button
              type="button"
              onClick={() => handleDomainChange("groundwater")}
              className={`px-2.5 py-1 rounded-md text-[11px] font-bold cursor-pointer ${
                domain === "groundwater"
                  ? "bg-[#176B38] text-white"
                  : "text-[#4A6B67] hover:text-[#0B4D2B]"
              }`}
            >
              {isMr ? "भूजल अनिश्चितता" : "Groundwater Uncertainty"}
            </button>
            <button
              type="button"
              onClick={() => handleDomainChange("soil")}
              className={`px-2.5 py-1 rounded-md text-[11px] font-bold cursor-pointer ${
                domain === "soil"
                  ? "bg-[#176B38] text-white"
                  : "text-[#4A6B67] hover:text-[#0B4D2B]"
              }`}
            >
              {isMr ? "माती अनिश्चितता" : "Soil Uncertainty"}
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {metricButtons.map((opt) => (
              <button
                key={opt.key}
                type="button"
                onClick={() => setMetric(opt.key)}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-bold border cursor-pointer ${
                  metric === opt.key
                    ? "bg-[#0B4D2B] text-white border-[#0B4D2B]"
                    : "bg-white text-[#4A6B67] border-[#CBD5E1] hover:text-[#0B4D2B]"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        {stats.active && (
          <div className="text-[11px] font-bold text-[#0B4D2B]">
            {stats.active.label}:{" "}
            <span className="text-[#0284c7]">
              {metric === "soil_dist"
                ? Math.round(getVal(stats.active))
                : getVal(stats.active).toFixed(2)}{" "}
              {unitLabel}
            </span>{" "}
            (Village Mean:{" "}
            {metric === "soil_dist" ? Math.round(stats.mean) : stats.mean.toFixed(2)} {unitLabel})
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-3">
        {/* Left: Interactive Cadastral Uncertainty Map */}
        <div className="lg:col-span-7 relative rounded-xl border border-[#CBD5E1] overflow-hidden h-[380px]">
          <div ref={mapContainerRef} className="w-full h-full z-0" />
        </div>

        {/* Right: 2D Spatial Uncertainty Contour */}
        <div className="lg:col-span-5 rounded-xl border border-[#CBD5E1] bg-white overflow-hidden h-[380px]">
          <canvas ref={contourCanvasRef} className="w-full h-full block" />
        </div>
      </div>

      {/* Soil 15-Target Model Error Scorecard when in Soil Uncertainty mode */}
      {domain === "soil" && scorecard.length > 0 && (
        <div className="border border-[#E6E9E5] rounded-xl overflow-hidden bg-white">
          <div className="px-3.5 py-2 bg-[#0B4D2B] text-white text-[11px] font-bold">
            26 Nov Soil Model — Per-Parameter Error Margins (Holdout MAE, RMSE &amp; R²)
          </div>
          <div className="overflow-x-auto max-h-56">
            <table className="w-full text-left text-[11px] border-collapse">
              <thead className="bg-[#F8FAF9] text-[#0B4D2B] sticky top-0 border-b border-[#E6E9E5]">
                <tr>
                  <th className="py-1.5 px-3">Soil Property</th>
                  <th className="py-1.5 px-3">Champion Model</th>
                  <th className="py-1.5 px-3 text-center">Holdout R²</th>
                  <th className="py-1.5 px-3 text-center">RMSE</th>
                  <th className="py-1.5 px-3 text-center">Real Error (MAE)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {scorecard.map((row, idx) => (
                  <tr key={idx} className="hover:bg-stone-50">
                    <td className="py-1.5 px-3 font-bold text-[#0B4D2B]">{row["Soil Property"]}</td>
                    <td className="py-1.5 px-3 text-[#4A6B67]">{row["Champion Architecture"]}</td>
                    <td className="py-1.5 px-3 text-center font-mono font-bold text-emerald-700">
                      {row["Final Holdout R2"]}
                    </td>
                    <td className="py-1.5 px-3 text-center font-mono">{row["RMSE"]}</td>
                    <td className="py-1.5 px-3 text-center font-mono font-bold text-[#0284c7]">
                      {row["Real Error (MAE)"]}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
